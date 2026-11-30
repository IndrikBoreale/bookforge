from pathlib import Path

from app.ingest import Extracted
from app.ingest.cleanup import normalize_whitespace


def extract_plain(path: Path) -> Extracted:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    return Extracted(text=normalize_whitespace(text))
