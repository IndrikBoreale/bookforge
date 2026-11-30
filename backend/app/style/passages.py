"""Passagen aus der Bibliothek als Stilbeispiele, mit semantischer Suche über Embeddings."""

import logging
from collections.abc import Callable, Sequence
from functools import lru_cache

import numpy as np

from app.config import get_settings
from app.db import connect
from app.library import store as library
from app.text.analysis import split_paragraphs, words

log = logging.getLogger(__name__)

MIN_WORDS = 120
MAX_WORDS = 300
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

Embedder = Callable[[Sequence[str]], np.ndarray]


def chunk_passages(text: str) -> list[str]:
    """Ganze Absätze zu Passagen von etwa MIN_WORDS bis MAX_WORDS Wörtern bündeln."""
    passages: list[str] = []
    current: list[str] = []
    count = 0
    for paragraph in split_paragraphs(text):
        n = len(words(paragraph))
        if current and count + n > MAX_WORDS:
            if count >= MIN_WORDS:
                passages.append("\n\n".join(current))
            current, count = [], 0
        if n > MAX_WORDS:
            continue  # überlange Blöcke (oft Extraktionsreste) auslassen
        current.append(paragraph)
        count += n
    if current and count >= MIN_WORDS:
        passages.append("\n\n".join(current))
    return passages


@lru_cache
def _fastembed_model():
    from fastembed import TextEmbedding

    cache = get_settings().bookforge_data / "models" / "fastembed"
    return TextEmbedding(EMBEDDING_MODEL, cache_dir=str(cache))


def fastembed_embedder(texts: Sequence[str]) -> np.ndarray:
    return np.array(list(_fastembed_model().embed(list(texts))), dtype=np.float32)


_embedder: Embedder = fastembed_embedder


def set_embedder(embedder: Embedder) -> None:
    """Für Tests: Embedding-Funktion austauschen."""
    global _embedder
    _embedder = embedder


def _normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1
    return (vectors / norms).astype(np.float32)


def index_item(item_id: int) -> None:
    """Passagen bilden und einbetten. Läuft als Hintergrundaufgabe nach dem Upload."""
    try:
        passages = chunk_passages(library.read_text(item_id))
        with connect() as conn:
            conn.execute("DELETE FROM passages WHERE item_id = ?", (item_id,))
            conn.executemany(
                "INSERT INTO passages (item_id, position, text) VALUES (?, ?, ?)",
                [(item_id, i, p) for i, p in enumerate(passages)],
            )
        if not passages:
            library.set_index_status(item_id, "ready")
            return
        try:
            vectors = _normalize(_embedder(passages))
        except Exception:
            log.exception("Embedding-Modell nicht verfügbar")
            library.set_index_status(item_id, "unavailable")
            return
        with connect() as conn:
            rows = conn.execute(
                "SELECT id FROM passages WHERE item_id = ? ORDER BY position", (item_id,)
            ).fetchall()
            conn.executemany(
                "UPDATE passages SET vector = ? WHERE id = ?",
                [(vec.tobytes(), row["id"]) for vec, row in zip(vectors, rows, strict=True)],
            )
        library.set_index_status(item_id, "ready")
    except Exception:
        log.exception("Indexierung fehlgeschlagen")
        library.set_index_status(item_id, "failed")


def search(query: str, item_ids: list[int], limit: int = 5) -> list[dict]:
    """Passagen aus den gewählten Quellen, die dem Suchtext inhaltlich am nächsten sind.
    Das Quellgewicht verstärkt die Ähnlichkeit, damit eigene Texte bevorzugt werden."""
    if not item_ids:
        return []
    placeholders = ",".join("?" * len(item_ids))
    with connect() as conn:
        rows = conn.execute(
            "SELECT p.id, p.item_id, p.text, p.vector, i.weight, i.title FROM passages p"
            f" JOIN library_items i ON i.id = p.item_id WHERE p.item_id IN ({placeholders})"
            " AND p.vector IS NOT NULL",
            item_ids,
        ).fetchall()
    if not rows:
        return []
    matrix = np.stack([np.frombuffer(r["vector"], dtype=np.float32) for r in rows])
    query_vec = _normalize(_embedder([query]))[0]
    similarity = matrix @ query_vec
    weights = np.array([r["weight"] for r in rows], dtype=np.float32)
    scores = similarity * (1 + 0.1 * weights)
    order = np.argsort(-scores)[:limit]
    return [
        {
            "item_id": rows[i]["item_id"],
            "title": rows[i]["title"],
            "text": rows[i]["text"],
            "score": round(float(scores[i]), 4),
        }
        for i in order
    ]
