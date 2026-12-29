"""Training data for the local style model: word count, pairs from corrections, neutral
rewrites of own texts (Batch API) and export as JSONL in chat format."""

import difflib
import json
import logging
import random
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel

from app import jsonfile
from app.busy import Busy
from app.chapters import store as chapters
from app.chapters.history import author_segments
from app.config import get_settings
from app.db import connect, row_to_dict
from app.errors import AppError, bad_request, conflict
from app.finetune import neutral_cache
from app.genres import service as genres
from app.library import store as library
from app.llm import batch_calls, profiles
from app.llm import client as llm
from app.llm.typed import batch_result
from app.projects import store as projects
from app.projects.models import StyleFamily
from app.prompts import load_prompts
from app.style.passages import chunk_passages
from app.text.analysis import split_paragraphs, words

Language = Literal["de", "en"]
Genre = StyleFamily  # the style model exists per family, not per genre
Readiness = Literal["too_little", "first_try", "good"]

log = logging.getLogger(__name__)

FIRST_TRY_WORDS = 20_000
GOOD_WORDS = 50_000
MAX_PASSAGES = 2_000
VALIDATION_SHARE = 0.1
# Batch price Claude Opus 5.5 (half the standard price), USD per million tokens
BATCH_PRICE_IN, BATCH_PRICE_OUT = 2.0, 10.0
TOKENS_PER_WORD = 1.5

REWRITE_SYSTEM = load_prompts("finetune", "rewrite_system")

NEUTRAL_SYSTEM = load_prompts("finetune", "neutral_system")


class SourceInfo(BaseModel):
    item_id: int
    title: str
    words: int
    from_chapters: bool


class DatasetStatus(BaseModel):
    language: Language
    genre: Genre
    own_words: int
    chapter_words: int
    total_words: int
    readiness: Readiness
    sources: list[SourceInfo]
    passages: int
    new_passages: int
    correction_pairs: int
    neutral_pairs: int
    estimated_cost_usd: float
    job: dict | None
    export: dict | None


def readiness(total: int) -> Readiness:
    if total < FIRST_TRY_WORDS:
        return "too_little"
    return "first_try" if total < GOOD_WORDS else "good"


def own_sources(language: str, genre: str) -> list[SourceInfo]:
    """Own texts whose genre belongs to this family, plus texts without a genre (they count
    for every family)."""
    return [
        SourceInfo(
            item_id=i.id,
            title=i.title,
            words=i.word_count,
            from_chapters=bool(i.source_project),
        )
        for i in library.list_items()
        if i.kind == "own"
        and i.language == language
        and (i.genre is None or genres.family_of(i.genre) == genre)
    ]


def own_passages(language: str, genre: str) -> list[str]:
    """Passages of the own texts; over the cap, new ones are preferred (M22)."""
    passages: list[str] = []
    for source in own_sources(language, genre):
        passages.extend(chunk_passages(library.read_text(source.item_id)))
    return neutral_cache.cap(language, genre, passages, MAX_PASSAGES)


def _paragraph_pairs(before: str, after: str) -> list[tuple[str, str]]:
    """Paragraphs the author reworded compared to the AI version."""
    a, b = split_paragraphs(before), split_paragraphs(after)
    pairs = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag != "replace" or i2 - i1 != j2 - j1:
            continue
        for x, y in zip(a[i1:i2], b[j1:j2], strict=True):
            ratio = difflib.SequenceMatcher(a=x, b=y).ratio()
            # Rewording, but not an entirely new paragraph
            if 0.3 <= ratio < 0.98 and len(words(y)) >= 5:
                pairs.append((x, y))
    return pairs


def correction_pairs(language: str, genre: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for project in projects.list_projects():
        if (
            project.language != language
            or genres.style_family(project) != genre
            or project.translation_of
        ):
            continue
        for chapter in chapters.list_chapters(project.slug):
            if chapter.status != "approved":
                continue
            # Only the author's own edits, not Claude's passage rewrites (M16)
            for ai_text, author_text in author_segments(project.slug, chapter.number):
                pairs.extend(_paragraph_pairs(ai_text, author_text))
    return pairs


# --- Neutral versions via batch ------------------------------------------------------


def _job_row(language: str, genre: str):
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM finetune_jobs WHERE language = ? AND genre IS ?"
            " ORDER BY id DESC LIMIT 1",
            (language, genre),
        ).fetchone()


def _job_info(row) -> dict | None:
    if row is None:
        return None
    row = row_to_dict(row, json_fields=("passages", "results"))
    return {
        "id": row["id"],
        "status": row["status"],
        "passages": len(row["passages"]),
        "done": len(row["results"]),
        "failed": row["failed"],
        "created_at": row["created_at"],
        "finished_at": row["finished_at"],
    }


_starts = Busy()  # (language, genre) of a start on its way


def _close(row, status: str, results: dict[str, str] | None = None, failed: int = 0) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE finetune_jobs SET status = ?, results = ?, failed = ?, finished_at = ?"
            " WHERE id = ?",
            (
                status,
                json.dumps(results or {}, ensure_ascii=False),
                failed,
                datetime.now(UTC).isoformat(),
                row["id"],
            ),
        )


def _resumed(row, passages: list[str]) -> bool:
    """Whether the last job had lost its batch, but goes on as the API has it now. `passages`:
    those without a neutral version; others in the batch are of no use any more."""
    if row is None or row["status"] != "failed":
        return False
    if not set(json.loads(row["passages"])) & set(passages):
        return False
    if not llm.batch_is_there(row["batch_id"]):
        return False
    with connect() as conn:
        conn.execute(
            "UPDATE finetune_jobs SET status = 'in_progress', finished_at = NULL WHERE id = ?",
            (row["id"],),
        )
    return True


def start_neutralize(language: str, genre: str) -> dict | None:
    with _starts.guard((language, genre), "finetune.job_running"):
        return _start(language, genre)


def _start(language: str, genre: str) -> dict | None:
    """Submit a batch for the passages without a cached neutral version. If every
    passage is cached, no batch is sent and the last job is returned unchanged."""
    row = _job_row(language, genre)
    if row and row["status"] == "in_progress":
        raise conflict("finetune.job_running")
    passages = own_passages(language, genre)
    if not passages:
        raise bad_request("finetune.no_own_texts")
    passages = neutral_cache.uncached(language, genre, passages)
    if not passages:
        return _job_info(row)
    if _resumed(row, passages):
        return _job_info(_job_row(language, genre))
    requests = [
        llm.batch_request(
            f"p-{i}",
            system=NEUTRAL_SYSTEM[language],
            prompt=passage,
            max_tokens=2000,
            **profiles.kwargs("finetune_dataset"),
        )
        for i, passage in enumerate(passages)
    ]
    batch_id = llm.batch_submit(requests)
    with connect() as conn:
        conn.execute(
            "INSERT INTO finetune_jobs (language, genre, batch_id, status, passages, created_at)"
            " VALUES (?, ?, ?, 'in_progress', ?, ?)",
            (
                language,
                genre,
                batch_id,
                json.dumps(passages, ensure_ascii=False),
                datetime.now(UTC).isoformat(),
            ),
        )
    return _job_info(_job_row(language, genre))


def poll_neutralize(language: str, genre: str) -> dict | None:
    row = _job_row(language, genre)
    if row is None or row["status"] != "in_progress":
        return _job_info(row)
    try:
        info = llm.batch_poll(row["batch_id"])
    except AppError as exc:
        if not batch_calls.is_lost(exc):
            raise
        log.warning("The batch of neutral versions %s-%s is lost: %s", language, genre, exc.detail)
        _close(row, "failed")
        return _job_info(_job_row(language, genre))
    if info["status"] != "ended":
        return _job_info(row)
    results: dict[str, str] = {}
    failed = 0
    for key, outcome in info.get("results", {}).items():
        try:
            results[key.removeprefix("p-")] = batch_result(outcome)
        except AppError:
            failed += 1
    # First the versions, then the job: a stop in between only stores them once more
    passages = json.loads(row["passages"])
    neutral_cache.store(
        language,
        genre,
        ((passages[int(i)], text) for i, text in results.items() if int(i) < len(passages)),
    )
    _close(row, "ended", results, failed)
    return _job_info(_job_row(language, genre))


def neutral_pairs(language: str, genre: str) -> list[tuple[str, str]]:
    """(neutral, original) for the current passages that have a cached neutral version."""
    passages = own_passages(language, genre)
    cached = neutral_cache.lookup(language, genre, passages)
    return [(cached[p], p) for p in passages if p in cached]


# --- Export -------------------------------------------------------------------------


def export_dir(language: str, genre: str):
    return get_settings().bookforge_data / "finetune" / f"{language}-{genre}"


def _example(language: str, source: str, target: str) -> dict:
    return {
        "messages": [
            {"role": "system", "content": REWRITE_SYSTEM[language]},
            {"role": "user", "content": source},
            {"role": "assistant", "content": target},
        ]
    }


def export(language: str, genre: str) -> dict:
    corrections, neutral = correction_pairs(language, genre), neutral_pairs(language, genre)
    pairs = corrections + neutral
    if not pairs:
        raise bad_request("finetune.no_pairs")
    examples = [_example(language, a, b) for a, b in pairs]
    random.Random(42).shuffle(examples)
    n_val = max(1, int(len(examples) * VALIDATION_SHARE)) if len(examples) > 1 else 0
    val, train = examples[:n_val], examples[n_val:]
    folder = export_dir(language, genre)
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in (("train.jsonl", train), ("val.jsonl", val)):
        with (folder / name).open("w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    meta = {
        "language": language,
        "genre": genre,
        "train": len(train),
        "val": len(val),
        "correction_pairs": len(corrections),
        "neutral_pairs": len(neutral),
        "created_at": datetime.now(UTC).isoformat(),
        "folder": str(folder),
    }
    jsonfile.write_json(folder / "meta.json", meta)
    return meta


def last_export(language: str, genre: str) -> dict | None:
    path = export_dir(language, genre) / "meta.json"
    return json.loads(path.read_text("utf-8")) if path.is_file() else None


def status(language: str, genre: str) -> DatasetStatus:
    sources = own_sources(language, genre)
    own = sum(s.words for s in sources if not s.from_chapters)
    from_chapters = sum(s.words for s in sources if s.from_chapters)
    total = own + from_chapters
    passages = own_passages(language, genre)
    new = neutral_cache.uncached(language, genre, passages)
    passage_words = sum(len(p.split()) for p in new)
    cost = passage_words * TOKENS_PER_WORD * (BATCH_PRICE_IN + BATCH_PRICE_OUT) / 1_000_000
    return DatasetStatus(
        language=language,
        genre=genre,
        own_words=own,
        chapter_words=from_chapters,
        total_words=total,
        readiness=readiness(total),
        sources=sources,
        passages=len(passages),
        new_passages=len(new),
        correction_pairs=len(correction_pairs(language, genre)),
        neutral_pairs=len(neutral_pairs(language, genre)),
        estimated_cost_usd=round(cost, 2),
        job=_job_info(_job_row(language, genre)),
        export=last_export(language, genre),
    )
