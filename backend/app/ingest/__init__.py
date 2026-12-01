"""Text extraction from PDF, EPUB, TXT and Markdown."""

from dataclasses import dataclass
from pathlib import Path

from app.errors import bad_request

SUPPORTED_SUFFIXES = {".pdf", ".epub", ".txt", ".md"}


@dataclass
class Extracted:
    text: str
    title: str | None = None
    author: str | None = None


def extract(path: Path) -> Extracted:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from app.ingest.pdf import extract_pdf

        return extract_pdf(path)
    if suffix == ".epub":
        from app.ingest.epub import extract_epub

        return extract_epub(path)
    if suffix in {".txt", ".md"}:
        from app.ingest.plain import extract_plain

        return extract_plain(path)
    raise bad_request("library.invalid_type", allowed=sorted(SUPPORTED_SUFFIXES))
