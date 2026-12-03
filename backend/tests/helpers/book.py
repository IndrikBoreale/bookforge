"""Chapter texts and a helper that writes them straight into a project (export tests)."""

from app.chapters import store as chapters
from app.chapters.models import ChapterCreate

CH1 = (
    "Mara stieg zum *alten* Leuchtturm hinauf.\n\n"
    '"Kommst du?", rief Jonas - wie jeden Abend... Mara schwieg.\n\n'
    "* * *\n\n"
    "Sie zündete die Lampe an. Der Wind war kalt und nass."
)
CH2 = (
    "Am Morgen lag Nebel über Skarvik. Der Wind war kalt und nass.\n\n"
    "Jonas wartete am Hafen. **Niemand** kam."
)


def make_book(client, slug, texts, approve=True):
    for i, (title, text) in enumerate(texts, start=1):
        chapters.create_chapter(slug, ChapterCreate(title=title))
        chapters.add_version(slug, i, text, "generated")
        if approve:
            chapters.mark_approved(slug, i, f"Zusammenfassung {i}")
