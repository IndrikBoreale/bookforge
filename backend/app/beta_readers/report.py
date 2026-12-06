"""Phase C of the beta reading run: the overall report (one `complete_model` call).

It reads all reactions in reading order, so the twist check compares a persona's guess in
an early chapter with a later reveal. The engagement curve and stop points are computed
here from the stored reactions, not by Claude. Stored as `beta_readers/report.json`.
"""

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.beta_readers import reading_store as saved
from app.beta_readers import store
from app.beta_readers.models import (
    MAX_TOP_FINDINGS,
    SEVERITIES,
    BetaReport,
    Category,
    CharacterVerdict,
    CurvePoint,
    Ending,
    Persona,
    PersonaCurve,
    PersonaVerdict,
    Reaction,
    Severity,
    TopFinding,
    TwistCheck,
    TwistVerdict,
)
from app.chapters import store as chapters
from app.craft.service import anchor
from app.errors import not_found
from app.jsonfile import JsonDoc
from app.llm.schema import strict_schema
from app.llm.typed import complete_model
from app.projects import store as projects
from app.prompts import load_prompts

T = load_prompts("beta_readers", "report")
REPORT_FILE = ("beta_readers", "report.json")


class _PersonaVerdict(BaseModel):
    persona_id: int
    stars: int
    would_recommend: bool
    would_buy_next: bool
    review: str


class _Twist(BaseModel):
    reveal: str
    chapter: int
    verdict: TwistVerdict
    predicted_in: int
    explanation: str


class _TopFinding(BaseModel):
    chapter: int
    quote: str
    category: Category
    severity: Severity
    explanation: str
    personas: list[int]


class _Report(BaseModel):
    personas: list[_PersonaVerdict]
    twists: list[_Twist]
    characters: list[CharacterVerdict]
    ending: Ending
    top_findings: list[_TopFinding]


SCHEMA = strict_schema(_Report)


class _Answer(BaseModel):
    """The answer validated into the stored models: items that do not fit are dropped and an
    ending that does not fit is empty, so `{}` gives an empty report. An answer that is not
    a JSON object fails the job (`llm.invalid_json`)."""

    personas: list[PersonaVerdict]
    twists: list[TwistCheck]
    characters: list[CharacterVerdict]
    ending: Ending = Field(default_factory=Ending)
    top_findings: list[TopFinding]

    @field_validator("ending", mode="wrap")
    @classmethod
    def _ending(cls, value: Any, handler: Any) -> Ending:
        try:
            return handler(value or {})
        except ValidationError:
            return Ending()


def _reaction_text(t: dict, name: str, r: Reaction) -> str:
    head = f"### {name} (persona_id {r.persona_id}): {t['engagement']} {r.engagement}/10, "
    head += f"{t['continue']}: {r.would_continue}"
    if r.continue_reason:
        head += f" ({r.continue_reason})"
    if r.would_continue == "no" and r.stop_quote:
        head += f'; {t["stop"]}: "{r.stop_quote}"'
    lines = [head]
    if r.impression:
        lines.append(f"{t['impression']}: {r.impression}")
    if r.findings:
        lines.append(f"{t['findings']}:")
        lines += [
            f'- [{f.category}/{f.severity}] "{f.quote}" - {f.explanation}' for f in r.findings
        ]
    if r.characters:
        chars = "; ".join(f"{c.name}: {c.reaction} ({c.reason})" for c in r.characters)
        lines.append(f"{t['characters']}: {chars}")
    if r.guesses:
        lines.append(f"{t['guesses']}: " + "; ".join(r.guesses))
    if r.questions:
        lines.append(f"{t['questions']}: " + "; ".join(r.questions))
    return "\n".join(lines)


def build_prompt(lang: str, personas: list[Persona], by_chapter: dict[int, list[Reaction]]) -> str:
    t = T[lang]
    names = {p.id: p.name for p in personas}
    readers = "\n".join(
        f"- {p.name} (persona_id {p.id}, {t['patience']} {p.patience}): {p.portrait}"
        for p in personas
    )
    parts = [f"## {t['readers']}\n\n{readers}", f"## {t['reactions']}"]
    for n in sorted(by_chapter):
        blocks = [_reaction_text(t, names.get(r.persona_id, ""), r) for r in by_chapter[n]]
        parts.append(f"## {t['chapter']} {n}\n\n" + "\n\n".join(blocks))
    parts.append(t["task"].format(count=MAX_TOP_FINDINGS))
    return "\n\n".join(parts)


def curves(personas: list[Persona], by_chapter: dict[int, list[Reaction]]) -> list[PersonaCurve]:
    result = []
    for p in personas:
        curve = PersonaCurve(persona_id=p.id, name=p.name, points=[])
        for n in sorted(by_chapter):
            r = next((x for x in by_chapter[n] if x.persona_id == p.id), None)
            if r is None:
                continue
            curve.points.append(
                CurvePoint(chapter=n, engagement=r.engagement, would_continue=r.would_continue)
            )
            if r.would_continue == "no" and curve.stop_chapter is None:
                curve.stop_chapter, curve.stop_quote = n, r.stop_quote
        result.append(curve)
    return result


def _top_findings(
    slug: str, raw: list[TopFinding], numbers: list[int], ids: set[int]
) -> list[TopFinding]:
    rank = {s: i for i, s in enumerate(SEVERITIES)}
    texts: dict[int, str] = {}
    findings = []
    for finding in raw:
        if finding.chapter not in numbers:
            continue
        finding.personas = [pid for pid in dict.fromkeys(finding.personas) if pid in ids]
        if finding.chapter not in texts:
            texts[finding.chapter] = chapters.current_content(slug, finding.chapter)
        if found := anchor(texts[finding.chapter], finding.quote):
            finding.offset, finding.length = found
        findings.append(finding)
    findings.sort(key=lambda f: (-len(f.personas), -rank[f.severity]))
    return findings[:MAX_TOP_FINDINGS]


def build(
    slug: str, job_id: int, model: str, numbers: list[int], persona_ids: list[int]
) -> BetaReport:
    project = projects.get_project(slug)
    by_id = {p.id: p for p in store.list_personas(slug)}
    personas = [by_id[i] for i in persona_ids if i in by_id]
    ids = {p.id for p in personas}
    by_chapter = saved.reactions(slug, numbers, [p.id for p in personas])
    raw = complete_model(
        _Answer,
        profile="beta_report",
        system=T[project.language]["system"],
        prompt=build_prompt(project.language, personas, by_chapter),
        schema=SCHEMA,
        model=model,
        max_tokens=32000,
    )
    verdicts: dict[int, PersonaVerdict] = {}
    for verdict in raw.personas:
        if verdict.persona_id in ids and verdict.persona_id not in verdicts:
            verdict.name = by_id[verdict.persona_id].name
            verdicts[verdict.persona_id] = verdict
    for twist in raw.twists:
        if not twist.predicted_in:
            twist.predicted_in = None
    result = BetaReport(
        job_id=job_id,
        model=model,
        created_at=datetime.now(UTC),
        chapters=sorted(by_chapter),
        curves=curves(personas, by_chapter),
        personas=[verdicts[p.id] for p in personas if p.id in verdicts],
        twists=raw.twists,
        characters=raw.characters,
        ending=raw.ending,
        top_findings=_top_findings(slug, raw.top_findings, numbers, ids),
    )
    _write(slug, result)
    return result


_doc = JsonDoc(
    lambda slug: projects.project_dir(slug).joinpath(*REPORT_FILE), BetaReport, lenient=False
)
_write = _doc.save


def load(slug: str) -> BetaReport:
    report = _doc.load(slug)
    if report is None:
        raise not_found("beta.no_report")
    return report
