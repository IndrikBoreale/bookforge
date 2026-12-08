"""A long test book written straight into the store: chapters with text and summaries, and
a Bible larger than the full-Bible limit (context budget tests and measurements)."""

from app.bible import store as bible
from app.bible.models import EntityCreate
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate


def write_book(slug: str, count: int, words: int = 300) -> None:
    for n in range(1, count + 1):
        chapters.create_chapter(slug, ChapterCreate(title=f"Teil {n}", brief=f"Plan {n}"))
        text = " ".join(f"Wort{n}x{i}" for i in range(words)) + "."
        chapters.add_version(slug, n, text, "generated")
        chapters.mark_approved(slug, n, f"Zusammenfassung von Kapitel {n}. " * 20)


def big_bible(slug: str, count: int = 60) -> None:
    for i in range(count):
        bible.create_entity(
            slug,
            EntityCreate(type="character", name=f"Figur{i:02d}", description="Beschreibung " * 20),
        )
