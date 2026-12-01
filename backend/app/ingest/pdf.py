import re
from collections import Counter
from pathlib import Path

from app.errors import bad_request
from app.ingest import Extracted
from app.ingest.cleanup import dehyphenate, join_wrapped_lines, normalize_whitespace


def _line_key(line: str) -> str:
    """Neutralize page numbers so 'Kapitel 3 · 12' and '· 13' count as the same."""
    return re.sub(r"\d+", "#", line.strip().lower())


def _strip_running_lines(pages: list[list[str]]) -> list[list[str]]:
    """Remove headers/footers and page numbers that are identical on many pages."""
    if len(pages) < 3:
        return [[ln for ln in p if not re.fullmatch(r"\s*\d+\s*", ln)] for p in pages]
    edge_counts: Counter[str] = Counter()
    for lines in pages:
        candidates = {_line_key(ln) for ln in lines[:2] + lines[-2:] if ln.strip()}
        edge_counts.update(candidates)
    threshold = max(3, int(len(pages) * 0.3))
    running = {key for key, count in edge_counts.items() if count >= threshold}

    cleaned = []
    for lines in pages:
        keep = []
        for idx, line in enumerate(lines):
            at_edge = idx < 2 or idx >= len(lines) - 2
            if at_edge and (_line_key(line) in running or re.fullmatch(r"\s*\d+\s*", line)):
                continue
            keep.append(line)
        cleaned.append(keep)
    return cleaned


def extract_pdf(path: Path) -> Extracted:
    import pymupdf

    try:
        doc = pymupdf.open(path)
    except Exception:
        raise bad_request("library.unreadable") from None

    with doc:
        pages: list[list[str]] = []
        for page in doc:
            blocks = page.get_text("blocks", sort=True)
            lines: list[str] = []
            for block in blocks:
                if block[6] != 0:  # no text block
                    continue
                block_lines = [ln for ln in block[4].split("\n") if ln.strip()]
                if block_lines:
                    lines.extend(block_lines)
                    lines.append("")  # block boundary = paragraph boundary
            pages.append(lines)
        title = (doc.metadata or {}).get("title") or None
        author = (doc.metadata or {}).get("author") or None

    pages = _strip_running_lines(pages)
    text = "\n".join("\n".join(lines) for lines in pages)
    text = normalize_whitespace(dehyphenate(text))
    text = join_wrapped_lines(text)
    if len(text.split()) < 20:
        # Scanned PDFs without a text layer
        raise bad_request("library.no_text")
    return Extracted(text=text, title=title, author=author)
