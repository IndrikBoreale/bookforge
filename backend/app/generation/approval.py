"""One Claude call at chapter approval instead of one per feature.

The chapter summary, the timeline proposal and the plot tracking each used to send the whole
chapter in a call of their own. A shared cached prefix cannot help there: the API starts the
cache over whenever the structured-output format changes, and the three answers have three
formats. So the features register their share (`ApprovalPart`) and `analyse` asks for all
of them in one structured answer, the chapter text first and once.

The summary is returned right away (the approval stores it). The other answers wait in
`_results` until the feature's own approval hook takes them (`take`); the hooks still run
on their own and each falls back to its own call when nothing is waiting for it (another
process, a hook run later, a changed chapter)."""

import hashlib
import threading
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel, create_model

from app.chapters import store as chapters
from app.errors import AppError
from app.generation.prompts import T
from app.llm.schema import strict_schema
from app.llm.typed import complete_model
from app.projects import store as projects


@dataclass(frozen=True)
class Prompt:
    """One part's share of the call: its role sentence, its sections without the chapter
    text (Bible, state, threads, ...) and its task."""

    system: str
    context: list[str]
    task: str


@dataclass(frozen=True)
class ApprovalPart:
    key: str
    answer: type[BaseModel]
    # Prompt of the part for (slug, number), or None when it does not apply to the project
    prompt: Callable[[str, int], Prompt | None]


_parts: dict[str, ApprovalPart] = {}
_results: dict[tuple[str, int, str], tuple[str, BaseModel]] = {}
_lock = threading.Lock()
# Summary of 120 to 220 words plus key facts, two short JSON answers, low-effort thinking
MAX_TOKENS = 12000


def register(part: ApprovalPart) -> ApprovalPart:
    _parts[part.key] = part
    return part


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _summary_part(lang: str, number: int) -> Prompt:
    t = T[lang]
    return Prompt(t["summary_system"], [], t["summary_task"].format(number=number))


def answer_models(keys: list[str]) -> tuple[dict, type[BaseModel]]:
    """Schema and answer model of the shared call with the parts `keys`. The API must answer
    every part; a part that still does not fit is read as None, so only its hook falls back
    to its own call and the approval goes on."""
    required = create_model(
        "ApprovalAnalysis", summary=(str, ...), **{k: (_parts[k].answer, ...) for k in keys}
    )
    lenient = create_model(
        "ApprovalAnalysisRead",
        summary=(str, ...),
        **{k: (_parts[k].answer | None, None) for k in keys},
    )
    return strict_schema(required), lenient


def analyse(slug: str, number: int) -> str:
    """The chapter summary; the registered parts' answers wait for their hooks."""
    # Read once: a text saved during the call must not get the answers for this one
    text = chapters.current_content(slug, number)
    project = projects.get_project(slug)
    t = T[project.language]
    prompts = {"summary": _summary_part(project.language, number)}
    for key, part in sorted(_parts.items()):
        prompt = part.prompt(slug, number)
        if prompt is not None:
            prompts[key] = prompt
    keys = [key for key in prompts if key != "summary"]
    schema, answer_model = answer_models(keys)
    chapter = chapters.get_chapter(slug, number)
    heading = t["chapter"].format(number=number) + (f": {chapter.title}" if chapter.title else "")
    sections = [f"## {heading}\n\n{text}"]
    for prompt in prompts.values():
        sections += [s for s in prompt.context if s]
    tasks = "\n\n".join(f"### {key}\n\n{prompt.task}" for key, prompt in prompts.items())
    sections.append(f"{t['approval_task']}\n\n{tasks}")
    result = complete_model(
        answer_model,
        profile="approval_analysis",
        system="\n\n".join(p.system for p in prompts.values()),
        prompt="\n\n".join(sections),
        schema=schema,
        max_tokens=MAX_TOKENS,
    )
    summary = result.summary.strip()
    if not summary:  # Every later chapter would lack this one; the author approves again
        raise AppError(502, "llm.empty")
    fingerprint = _fingerprint(text)
    with _lock:
        for key in keys:
            if getattr(result, key) is not None:
                _results[(slug, number, key)] = (fingerprint, getattr(result, key))
    return summary


def take(slug: str, number: int, key: str) -> BaseModel | None:
    """The answer `analyse` left for part `key`, once, if the chapter is still the same."""
    with _lock:
        found = _results.pop((slug, number, key), None)
    if found is None or found[0] != _fingerprint(chapters.current_content(slug, number)):
        return None
    return found[1]
