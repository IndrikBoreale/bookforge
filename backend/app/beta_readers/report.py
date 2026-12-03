"""Phase C of the beta reading run: the overall report (one `complete_json` call).

It reads all reactions in reading order, so the twist check compares a persona's guess in
an early chapter with a later reveal. The engagement curve and stop points are computed
here from the stored reactions, not by Claude. Stored as `beta_readers/report.json`.
"""

from datetime import UTC, datetime

from app.beta_readers import reading_store as saved
from app.beta_readers import store
from app.beta_readers.models import (
    CATEGORIES,
    MAX_TOP_FINDINGS,
    SEVERITIES,
    BetaReport,
    CharacterVerdict,
    CurvePoint,
    Ending,
    Persona,
    PersonaCurve,
    PersonaVerdict,
    Reaction,
    TopFinding,
    TwistCheck,
)
from app.chapters import store as chapters
from app.craft.service import anchor
from app.errors import not_found
from app.llm import client as llm
from app.llm.tasks import valid_items
from app.projects import store as projects
from app.prompts import load_prompts

T = load_prompts("beta_readers", "report")
REPORT_FILE = ("beta_readers", "report.json")

_TEXT = {"type": "string"}
_INT = {"type": "integer"}
_BOOL = {"type": "boolean"}


def _obj(properties: dict) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _list(item: dict) -> dict:
    return {"type": "array", "items": item}


def _enum(values) -> dict:
    return {"type": "string", "enum": list(values)}


SCHEMA: dict = _obj(
    {
        "personas": _list(
            _obj(
                {
                    "persona_id": _INT,
                    "stars": _INT,
                    "would_recommend": _BOOL,
                    "would_buy_next": _BOOL,
                    "review": _TEXT,
                }
            )
        ),
        "twists": _list(
            _obj(
                {
                    "reveal": _TEXT,
                    "chapter": _INT,
                    "verdict": _enum(("predicted", "fair", "unprepared")),
                    "predicted_in": _INT,
                    "explanation": _TEXT,
                }
            )
        ),
        "characters": _list(
            _obj(
                {
                    "name": _TEXT,
                    "verdict": _enum(("carries", "flat", "annoying")),
                    "consensus": _BOOL,
                    "explanation": _TEXT,
                }
            )
        ),
        "ending": _obj({"payoff": _TEXT, "open_questions": _list(_TEXT)}),
        "top_findings": _list(
            _obj(
                {
                    "chapter": _INT,
                    "quote": _TEXT,
                    "category": _enum(CATEGORIES),
                    "severity": _enum(SEVERITIES),
                    "explanation": _TEXT,
                    "personas": _list(_INT),
                }
            )
        ),
    }
)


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


def _top_findings(slug: str, raw: list, numbers: list[int], ids: set[int]) -> list[TopFinding]:
    rank = {s: i for i, s in enumerate(SEVERITIES)}
    texts: dict[int, str] = {}
    findings = []
    for finding in valid_items(raw, TopFinding):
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
    raw = llm.complete_json(
        system=T[project.language]["system"],
        prompt=build_prompt(project.language, personas, by_chapter),
        schema=SCHEMA,
        model=model,
        max_tokens=32000,
    )
    raw = raw if isinstance(raw, dict) else {}
    verdicts: dict[int, PersonaVerdict] = {}
    for verdict in valid_items(raw.get("personas", []), PersonaVerdict):
        if verdict.persona_id in ids and verdict.persona_id not in verdicts:
            verdict.name = by_id[verdict.persona_id].name
            verdicts[verdict.persona_id] = verdict
    twists = valid_items(raw.get("twists", []), TwistCheck)
    for twist in twists:
        if not twist.predicted_in:
            twist.predicted_in = None
    try:
        ending = Ending.model_validate(raw.get("ending") or {})
    except ValueError:
        ending = Ending()
    result = BetaReport(
        job_id=job_id,
        model=model,
        created_at=datetime.now(UTC),
        chapters=sorted(by_chapter),
        curves=curves(personas, by_chapter),
        personas=[verdicts[p.id] for p in personas if p.id in verdicts],
        twists=twists,
        characters=valid_items(raw.get("characters", []), CharacterVerdict),
        ending=ending,
        top_findings=_top_findings(slug, raw.get("top_findings", []), numbers, ids),
    )
    _write(slug, result)
    return result


def _path(slug: str):
    return projects.project_dir(slug).joinpath(*REPORT_FILE)


def _write(slug: str, result: BetaReport) -> None:
    path = _path(slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    tmp.replace(path)


def load(slug: str) -> BetaReport:
    path = _path(slug)
    if not path.exists():
        raise not_found("beta.no_report")
    return BetaReport.model_validate_json(path.read_text(encoding="utf-8"))
