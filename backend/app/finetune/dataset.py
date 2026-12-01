"""Trainingsdaten für das lokale Stilmodell: Wortmenge, Paare aus Korrekturen, neutrale
Umschreibungen eigener Texte (Batch-API) und Export als JSONL im Chat-Format."""

import difflib
import json
import random
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel

from app.chapters import store as chapters
from app.config import get_settings
from app.db import connect
from app.errors import bad_request, conflict
from app.library import store as library
from app.llm import client as llm
from app.projects import store as projects
from app.style.passages import chunk_passages
from app.text.analysis import split_paragraphs, words

Language = Literal["de", "en"]
Genre = Literal["fantasy", "scifi"]
Readiness = Literal["too_little", "first_try", "good"]

FIRST_TRY_WORDS = 20_000
GOOD_WORDS = 50_000
MAX_PASSAGES = 2_000
VALIDATION_SHARE = 0.1
AI_KINDS = {"generated", "regenerated", "translated"}
# Batch-Preis Claude Opus 5.5 (halber Standardpreis), USD je Million Token
BATCH_PRICE_IN, BATCH_PRICE_OUT = 2.0, 10.0
TOKENS_PER_WORD = 1.5

REWRITE_SYSTEM = {
    "de": "Überarbeite den Absatz im persönlichen Stil des Autors. Inhalt bleibt gleich.",
    "en": "Revise the paragraph in the author's personal style. Keep the content.",
}

NEUTRAL_SYSTEM = {
    "de": (
        "Du schreibst literarische Absätze in eine neutrale, sachliche Standardsprache um: "
        "gleicher Inhalt, gleiche Reihenfolge, gleiche Länge, aber ohne die persönliche "
        "Wortwahl, den Rhythmus und die Bilder des Originals. Gib nur den umgeschriebenen "
        "Text aus."
    ),
    "en": (
        "You rewrite literary paragraphs into neutral, plain standard prose: same content, "
        "same order, same length, but without the original's personal word choice, rhythm "
        "and imagery. Output only the rewritten text."
    ),
}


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
    """Eigene Texte dieses Genres plus Texte ohne Genre (gelten für beide)."""
    return [
        SourceInfo(
            item_id=i.id,
            title=i.title,
            words=i.word_count,
            from_chapters=bool(i.source_project),
        )
        for i in library.list_items()
        if i.kind == "own" and i.language == language and i.genre in (None, genre)
    ]


def own_passages(language: str, genre: str) -> list[str]:
    passages: list[str] = []
    for source in own_sources(language, genre):
        passages.extend(chunk_passages(library.read_text(source.item_id)))
    return passages[:MAX_PASSAGES]


def _paragraph_pairs(before: str, after: str) -> list[tuple[str, str]]:
    """Absätze, die der Autor gegenüber der KI-Fassung umformuliert hat."""
    a, b = split_paragraphs(before), split_paragraphs(after)
    pairs = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag != "replace" or i2 - i1 != j2 - j1:
            continue
        for x, y in zip(a[i1:i2], b[j1:j2], strict=True):
            ratio = difflib.SequenceMatcher(a=x, b=y).ratio()
            # Umformulierung, aber kein völlig neuer Absatz
            if 0.3 <= ratio < 0.98 and len(words(y)) >= 5:
                pairs.append((x, y))
    return pairs


def correction_pairs(language: str, genre: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for project in projects.list_projects():
        if project.language != language or project.genre != genre or project.translation_of:
            continue
        for chapter in chapters.list_chapters(project.slug):
            if chapter.status != "approved":
                continue
            versions = chapters.list_versions(project.slug, chapter.number)
            last_ai = next((v for v in versions if v.kind in AI_KINDS), None)
            if last_ai is None:
                continue
            ai_text = chapters.get_version(project.slug, chapter.number, last_ai.version).content
            final = chapters.current_content(project.slug, chapter.number)
            pairs.extend(_paragraph_pairs(ai_text, final))
    return pairs


# --- Neutrale Fassungen per Batch -------------------------------------------------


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
    return {
        "id": row["id"],
        "status": row["status"],
        "passages": len(json.loads(row["passages"])),
        "done": len(json.loads(row["results"])),
        "failed": row["failed"],
        "created_at": row["created_at"],
        "finished_at": row["finished_at"],
    }


def start_neutralize(language: str, genre: str) -> dict:
    row = _job_row(language, genre)
    if row and row["status"] == "in_progress":
        raise conflict("finetune.job_running")
    passages = own_passages(language, genre)
    if not passages:
        raise bad_request("finetune.no_own_texts")
    requests = [
        llm.batch_request(
            f"p-{i}",
            system=NEUTRAL_SYSTEM[language],
            prompt=passage,
            max_tokens=2000,
            effort="low",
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
    if row is None or row["status"] == "ended":
        return _job_info(row)
    info = llm.batch_poll(row["batch_id"])
    if info["status"] != "ended":
        return _job_info(row)
    results = {}
    failed = 0
    for key, outcome in info.get("results", {}).items():
        if outcome.get("ok") and outcome.get("text", "").strip():
            results[key.removeprefix("p-")] = outcome["text"].strip()
        else:
            failed += 1
    with connect() as conn:
        conn.execute(
            "UPDATE finetune_jobs SET status = 'ended', results = ?, failed = ?, finished_at = ?"
            " WHERE id = ?",
            (
                json.dumps(results, ensure_ascii=False),
                failed,
                datetime.now(UTC).isoformat(),
                row["id"],
            ),
        )
    return _job_info(_job_row(language, genre))


def neutral_pairs(language: str, genre: str) -> list[tuple[str, str]]:
    row = _job_row(language, genre)
    if row is None or row["status"] != "ended":
        # Ein laufender Job kann ältere, fertige Ergebnisse nicht ersetzen
        with connect() as conn:
            row = conn.execute(
                "SELECT * FROM finetune_jobs WHERE language = ? AND genre IS ?"
                " AND status = 'ended' ORDER BY id DESC LIMIT 1",
                (language, genre),
            ).fetchone()
    if row is None:
        return []
    passages = json.loads(row["passages"])
    results = json.loads(row["results"])
    return [(results[str(i)], p) for i, p in enumerate(passages) if str(i) in results]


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
    (folder / "meta.json").write_text(json.dumps(meta, indent=2), "utf-8")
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
    passage_words = sum(len(p.split()) for p in passages)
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
        correction_pairs=len(correction_pairs(language, genre)),
        neutral_pairs=len(neutral_pairs(language, genre)),
        estimated_cost_usd=round(cost, 2),
        job=_job_info(_job_row(language, genre)),
        export=last_export(language, genre),
    )
