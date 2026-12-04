"""Autopilot step loop: draft, check, review, rewrite passages, verify, repeat; runs in the
background thread started by `service.start`. The single steps live in `steps.py`."""

import logging
from datetime import UTC, datetime

from app.autopilot import gates, review, state
from app.autopilot.estimate import _unit_costs
from app.autopilot.models import AutopilotFinding, AutopilotRun, AutopilotSettings, Round
from app.autopilot.steps import ACTION, _Steps, _Stop
from app.chapters import store as chapters
from app.checks import runner
from app.costs import tracker
from app.costs.tracker import usage_context
from app.errors import AppError
from app.generation import pipeline

log = logging.getLogger(__name__)

__all__ = ["ACTION", "_Runner", "_Stop", "_execute", "_mark_checked"]


# --- Run --------------------------------------------------------------------------------


def _execute(slug: str, number: int, cfg: AutopilotSettings, run: AutopilotRun) -> None:
    try:
        with usage_context(
            tracker.UsageContext(project=slug, chapter=number, action=f"{ACTION}_review")
        ):
            _Runner(slug, number, cfg, run).loop()
    except _Stop as stop:
        run.stop_reason = stop.reason
        run.status = "cancelled" if stop.reason == "cancelled" else "finished"
    except AppError as exc:
        if exc.detail.get("code") == "costs.budget_exceeded":
            run.stop_reason = "project_budget"
            run.status = "finished"
        else:
            log.warning("Autopilot failed: %s", exc.detail)
            run.status = "failed"
            run.stop_reason = "failed"
            run.error = exc.detail
    except Exception:
        log.exception("Autopilot failed")
        run.status = "failed"
        run.stop_reason = "failed"
        run.error = {"code": "unknown", "params": {}}
    finally:
        if run.status == "finished":
            _mark_checked(slug, number)
        try:
            run.cost_usd = round(
                tracker.spent_since(slug, number, run.started_at.isoformat(), ACTION), 6
            )
            run.end_version = state._latest_version(slug, number)
            run.step = "done"
            run.finished_at = datetime.now(UTC)
            state._save(slug, run)
        except Exception:
            log.exception("Saving the autopilot log failed")
        state.record_end(slug, run)
        state.end(slug, number)
        pipeline.release_chapter(slug, number)


def _mark_checked(slug: str, number: int) -> None:
    """The autopilot ran the automatic check (M4) on its result: record it like the check
    endpoint does, so the chapter waits for the author's own review and approval."""
    try:
        report = runner.check_chapter(slug, number)
        if report.content_hash == runner.content_hash(chapters.current_content(slug, number)):
            chapters.mark_auto_checked(slug, number)
    except Exception:
        log.exception("Recording the automatic check after the autopilot failed")


class _Runner(_Steps):
    # -- loop --

    def loop(self) -> None:
        cfg = self.cfg
        chapter = chapters.get_chapter(self.slug, self.number)
        if chapter.version_count == 0:
            text = self.draft()
            self.run.draft_cost_usd = round(self.spent(), 6)
        else:
            text = self.stored
        findings: list[AutopilotFinding] | None = None
        # Rewritten passages of the previous round: (start, end) in the new text + findings
        rewritten: list[tuple[int, int, list[AutopilotFinding]]] = []
        best: Round | None = None
        index = 0
        while True:
            index += 1
            round_ = Round(index=index, started_at=datetime.now(UTC))
            self.run.rounds.append(round_)
            self.step("check")
            text, issues, lt_ok = self.check(text, round_)
            scores = review.style_scores(self.project, text) if cfg.style_enabled else None

            fresh = False
            if findings is None:
                findings = self.full_review(text)
                fresh = True
            else:
                findings = self.reverify(text, findings, rewritten)
            ev = self.evaluate(text, issues, lt_ok, scores, findings, round_)
            passed = all(g.passed for g in round_.gates)
            if passed and not fresh and cfg.final_review and self.remaining() > 0:
                self.step("final_review")
                with usage_context(action=f"{ACTION}_review"):
                    findings = review.full_review(self.slug, self.number, text, self.reviewer)
                ev = self.evaluate(text, issues, lt_ok, scores, findings, round_)
                passed = all(g.passed for g in round_.gates)
            round_.version = state._latest_version(self.slug, self.number)
            state.close_round(self.run, round_, self.spent())
            previous_best = best.penalty if best else None
            if best is None or round_.penalty <= best.penalty:
                best = round_
                self.run.best_round = round_.index
            state._save(self.slug, self.run)

            if passed:
                raise _Stop("passed")
            if index > cfg.max_iterations:
                self.restore(best, round_)
                raise _Stop("max_iterations")
            if previous_best is not None and round_.penalty >= previous_best:
                self.restore(best, round_)
                raise _Stop("no_progress")

            found = gates.targets(cfg, ev, round_.gates, self.texts)
            planned = gates.plan(text, found, cfg.max_passages)
            if not planned:
                raise _Stop("no_progress")
            _review_usd, passage_usd, verify_usd = _unit_costs(self.slug, self.number, cfg)
            affordable = int(max(0.0, self.remaining() - verify_usd) // max(passage_usd, 1e-9))
            if affordable <= 0:
                self.restore(best, round_)
                raise _Stop("run_budget")
            planned = sorted(
                sorted(planned, key=lambda p: p.weight, reverse=True)[:affordable],
                key=lambda p: p.start,
            )

            # Findings outside the rewritten passages stay; the others are verified next round
            inside = {id(f) for p in planned for f in p.findings}
            carried = [f for f in findings if id(f) not in inside]
            text = self.rewrite(text, planned, round_)
            note = self.texts["version_note"].format(round=index, count=len(planned))
            round_.rewrite_version = self.commit(text, note)
            state.close_round(self.run, round_, self.spent())
            state._save(self.slug, self.run)
            rewritten = self._new_spans(round_, planned)
            findings = carried

    def restore(self, best: Round | None, last: Round) -> None:
        """If an earlier round was better, make its text the current version again."""
        if best is None or best is last or best.version is None:
            return
        if best.penalty >= last.penalty:
            return
        content = chapters.get_version(self.slug, self.number, best.version).content
        note = self.texts["restore_note"].format(round=best.index)
        self.commit(content, note)
