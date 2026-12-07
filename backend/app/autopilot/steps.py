"""Single steps of an autopilot run (draft, check, review, rewrite, verify) and the run's
bookkeeping; the round loop that calls them lives in `loop.py`."""

import logging

from app.autopilot import gates, review, state
from app.autopilot.estimate import _models
from app.autopilot.models import (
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
from app.costs import tracker
from app.costs.tracker import usage_context
from app.errors import AppError
from app.generation import passage, pipeline
from app.genres import service as genres
from app.llm import client as llm
from app.llm import profiles
from app.projects import store as projects

log = logging.getLogger(__name__)

ACTION = "autopilot"


class _Stop(Exception):
    def __init__(self, reason: StopReason) -> None:
        self.reason = reason


class _Steps:
    """State and single steps of one autopilot run; the round loop is `loop._Runner`."""

    def __init__(self, slug: str, number: int, cfg: AutopilotSettings, run: AutopilotRun):
        self.slug = slug
        self.number = number
        self.cfg = cfg
        self.run = run
        self.project = projects.get_project(slug)
        self.texts = REWRITE[self.project.language]
        _writer, self.reviewer, self.verifier = _models(cfg)
        self.stored = chapters.current_content(slug, number).strip()

    # -- bookkeeping --

    def spent(self) -> float:
        return tracker.spent_since(self.slug, self.number, self.run.started_at.isoformat(), ACTION)

    def step(self, name) -> None:
        if state.is_cancelled(self.slug, self.number):
            raise _Stop("cancelled")
        self.run.step = name
        self.run.cost_usd = round(self.spent(), 6)
        state._save(self.slug, self.run)

    def remaining(self) -> float:
        return self.cfg.max_cost_usd - self.spent()

    def commit(self, text: str, note: str, kind: str = "autopilot") -> int | None:
        """Store the text as a new version unless the author changed the chapter meanwhile."""
        text = text.strip()
        if chapters.current_content(self.slug, self.number).strip() != self.stored:
            raise _Stop("text_changed")
        if text == self.stored:
            return state._latest_version(self.slug, self.number)
        chapters.add_version(self.slug, self.number, text, kind, note)
        self.stored = text
        return state._latest_version(self.slug, self.number)

    # -- steps --

    def draft(self) -> str:
        self.step("draft")
        # Same layout as the normal draft: chapter context as cached prefix, the Bible block
        # behind it (blocks.split_changing), so a Bible change keeps the prefix readable.
        system, base, task, _kind = pipeline.draft_parts(self.slug, self.number, "")
        with usage_context(action=f"{ACTION}_draft"):
            text = llm.complete(
                system=system,
                prefix=base,
                prompt=task,
                max_tokens=64000,
                **profiles.kwargs("autopilot_draft"),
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
        family = genres.style_family(self.project)
        style_model = self.cfg.local_style_rewrite and family is not None
        changes: list[PassageChange] = []
        for p in sorted(passages, key=lambda p: p.start, reverse=True):
            original = text[p.start : p.end]
            by = "claude"
            replacement = None
            if style_model and p.style_only:
                from app.finetune import client as style_client

                try:
                    replacement = style_client.rewrite(original, self.project.language, family)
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
                        self.slug, self.number, data, **profiles.kwargs("autopilot_passage")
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
