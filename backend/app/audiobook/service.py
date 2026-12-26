"""Audiobook preparation (feature 9): a pronunciation lexicon and the recording script.

Nothing runs by itself. Claude is asked only when the author wants suggestions for the
lexicon; the export (`script.py`) is local.
"""

import re
from pathlib import Path

from app.audiobook import script
from app.audiobook.models import (
    Audiobook,
    LexiconAnswer,
    Pronunciation,
    ScriptFormat,
    StoredAudiobook,
)
from app.bible import store as bible
from app.errors import bad_request
from app.export import book as export
from app.jsonfile import JsonDoc
from app.llm.typed import complete_model
from app.projects import store as projects
from app.prompts import load_prompts
from app.text.analysis import WORD_RE, words

T = load_prompts("audiobook")
# About 9,300 words an hour, the usual estimate for narrated fiction
WORDS_PER_MINUTE = 155
MAX_NAMES = 200

store = JsonDoc(
    lambda slug: projects.project_dir(slug) / "audiobook.json", StoredAudiobook, StoredAudiobook
)


def overview(slug: str) -> Audiobook:
    book = export.collect(slug)
    count = sum(len(words(c.content)) for c in book.chapters)
    return Audiobook(
        **store.load(slug).model_dump(),
        chapters=len(book.chapters),
        words=count,
        minutes=round(count / WORDS_PER_MINUTE),
    )


def save(slug: str, data: StoredAudiobook) -> Audiobook:
    projects.get_project(slug)
    # One entry per word; the last one wins
    entries = {e.term: e for e in data.lexicon}
    store.save(slug, data.model_copy(update={"lexicon": list(entries.values())}))
    return overview(slug)


def export_script(slug: str, fmt: ScriptFormat) -> Path:
    book = export.collect(slug)
    if not book.chapters:
        raise bad_request("export.no_chapters")
    path = export.export_path(slug, f"{fmt}.zip")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(script.build(book, store.load(slug), fmt))
    return path


# --- Suggestions --------------------------------------------------------------------


def _other_volumes(slug: str) -> list[Pronunciation]:
    """Without the volumes that are not on this computer; one that cannot be read is an error."""
    from app.series import removal
    from app.series.store import find_series_of

    series = find_series_of(slug)
    # A plot variant (M31) leaves out its original, which is the same volume
    volumes = [v for v in series.volumes if v != projects.book_of(slug)] if series else []
    here = [volume for volume in volumes if removal.here(volume)]
    return [entry for volume in here for entry in store.load(volume).lexicon]


def suggest(slug: str) -> list[Pronunciation]:
    """New lexicon entries for the names of the Story Bible that the approved chapters use.
    They are returned, not saved. Words another volume of the series already has are taken
    from there; Claude is asked only for names with words that are still missing."""
    project = projects.get_project(slug)
    book = export.collect(slug)
    used = set(WORD_RE.findall("\n".join(c.content for c in book.chapters)))
    # The genitive counts as a use of the name
    used |= {w[:-1] for w in used if w.endswith("s")}
    known = {e.term for e in store.load(slug).lexicon}
    found: dict[str, Pronunciation] = {}
    for entry in _other_volumes(slug):
        if entry.term in used and entry.term not in known:
            found.setdefault(entry.term, entry)
    missing: dict[str, set[str]] = {}
    for entity in bible.visible_entities(slug):
        if entity.status != "confirmed":
            continue
        for name in [entity.name, *entity.aliases]:
            new = {w for w in WORD_RE.findall(name) if w in used} - known - found.keys()
            if new:
                missing[name] = new
    if not missing and not found:
        raise bad_request("audiobook.nothing_new")
    if missing:
        t = T[project.language]
        names = list(missing)[:MAX_NAMES]
        answer = complete_model(
            LexiconAnswer,
            profile="audiobook_lexicon",
            action="audiobook_lexicon",
            system=t["system"],
            prompt=t["task"].format(names="\n".join(f"- {n}" for n in names)),
        )
        wanted = set().union(*(missing[n] for n in names))
        for raw in answer.entries:
            term = raw.term.strip()
            if term in wanted and (raw.spoken.strip() or raw.ipa.strip()):
                spoken, ipa = raw.spoken.strip()[:120], raw.ipa.strip()[:120]
                found.setdefault(term, Pronunciation(term=term, spoken=spoken, ipa=ipa))
    return sorted(found.values(), key=lambda e: re.sub(r"\W", "", e.term.casefold()))
