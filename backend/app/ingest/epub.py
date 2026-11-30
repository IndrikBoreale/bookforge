import warnings
from pathlib import Path

from bs4 import BeautifulSoup

from app.errors import bad_request
from app.ingest import Extracted
from app.ingest.cleanup import normalize_whitespace

BLOCK_TAGS = ["p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "li", "div"]


def _html_to_text(html: bytes) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "head"]):
        tag.decompose()
    blocks = []
    for el in soup.find_all(BLOCK_TAGS):
        # Nur innerste Blöcke nehmen, damit Text nicht doppelt erscheint.
        if el.find(BLOCK_TAGS):
            continue
        text = " ".join(el.get_text(" ").split())
        if text:
            blocks.append(text)
    return "\n\n".join(blocks)


def extract_epub(path: Path) -> Extracted:
    from ebooklib import ITEM_DOCUMENT, epub

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            book = epub.read_epub(str(path), options={"ignore_ncx": True})
    except Exception:
        raise bad_request("library.unreadable") from None

    parts = []
    for item_id, _linear in book.spine:
        item = book.get_item_with_id(item_id)
        if item is not None and item.get_type() == ITEM_DOCUMENT:
            text = _html_to_text(item.get_content())
            if text:
                parts.append(text)

    def meta(name: str) -> str | None:
        values = book.get_metadata("DC", name)
        return values[0][0] if values else None

    return Extracted(
        text=normalize_whitespace("\n\n".join(parts)), title=meta("title"), author=meta("creator")
    )
