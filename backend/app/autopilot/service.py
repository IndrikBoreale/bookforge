"""Autopilot run per chapter (M19): draft, evaluate, fix passages, repeat until the quality
gates pass, the rounds or the cost limit run out, or the rounds stop making progress.

The run happens in a background thread so closing the browser does not stop it; the UI
polls the status. The log of the last run is kept in autopilot/chapter-<n>.json. The
autopilot never approves a chapter: the author still decides.
"""

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime

from app.autopilot import gates, review
from app.autopilot import settings as autopilot_settings
from app.autopilot.models import (
    AutopilotEstimate,
    AutopilotFinding,
    AutopilotRun,
    AutopilotSettings,
    PassageChange,
    Round,
    StopReason,
)
from app.autopilot.prompts import REWRITE
from app.chapters import store as chapters
from app.chapters.models import PassageRequest
from app.checks import runner
from app.config import get_settings
from app.costs import pricing, tracker
from app.costs.estimate import THINKING_ALLOWANCE, TOKENS_PER_WORD, tokens
from app.costs.tracker import usage_context
from app.errors import AppError, bad_request, conflict
from app.generation import context, passage, pipeline
from app.llm import client as llm
from app.projects import store as projects
from app.script_review import service as script_review

log = logging.getLogger(__name__)

ACTION = "autopilot"
REVIEW_OUTPUT = 3000
VERIFY_OUTPUT = 1500
PASSAGE_CONTEXT_WORDS = 2100  # before + after the passage (M16)
PASSAGE_WORDS = 350  # typical passage

_lock = threading.Lock()
_running: set[tuple[str, int]] = set()
_cancelled: set[tuple[str, int]] = set()


def _thread(target: Callable[[], None]) -> None:
    threading.Thread(target=target, daemon=True, name="autopilot").start()


# Replaceable in tests to run synchronously
spawn: Callable[[Callable[[], None]], None] = _thread


class _Stop(Exception):
    def __init__(self, reason: StopReason) -> None:
        self.reason = reason


# --- Log --------------------------------------------------------------------------------


def _path(slug: str, number: int):
    return projects.project_dir(slug) / autopilot_settings.DIR / f"chapter-{number}.json"


def _save(slug: str, run: AutopilotRun) -> None:
    path = _path(slug, run.chapter)
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(run.model_dump_json(indent=2), "utf-8")
    tmp.replace(path)


def load_run(slug: str, number: int) -> AutopilotRun | None:
    chapters.get_chapter(slug, number)
    path = _path(slug, number)
    if not path.is_file():
        return None
    try:
        run = AutopilotRun.model_validate_json(path.read_text("utf-8"))
    except ValueError:
        log.warning("Ignoring unreadable autopilot log %s", path)
        return None
    with _lock:
        alive = (slug, number) in _running
    if run.status == "running" and not alive:
        # The app was restarted during the run
        run = run.model_copy(update={"status": "interrupted", "stop_reason": "interrupted"})
    return run


def _latest_version(slug: str, number: int) -> int | None:
    versions = chapters.list_versions(slug, number)
    return versions[0].version if versions else None


# --- Estimate ---------------------------------------------------------------------------


def _models(cfg: AutopilotSettings) -> tuple[str, str, str]:
    settings = get_settings()
    return (
        settings.bookforge_model_writer,
        cfg.review_model.strip() or settings.bookforge_model_review,
        cfg.verify_model.strip() or settings.bookforge_model_review,
    )


def _unit_costs(slug: str, number: int, cfg: AutopilotSettings) -> tuple[float, float, float]:
    """Estimated cost of one full review, one passage rewrite and one verification."""
    project = projects.get_project(slug)
    writer, reviewer, verifier = _models(cfg)
    text = chapters.current_content(slug, number)
    text_tokens = (
        tokens(text) if text.strip() else int(context.target_words(project) * TOKENS_PER_WORD)
    )
    review_input = tokens(review._system(project)) + tokens(
        review.review_prompt(project, number, "")
    )
    review_usd = pricing.cost_usd(
        reviewer,
        input_tokens=review_input + text_tokens,
        output_tokens=REVIEW_OUTPUT + THINKING_ALLOWANCE,
    )
    # Passage rewrite: system prompt and chapter context mostly come from the cache
    cached = tokens(context.system_prompt(project)) + tokens(
        context.chapter_context(project, number)
    )
    passage_tokens = int(PASSAGE_WORDS * TOKENS_PER_WORD)
    passage_usd = pricing.cost_usd(
        writer,
        input_tokens=int(PASSAGE_CONTEXT_WORDS * TOKENS_PER_WORD) + passage_tokens + 500,
        cache_read_tokens=cached,
        output_tokens=passage_tokens + THINKING_ALLOWANCE // 2,
    )
    verify_usd = pricing.cost_usd(
        verifier,
        input_tokens=cfg.max_passages * (passage_tokens + 300),
        output_tokens=VERIFY_OUTPUT,
    )
    return review_usd, passage_usd, verify_usd


def estimate(slug: str, number: int) -> AutopilotEstimate:
    _require_startable(slug, number, check_busy=False)
    cfg = autopilot_settings.get(slug)
    chapter = chapters.get_chapter(slug, number)
    draft_usd = 0.0
    if chapter.version_count == 0:
        from app.costs.estimate import estimate as cost_estimate

        draft_usd = cost_estimate(slug, "draft", number).cost_usd
    review_usd, passage_usd, verify_usd = _unit_costs(slug, number, cfg)
    final = review_usd if cfg.final_review else 0
    typical_passages = min(cfg.max_passages * cfg.max_iterations, int(cfg.max_passages * 1.5))
    typical = draft_usd + review_usd + typical_passages * passage_usd + verify_usd + final
    full = (
        draft_usd
        + review_usd
        + cfg.max_iterations * (cfg.max_passages * passage_usd + verify_usd)
        + final
    )
    maximum = min(full, cfg.max_cost_usd)
    typical = min(typical, maximum)
    budget = tracker.get_budget(slug)
    return AutopilotEstimate(
        draft_usd=round(draft_usd, 4),
        review_usd=round(review_usd, 4),
        passage_usd=round(passage_usd, 4),
        typical_usd=round(typical, 4),
        max_usd=round(maximum, 4),
        budget=budget,
        exceeds_budget=budget.limit_usd is not None
        and budget.spent_usd + maximum > budget.limit_usd,
    )


# --- Start, cancel ------------------------------------------------------------------------


def _require_startable(slug: str, number: int, check_busy: bool = True) -> None:
    project = projects.get_project(slug)
    if project.translation_of:
        raise bad_request("autopilot.translation")
    chapter = chapters.require_editable(slug, number)
    if not chapter.beats.strip():
        raise bad_request("autopilot.no_beats", number=number)
    if chapter.version_count == 0:
        # Drafting follows the chapter workflow: approved plan, previous chapters accepted
        chapters.require_writable(slug, number)
    script_review.require_ready(slug)
    if check_busy:
        with _lock:
            if (slug, number) in _running:
                raise conflict("autopilot.running", number=number)


def start(slug: str, number: int) -> AutopilotRun:
    _require_startable(slug, number)
    # The autopilot never confirms an exhausted budget on the author's behalf
    tracker.check_budget(tracker.UsageContext(project=slug, chapter=number))
    cfg = autopilot_settings.get(slug)
    guard = pipeline._Guard(slug, number)
    guard.__enter__()  # chapter.busy if a draft or passage rewrite is running
    run = AutopilotRun(
        chapter=number,
        status="running",
        step="check",
        start_version=_latest_version(slug, number),
        max_cost_usd=cfg.max_cost_usd,
        max_iterations=cfg.max_iterations,
        started_at=datetime.now(UTC),
    )
    with _lock:
        _running.add((slug, number))
        _cancelled.discard((slug, number))
    try:
        _save(slug, run)
    except Exception:
        with _lock:
            _running.discard((slug, number))
        guard.__exit__()
        raise
    spawn(lambda: _execute(slug, number, cfg, run, guard))
    return run


def cancel(slug: str, number: int) -> AutopilotRun | None:
    with _lock:
        if (slug, number) in _running:
            _cancelled.add((slug, number))
    return load_run(slug, number)


# --- Run --------------------------------------------------------------------------------


def _execute(slug: str, number: int, cfg: AutopilotSettings, run: AutopilotRun, guard) -> None:
    key = (slug, number)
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
            run.end_version = _latest_version(slug, number)
            run.step = "done"
            run.finished_at = datetime.now(UTC)
            _save(slug, run)
        except Exception:
            log.exception("Saving the autopilot log failed")
        with _lock:
            _running.discard(key)
            _cancelled.discard(key)
        guard.__exit__()


def _mark_checked(slug: str, number: int) -> None:
    """The autopilot ran the automatic check (M4) on its result: record it like the check
    endpoint does, so the chapter waits for the author's own review and approval."""
    try:
        report = runner.check_chapter(slug, number)
        if report.content_hash == runner.content_hash(chapters.current_content(slug, number)):
            chapters.mark_auto_checked(slug, number)
    except Exception:
        log.exception("Recording the automatic check after the autopilot failed")


class _Runner:
    def __init__(self, slug: str, number: int, cfg: AutopilotSettings, run: AutopilotRun):
        self.slug = slug
        self.number = number
        self.cfg = cfg
        self.run = run
        self.project = projects.get_project(slug)
        self.texts = REWRITE[self.project.language]
        self.writer, self.reviewer, self.verifier = _models(cfg)
        self.stored = chapters.current_content(slug, number).strip()

    # -- bookkeeping --

    def spent(self) -> float:
        return tracker.spent_since(self.slug, self.number, self.run.started_at.isoformat(), ACTION)

    def step(self, name) -> None:
        with _lock:
            if (self.slug, self.number) in _cancelled:
                raise _Stop("cancelled")
        self.run.step = name
        self.run.cost_usd = round(self.spent(), 6)
        _save(self.slug, self.run)

    def remaining(self) -> float:
        return self.cfg.max_cost_usd - self.spent()

    def commit(self, text: str, note: str, kind: str = "autopilot") -> int | None:
        """Store the text as a new version unless the author changed the chapter meanwhile."""
        text = text.strip()
        if chapters.current_content(self.slug, self.number).strip() != self.stored:
            raise _Stop("text_changed")
        if text == self.stored:
            return _latest_version(self.slug, self.number)
        chapters.add_version(self.slug, self.number, text, kind, note)
        self.stored = text
        return _latest_version(self.slug, self.number)

    # -- steps --

    def draft(self) -> str:
        self.step("draft")
        system, prompt, _kind = pipeline._draft_prompt(self.slug, self.number, "")
        with usage_context(action=f"{ACTION}_draft"):
            text = llm.complete(
                system=system,
                prompt=prompt,
                model=self.writer,
                max_tokens=64000,
                effort="high",
            ).strip()
        if not text:
            raise AppError(502, "llm.empty")
        version = self.commit(text, "", kind="generated")
        self.run.start_version = version
        try:
            with usage_context(action=f"{ACTION}_draft"):
                pipeline.extract_entities(self.slug, self.number)
        except AppError as exc:
            if exc.detail.get("code") == "costs.budget_exceeded":
                raise
            log.warning("Entity extraction in the autopilot failed: %s", exc.detail)
        return text

    def check(self, text: str, round_: Round) -> tuple[str, list, bool]:
        """Free checks. Typography hits with one clear replacement are fixed right away."""
        issues, lt_ok = review.check(self.slug, text)
        if self.cfg.typography_enabled:
            fixed, applied = gates.typography_fixes(text, issues)
            if applied:
                note = REWRITE[self.project.language]["version_note"].format(
                    round=round_.index, count=len(applied)
                )
                self.commit(fixed, note)
                round_.changes += [
                    PassageChange(offset=o, before=b, after=a, reasons=["typography"], by="rule")
                    for o, b, a in applied
                ]
                text = fixed
                issues, lt_ok = review.check(self.slug, text)
        return text, issues, lt_ok

    def full_review(self, text: str) -> list[AutopilotFinding]:
        if self.remaining() <= 0:
            raise _Stop("run_budget")
        self.step("review")
        with usage_context(action=f"{ACTION}_review"):
            return review.full_review(self.slug, self.number, text, self.reviewer)

    def evaluate(self, text: str, issues, lt_ok: bool, scores, findings, round_: Round):
        ev = gates.Evaluation(text, issues, lt_ok, scores, findings)
        round_.gates = gates.gates(self.cfg, ev)
        round_.findings = findings
        round_.penalty = gates.penalty(self.cfg, ev)
        round_.open_notes = [
            f.comment for f in findings if f.offset is None and f.severity != "low"
        ]
        return ev

    def rewrite(self, text: str, passages: list[gates.Passage], round_: Round) -> str:
        """Rewrite the passages from the back so earlier offsets stay valid. Returns the new
        text; round_.changes gets one entry per passage."""
        self.step("rewrite")
        style_model = self.cfg.local_style_rewrite and self.project.genre is not None
        changes: list[PassageChange] = []
        for p in sorted(passages, key=lambda p: p.start, reverse=True):
            original = text[p.start : p.end]
            by = "claude"
            replacement = None
            if style_model and p.style_only:
                from app.finetune import client as style_client

                try:
                    replacement = style_client.rewrite(
                        original, self.project.language, self.project.genre
                    )
                    by = "style_model"
                except AppError:
                    replacement = None
            if replacement is None:
                instruction = "\n".join(
                    [self.texts["intro"], *(f"- {t.reason}" for t in p.targets)]
                )[:2000]
                data = PassageRequest(
                    content=text, start=p.start, end=p.end, instruction=instruction
                )
                with usage_context(action=f"{ACTION}_rewrite"):
                    replacement = passage.rewrite_passage(
                        self.slug, self.number, data, model=self.writer, effort="medium"
                    )
            text = text[: p.start] + replacement + text[p.end :]
            changes.append(
                PassageChange(
                    offset=p.start,
                    before=original,
                    after=replacement,
                    reasons=[t.reason for t in p.targets],
                    by=by,
                )
            )
        round_.changes += list(reversed(changes))
        return text

    # -- loop --

    def loop(self) -> None:
        cfg = self.cfg
        chapter = chapters.get_chapter(self.slug, self.number)
        text = self.draft() if chapter.version_count == 0 else self.stored
        findings: list[AutopilotFinding] | None = None
        # Rewritten passages of the previous round: (start, end) in the new text + findings
        rewritten: list[tuple[int, int, list[AutopilotFinding]]] = []
        best: Round | None = None
        index = 0
        while True:
            index += 1
            round_ = Round(index=index)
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
            round_.version = _latest_version(self.slug, self.number)
            round_.cost_usd = round(self.spent(), 6)
            previous_best = best.penalty if best else None
            if best is None or round_.penalty <= best.penalty:
                best = round_
                self.run.best_round = round_.index
            _save(self.slug, self.run)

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
            self.commit(text, note)
            rewritten = self._new_spans(round_, planned)
            findings = carried

    def _new_spans(self, round_: Round, planned: list[gates.Passage]):
        """Positions of the rewritten passages in the new text (changes are in text order)."""
        spans = []
        shift = 0
        claude_changes = [c for c in round_.changes if c.by != "rule"]
        for p, change in zip(planned, claude_changes[-len(planned) :], strict=True):
            start = p.start + shift
            spans.append((start, start + len(change.after), p.findings))
            shift += len(change.after) - len(change.before)
        return spans

    def reverify(
        self, text: str, carried: list[AutopilotFinding], rewritten
    ) -> list[AutopilotFinding]:
        """Findings for the new text: carried ones re-anchored, the rewritten passages checked
        by the (cheap) verification model."""
        result = review.anchored(text, carried)
        if not rewritten:
            return result
        with_findings = [(a, b, f) for a, b, f in rewritten if f]
        if not with_findings:
            return result
        if self.remaining() <= 0:
            raise _Stop("run_budget")
        self.step("verify")
        with usage_context(action=f"{ACTION}_verify"):
            resolved, new = review.verify(self.slug, text, with_findings, self.verifier)
        flat = [f for _a, _b, fs in with_findings for f in fs]
        open_ = [f for i, f in enumerate(flat) if i not in resolved]
        return result + review.anchored(text, open_) + new

    def restore(self, best: Round | None, last: Round) -> None:
        """If an earlier round was better, make its text the current version again."""
        if best is None or best is last or best.version is None:
            return
        if best.penalty >= last.penalty:
            return
        content = chapters.get_version(self.slug, self.number, best.version).content
        note = self.texts["restore_note"].format(round=best.index)
        self.commit(content, note)
