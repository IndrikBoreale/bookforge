"""Library: reference books and own texts in data/library/<id>/."""

import hashlib
import logging
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

from app import jsonfile
from app.config import get_settings
from app.db import connect
from app.errors import AppError, bad_request, not_found
from app.ingest import SUPPORTED_SUFFIXES, extract
from app.library.models import (
    DEFAULT_WEIGHT,
    LibraryItem,
    LibraryItemDetail,
    LibraryItemUpdate,
    LibraryKind,
)
from app.style.metrics import TextMetrics, compute_metrics
from app.table import Table
from app.text.analysis import detect_language

log = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 200 * 1024 * 1024
TEXT_FILE = "text.md"


def library_root() -> Path:
    root = get_settings().bookforge_data / "library"
    root.mkdir(parents=True, exist_ok=True)
    return root


def item_dir(item_id: int) -> Path:
    return library_root() / str(item_id)


def _safe_filename(name: str) -> str:
    base = Path(name).name
    suffix = Path(base).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise bad_request("library.invalid_type", allowed=sorted(SUPPORTED_SUFFIXES))
    stem = re.sub(r"[^\w\- ]+", "", Path(base).stem, flags=re.UNICODE).strip() or "buch"
    return f"{stem}{suffix}"


# Global database: the key passed as the first argument is ignored
GLOBAL = "global"
_items = Table(
    "library_items",
    LibraryItem,
    not_found_code="library.not_found",
    connect=lambda _key: connect(),
)


def list_items() -> list[LibraryItem]:
    return _items.list(GLOBAL, order="created_at DESC")


def _get_row(item_id: int):
    with connect() as conn:
        row = conn.execute("SELECT * FROM library_items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise not_found("library.not_found", id=item_id)
    return row


def text_fingerprint(text: str) -> str:
    """Content fingerprint so devices recognize the same book without the text."""
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()


def fingerprint(item_id: int) -> str | None:
    row = _get_row(item_id)
    if row["fingerprint"]:
        return row["fingerprint"]
    try:
        value = text_fingerprint(read_text(item_id))
    except (AppError, OSError, ValueError):  # Missing, locked or not UTF-8
        log.warning("No fingerprint for library item %s", item_id, exc_info=True)
        return None
    with connect() as conn:
        conn.execute("UPDATE library_items SET fingerprint = ? WHERE id = ?", (value, item_id))
    return value


def get_item(item_id: int) -> LibraryItem:
    return _items.get(GLOBAL, item_id)


def get_metrics(item_id: int) -> TextMetrics | None:
    raw = _get_row(item_id)["metrics"]
    return TextMetrics.model_validate_json(raw) if raw else None


def read_text(item_id: int) -> str:
    path = item_dir(item_id) / TEXT_FILE
    if not path.is_file():
        raise not_found("library.not_found", id=item_id)
    return jsonfile.read_text(path)


def get_detail(item_id: int, excerpt_words: int = 120) -> LibraryItemDetail:
    item = get_item(item_id)
    excerpt = " ".join(read_text(item_id).split()[:excerpt_words])
    return LibraryItemDetail(**item.model_dump(), metrics=get_metrics(item_id), excerpt=excerpt)


def add_item(filename: str, content: bytes, kind: LibraryKind) -> LibraryItem:
    if len(content) > MAX_UPLOAD_BYTES:
        raise bad_request("library.too_large", max_mb=MAX_UPLOAD_BYTES // (1024 * 1024))
    safe_name = _safe_filename(filename)
    now = datetime.now(UTC).isoformat()

    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO library_items (title, kind, language, weight, filename, created_at)"
            " VALUES (?, ?, 'de', ?, ?, ?)",
            (Path(safe_name).stem, kind, DEFAULT_WEIGHT[kind], safe_name, now),
        )
        item_id = cur.lastrowid

    folder = item_dir(item_id)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        original = folder / safe_name
        original.write_bytes(content)
        extracted = extract(original)
        if len(extracted.text.split()) < 20:
            raise bad_request("library.no_text")
        (folder / TEXT_FILE).write_text(extracted.text, "utf-8")
        language = detect_language(extracted.text)
        metrics = compute_metrics(extracted.text, language)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        with connect() as conn:
            conn.execute("DELETE FROM library_items WHERE id = ?", (item_id,))
        raise

    with connect() as conn:
        conn.execute(
            "UPDATE library_items SET title=?, author=?, language=?, word_count=?, metrics=?"
            " WHERE id=?",
            (
                (extracted.title or Path(safe_name).stem).strip()[:300],
                (extracted.author or "").strip()[:300],
                language,
                metrics.word_count,
                metrics.model_dump_json(),
                item_id,
            ),
        )
    return get_item(item_id)


def update_item(item_id: int, data: LibraryItemUpdate) -> LibraryItem:
    current = get_item(item_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if "genre" in changes:
        changes["genre"] = None if changes["genre"] == "both" else changes["genre"]
    if "kind" in changes and "weight" not in changes:
        changes["weight"] = DEFAULT_WEIGHT[changes["kind"]]
    recompute = "language" in changes and changes["language"] != current.language
    updated = _items.update(GLOBAL, item_id, changes)
    if recompute:
        metrics = compute_metrics(read_text(item_id), updated.language)
        updated = _items.update(GLOBAL, item_id, {"metrics": metrics.model_dump_json()})
    return updated


def set_index_status(item_id: int, status: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE library_items SET index_status=? WHERE id=?", (status, item_id))


def delete_item(item_id: int) -> None:
    _items.delete(GLOBAL, item_id)
    shutil.rmtree(item_dir(item_id), ignore_errors=True)
