"""M22: cache of neutral passage versions, backfilled from finished `finetune_jobs`.

The key is sha1("<language>\0<genre>\0<passage>") (see `app/finetune/neutral_cache.py`).
Jobs from before M9 have no genre; the neutral prompt only depends on the language, so
their results are cached for every genre that existed when this step was written."""

import hashlib
import json
import sqlite3

GENRES = ("fantasy", "scifi")

SQL_TABLE = """
CREATE TABLE IF NOT EXISTS neutral_cache (
    key TEXT PRIMARY KEY,
    language TEXT NOT NULL,
    genre TEXT NOT NULL,
    neutral TEXT NOT NULL,
    created_at TEXT NOT NULL
)
"""


def _key(language: str, genre: str, passage: str) -> str:
    return hashlib.sha1(f"{language}\0{genre}\0{passage}".encode()).hexdigest()


def up(conn: sqlite3.Connection) -> None:
    conn.execute(SQL_TABLE)
    jobs = conn.execute(
        "SELECT language, genre, passages, results, created_at, finished_at"
        " FROM finetune_jobs WHERE status = 'ended' ORDER BY id"
    ).fetchall()
    for language, genre, passages_json, results_json, created_at, finished_at in jobs:
        try:
            passages = json.loads(passages_json or "[]")
            results = json.loads(results_json or "{}")
        except ValueError:
            continue
        for genre_name in (genre,) if genre else GENRES:
            for index, passage in enumerate(passages):
                neutral = results.get(str(index))
                if not isinstance(neutral, str) or not neutral.strip():
                    continue
                conn.execute(
                    "INSERT OR IGNORE INTO neutral_cache"
                    " (key, language, genre, neutral, created_at) VALUES (?, ?, ?, ?, ?)",
                    (
                        _key(language, genre_name, passage),
                        language,
                        genre_name,
                        neutral.strip(),
                        finished_at or created_at,
                    ),
                )
