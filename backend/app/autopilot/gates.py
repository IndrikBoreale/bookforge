"""Quality gates and the repair plan of the autopilot. No model calls in here."""

from dataclasses import dataclass, field

from app.autopilot.models import AutopilotFinding, AutopilotSettings, GateResult
from app.autopilot.review import paragraphs
from app.checks.models import Issue
from app.text.analysis import words

LANGUAGE_KINDS = {"spelling", "grammar", "name"}
TYPOGRAPHY_KINDS = {"typography", "forbidden_word"}
MAX_PASSAGE_WORDS = 1500  # same limit as the manual passage rewrite (M16)

SEVERITY_WEIGHT = {"high": 10.0, "medium": 3.0, "low": 0.5}
ISSUE_WEIGHT = {"language": 1.0, "typography": 0.5, "sentence_length": 1.0}
STYLE_WEIGHT = 2.0


@dataclass
class Evaluation:
    text: str
    issues: list[Issue]
    languagetool: bool
    # (start, end, score) per paragraph; None = style model not available
    scores: list[tuple[int, int, float]] | None
    findings: list[AutopilotFinding]

    @property
    def word_count(self) -> int:
        return len(words(self.text))

    def issues_of(self, kinds: set[str]) -> list[Issue]:
        return [i for i in self.issues if i.kind in kinds]

    def low_paragraphs(self, min_score: float) -> list[tuple[int, int, float]]:
        return [s for s in (self.scores or []) if s[2] < min_score]

    def findings_of(self, source: str, severities=("high", "medium")) -> list[AutopilotFinding]:
        return [f for f in self.findings if f.source == source and f.severity in severities]


def gates(cfg: AutopilotSettings, ev: Evaluation) -> list[GateResult]:
    result: list[GateResult] = []
    if cfg.language_enabled:
        per_1000 = len(ev.issues_of(LANGUAGE_KINDS)) * 1000 / max(1, ev.word_count)
        result.append(
            GateResult(
                key="language",
                value=round(per_1000, 2),
                limit=cfg.language_max_per_1000,
                passed=not ev.languagetool or per_1000 <= cfg.language_max_per_1000,
                skipped=not ev.languagetool,
            )
        )
    if cfg.typography_enabled:
        n = len(ev.issues_of(TYPOGRAPHY_KINDS))
        result.append(
            GateResult(
                key="typography", value=n, limit=cfg.typography_max, passed=n <= cfg.typography_max
            )
        )
    if cfg.sentence_length_enabled:
        n = len(ev.issues_of({"sentence_length"}))
        result.append(
            GateResult(
                key="sentence_length",
                value=n,
                limit=cfg.sentence_length_max,
                passed=n <= cfg.sentence_length_max,
            )
        )
    if cfg.craft_enabled:
        high = len(ev.findings_of("craft", ("high",)))
        medium = len(ev.findings_of("craft", ("medium",)))
        result.append(
            GateResult(
                key="craft",
                value=high + medium,
                limit=cfg.craft_max_high + cfg.craft_max_medium,
                passed=high <= cfg.craft_max_high and medium <= cfg.craft_max_medium,
            )
        )
    if cfg.continuity_enabled:
        n = len(ev.findings_of("continuity"))
        result.append(
            GateResult(
                key="continuity", value=n, limit=cfg.continuity_max, passed=n <= cfg.continuity_max
            )
        )
    if cfg.outline_enabled:
        n = len(ev.findings_of("outline"))
        result.append(
            GateResult(key="outline", value=n, limit=cfg.outline_max, passed=n <= cfg.outline_max)
        )
    if cfg.style_enabled:
        if not ev.scores:
            result.append(
                GateResult(
                    key="style", value=0, limit=cfg.style_max_low_share, passed=True, skipped=True
                )
            )
        else:
            share = len(ev.low_paragraphs(cfg.style_min_score)) / len(ev.scores)
            result.append(
                GateResult(
                    key="style",
                    value=round(share, 3),
                    limit=cfg.style_max_low_share,
                    passed=share <= cfg.style_max_low_share,
                )
            )
    return result


def penalty(cfg: AutopilotSettings, ev: Evaluation) -> float:
    """One number for "how good is this version": lower is better. Used to keep the best
    round and to detect when the rounds stop making progress."""
    total = sum(SEVERITY_WEIGHT[f.severity] for f in ev.findings)
    total += ISSUE_WEIGHT["language"] * len(ev.issues_of(LANGUAGE_KINDS)) if ev.languagetool else 0
    total += ISSUE_WEIGHT["typography"] * len(ev.issues_of(TYPOGRAPHY_KINDS))
    total += ISSUE_WEIGHT["sentence_length"] * len(ev.issues_of({"sentence_length"}))
    if ev.scores:
        total += STYLE_WEIGHT * len(ev.low_paragraphs(cfg.style_min_score))
    return round(total, 2)


# --- Repair plan -------------------------------------------------------------------------


@dataclass
class Target:
    offset: int
    length: int
    weight: float
    reason: str  # instruction line for Claude and the log
    kind: str  # finding, language, sentence_length, style
    finding: AutopilotFinding | None = None


@dataclass
class Passage:
    start: int
    end: int
    targets: list[Target] = field(default_factory=list)

    @property
    def weight(self) -> float:
        return sum(t.weight for t in self.targets)

    @property
    def findings(self) -> list[AutopilotFinding]:
        return [t.finding for t in self.targets if t.finding is not None]

    @property
    def style_only(self) -> bool:
        return all(t.kind == "style" for t in self.targets)


def targets(
    cfg: AutopilotSettings, ev: Evaluation, results: list[GateResult], texts: dict
) -> list[Target]:
    """Everything that fails a gate and can be fixed at a spot in the text."""
    failing = {g.key for g in results if not g.passed}
    found: list[Target] = []
    for finding in ev.findings:
        if finding.offset is None or finding.severity == "low":
            continue
        gate = finding.source
        if gate not in failing:
            continue
        reason = (
            texts["finding"]
            .format(
                comment=finding.comment.strip(),
                suggestion=finding.suggestion.strip(),
                quote=finding.quote.strip(),
            )
            .strip()
        )
        found.append(
            Target(
                finding.offset,
                finding.length,
                SEVERITY_WEIGHT[finding.severity],
                reason,
                "finding",
                finding,
            )
        )
    if "language" in failing:
        for issue in ev.issues_of(LANGUAGE_KINDS):
            message = issue.message or issue.rule_id
            reason = texts["language"].format(message=message, text=issue.text)
            found.append(Target(issue.offset, issue.length, 1.0, reason, "language"))
    if "typography" in failing:
        for issue in ev.issues_of(TYPOGRAPHY_KINDS):
            reason = texts["typography"].format(text=issue.text)
            found.append(Target(issue.offset, issue.length, 0.5, reason, "typography"))
    if "sentence_length" in failing:
        for issue in ev.issues_of({"sentence_length"}):
            reason = texts["sentence_length"].format(text=" ".join(issue.text.split()[:8]) + " …")
            found.append(Target(issue.offset, issue.length, 1.0, reason, "sentence_length"))
    if "style" in failing:
        for start, end, _score in ev.low_paragraphs(cfg.style_min_score):
            found.append(Target(start, end - start, STYLE_WEIGHT, texts["style"], "style"))
    return found


def plan(text: str, found: list[Target], max_passages: int) -> list[Passage]:
    """Group targets into passages along paragraph borders, merge overlapping ones and keep
    the heaviest ones. Returned in text order."""
    spans = paragraphs(text)
    passages: list[Passage] = []
    for target in found:
        end = target.offset + max(1, target.length)
        covered = [(a, b) for a, b in spans if a < end and target.offset < b]
        if not covered:
            continue
        passages.append(Passage(covered[0][0], covered[-1][1], [target]))
    passages.sort(key=lambda p: p.start)
    merged: list[Passage] = []
    for passage in passages:
        if merged and passage.start < merged[-1].end:
            last = merged[-1]
            last.end = max(last.end, passage.end)
            last.targets += passage.targets
        else:
            merged.append(passage)
    fitting = [p for p in merged if len(words(text[p.start : p.end])) <= MAX_PASSAGE_WORDS]
    chosen = sorted(fitting, key=lambda p: p.weight, reverse=True)[:max_passages]
    return sorted(chosen, key=lambda p: p.start)


def typography_fixes(text: str, issues: list[Issue]) -> tuple[str, list[tuple[int, str, str]]]:
    """Apply typography hits with exactly one replacement, without a model.
    Returns the new text and (offset, before, after) per fix."""
    fixes = sorted(
        (i for i in issues if i.kind == "typography" and len(i.replacements) == 1),
        key=lambda i: i.offset,
        reverse=True,
    )
    applied: list[tuple[int, str, str]] = []
    limit = len(text) + 1
    for issue in fixes:
        end = issue.offset + issue.length
        if end > limit or text[issue.offset : end] != issue.text:
            continue
        text = text[: issue.offset] + issue.replacements[0] + text[end:]
        applied.append((issue.offset, issue.text, issue.replacements[0]))
        limit = issue.offset
    return text, list(reversed(applied))
