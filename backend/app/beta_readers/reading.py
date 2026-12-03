"""Phases A and B of the beta reading run (M21), spoiler-free and via the Batch API.

Readers only know what a real reader knows: title, blurb, genre and what they have read so
far. The Story Bible, the outline, scene plans and approval summaries are never used here.

- Phase A: one reader recap per approved chapter (effort low), cached by chapter text hash.
- Phase B: one request per chapter for all active personas: the recaps of the earlier
  approved chapters as reader memory plus the full chapter text. Reactions are reused by an
  input hash of chapter text, earlier recaps, personas and model.
Custom IDs are `ch-<n>`, so cost tracking books every request to its chapter.
"""

import hashlib
import json
from dataclasses import dataclass

from app.beta_readers.models import CATEGORIES, SEVERITIES, Persona, Reaction
from app.beta_readers.personas import _plain
from app.chapters import store as chapters
from app.craft.service import anchor
from app.errors import AppError
from app.genres import service as genres
from app.llm import client as llm
from app.llm.tasks import valid_items
from app.marketing import service as marketing
from app.projects.models import Project
from app.prompts import load_prompts

T = load_prompts("beta_readers", "reading")

RECAP_MAX_TOKENS = 4000
REACTION_MAX_TOKENS = 24000

_TEXT = {"type": "string"}
_STRINGS = {"type": "array", "items": _TEXT}

REACTION_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "readers": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "persona_id": {"type": "integer"},
                    "engagement": {"type": "integer"},
                    "would_continue": {"type": "string", "enum": ["yes", "hesitant", "no"]},
                    "continue_reason": _TEXT,
                    "stop_quote": _TEXT,
                    "impression": _TEXT,
                    "findings": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "quote": _TEXT,
                                "category": {"type": "string", "enum": list(CATEGORIES)},
                                "severity": {"type": "string", "enum": list(SEVERITIES)},
                                "explanation": _TEXT,
                            },
                            "required": ["quote", "category", "severity", "explanation"],
                            "additionalProperties": False,
                        },
                    },
                    "characters": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": _TEXT,
                                "reaction": {
                                    "type": "string",
                                    "enum": ["likes", "indifferent", "annoyed"],
                                },
                                "reason": _TEXT,
                            },
                            "required": ["name", "reaction", "reason"],
                            "additionalProperties": False,
                        },
                    },
                    "guesses": _STRINGS,
                    "questions": _STRINGS,
                },
                "required": [
                    "persona_id",
                    "engagement",
                    "would_continue",
                    "continue_reason",
                    "stop_quote",
                    "impression",
                    "findings",
                    "characters",
                    "guesses",
                    "questions",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["readers"],
    "additionalProperties": False,
}


@dataclass
class Book:
    """The approved chapters as a reader sees them: number -> (title, text, text hash)."""

    titles: dict[int, str]
    texts: dict[int, str]
    hashes: dict[int, str]

    @property
    def numbers(self) -> list[int]:
        return sorted(self.texts)


def digest(*parts: str) -> str:
    h = hashlib.sha256()
    for part in parts:
        h.update(part.encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()[:16]


def approved_book(slug: str) -> Book:
    titles, texts, hashes = {}, {}, {}
    for chapter in chapters.list_chapters(slug):
        if chapter.status != "approved":
            continue
        text = chapters.current_content(slug, chapter.number)
        titles[chapter.number] = chapter.title
        texts[chapter.number] = text
        hashes[chapter.number] = digest(text)
    return Book(titles, texts, hashes)


def persona_key(personas: list[Persona]) -> str:
    data = [p.model_dump(exclude={"created_at", "updated_at", "active"}) for p in personas]
    return digest(json.dumps(data, ensure_ascii=False, sort_keys=True))


def _heading(t: dict, number: int, title: str) -> str:
    return f"{t['chapter']} {number}" + (f": {title}" if title else "")


def _book_section(project: Project, t: dict) -> str:
    lines = [f"## {t['book']}", f"{t['title']}: {project.title}"]
    if blurb := _plain(marketing.get_texts(project.slug).blurb):
        lines.append(f"### {t['blurb']}\n\n{blurb}")
    if genre := genres.prompt_section(project):
        lines.append(f"### {t['genre']}\n\n{genre}")
    return "\n\n".join(lines)


def _persona_block(p: Persona, t: dict) -> str:
    rows = [
        (t["portrait"], p.portrait),
        (t["age_group"], p.age_group),
        (t["habits"], p.reading_habits),
        (t["expectations"], p.genre_expectations),
        (t["focus"], ", ".join(p.focus)),
        (t["peeves"], "; ".join(p.pet_peeves)),
        (t["patience"], p.patience),
    ]
    body = "\n".join(f"- {label}: {value}" for label, value in rows if value)
    return f"### {p.name} (persona_id {p.id})\n{body}"


def system_prompt(project: Project, personas: list[Persona]) -> str:
    """The same in every phase B call of a run, so the prompt cache applies."""
    t = T[project.language]
    readers = "\n\n".join(_persona_block(p, t) for p in personas)
    return f"{t['system']}\n\n{_book_section(project, t)}\n\n## {t['readers']}\n\n{readers}"


def recap_request(project: Project, book: Book, number: int, model: str) -> dict:
    t = T[project.language]
    prompt = f"## {_heading(t, number, book.titles[number])}\n\n{book.texts[number]}\n\n" + t[
        "recap_task"
    ].format(number=number)
    system = f"{t['recap_system']}\n\n{t['title']}: {project.title}"
    return llm.batch_request(
        f"ch-{number}",
        system=system,
        prompt=prompt,
        model=model,
        max_tokens=RECAP_MAX_TOKENS,
        effort="low",
    )


def earlier_recaps(book: Book, recaps: dict[int, str], number: int) -> list[tuple[int, str]]:
    """The recaps a reader remembers before chapter n: approved chapters 1..n-1."""
    return [(n, recaps[n]) for n in book.numbers if n < number and n in recaps]


def reaction_prompt(project: Project, book: Book, number: int, recaps: dict[int, str]) -> str:
    t = T[project.language]
    parts = []
    if memory := earlier_recaps(book, recaps, number):
        lines = [f"### {_heading(t, n, book.titles[n])}\n\n{recap}" for n, recap in memory]
        parts.append(f"## {t['memory']}\n\n" + "\n\n".join(lines))
    parts.append(f"## {_heading(t, number, book.titles[number])}\n\n{book.texts[number]}")
    parts.append(t["task"].format(number=number))
    return "\n\n".join(parts)


def input_hash(book: Book, number: int, recaps: dict[int, str], key: str, model: str) -> str:
    memory = [f"{n}:{recap}" for n, recap in earlier_recaps(book, recaps, number)]
    return digest(book.hashes[number], *memory, key, model)


def reaction_request(system: str, prompt: str, number: int, model: str) -> dict:
    return llm.batch_request(
        f"ch-{number}",
        system=system,
        prompt=prompt,
        schema=REACTION_SCHEMA,
        model=model,
        max_tokens=REACTION_MAX_TOKENS,
    )


def parse_recap(outcome: dict) -> str:
    if not outcome.get("ok"):
        raise AppError(502, outcome.get("error") or "batch.missing")
    recap = str(outcome.get("text", "")).strip()
    if not recap:
        raise AppError(502, "llm.empty")
    return recap


def parse_reactions(outcome: dict, text: str, persona_ids: list[int]) -> list[Reaction]:
    """Valid reactions of the run's personas (one each), with anchored finding quotes."""
    if not outcome.get("ok"):
        raise AppError(502, outcome.get("error") or "batch.missing")
    try:
        raw = json.loads(outcome["text"])
    except (ValueError, KeyError):
        raise AppError(502, "llm.invalid_json") from None
    wanted = set(persona_ids)
    result: dict[int, Reaction] = {}
    for reaction in valid_items(raw.get("readers", []), Reaction):
        if reaction.persona_id in wanted and reaction.persona_id not in result:
            for finding in reaction.findings:
                if found := anchor(text, finding.quote):
                    finding.offset, finding.length = found
            result[reaction.persona_id] = reaction
    if not result:
        raise AppError(502, "beta.no_reactions")
    return [result[pid] for pid in persona_ids if pid in result]
