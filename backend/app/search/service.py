"""Book-wide search and replace in the chapter texts, and renaming a Story Bible entry.

Everything runs locally, without Claude. The search text is always escaped, never used as
a regular expression. A changed chapter gets a version of kind "replace"; an approved
chapter loses its approval (like an auto-fix) and has to be checked and approved again.
"""

import json
import re
from collections.abc import Callable
from contextlib import ExitStack

from app.bible import store as bible
from app.bible.models import EntityUpdate
from app.chapters import store as chapters
from app.errors import bad_request
from app.generation.pipeline import chapter_guard
from app.projects.db import connect
from app.search import own_texts
from app.search.models import (
    RenameRequest,
    RenameResult,
    ReplaceRequest,
    ReplaceResult,
    SearchHit,
    SearchQuery,
    SearchResult,
)
from app.variants import guards as variants

MAX_HITS = 500
CONTEXT = 60

Replacement = str | Callable[[re.Match[str]], str]

# Book data outside the chapter texts that a rename updates: table -> (key, text columns,
# JSON columns). JSON columns are walked, so only string values change.
BOOK_FIELDS: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {
    "chapters": ("number", ("title", "brief", "beats", "summary"), ()),
    "outline_entries": ("number", ("title", "goal", "events", "pov", "notes"), ()),
    "plot_threads": ("id", ("title", "description"), ("events",)),
    "setups": ("id", ("description", "payoff"), ()),
    "chapter_timeline": ("chapter", ("time_anchor", "duration"), ("events",)),
    "entity_states": (
        "id",
        ("location", "condition", "knowledge", "possessions", "relationships", "special"),
        (),
    ),
    "relations": ("id", ("label",), ()),
    "entities": ("id", ("description",), ("attributes", "voice")),
}


def pattern(query: str, case_sensitive: bool, whole_word: bool) -> re.Pattern[str]:
    body = re.escape(query)
    if whole_word:
        body = rf"(?<!\w){body}(?!\w)"
    return re.compile(body, 0 if case_sensitive else re.IGNORECASE)


def name_pattern(name: str) -> re.Pattern[str]:
    """A name as a whole word, with a German genitive ending (Maras, Mara's, Hans')."""
    return re.compile(rf"(?<!\w){re.escape(name)}(?P<suffix>s|['’]s?)?(?!\w)")


# The column with a row's chapter: a variant does not change rows before its branch
CHAPTER_COLUMN = {
    "chapters": "number",
    "outline_entries": "number",
    "chapter_timeline": "chapter",
    "entity_states": "chapter",
    "relations": "chapter",
}

# German names ending in a sibilant form the genitive with an apostrophe only (Hans', Max')
SIBILANT_ENDINGS = ("s", "ß", "x", "z", "ce")


def genitive_suffix(suffix: str, new_name: str) -> str:
    """The ending of a renamed name: a German genitive ("s" or a lone apostrophe) follows
    the new name (Hans' -> Peters, Peters -> Klaus'); "'s" (English possessive) and no
    ending stay as they are."""
    if suffix not in ("s", "'", "’"):
        return suffix
    if new_name.casefold().endswith(SIBILANT_ENDINGS):
        return suffix if suffix != "s" else "'"
    return "s"


def _excerpt(text: str, start: int, end: int) -> tuple[str, str]:
    """Up to about CONTEXT characters around a hit, on one line."""
    before = text[max(0, start - CONTEXT) : start].rsplit("\n", 1)[-1]
    after = text[end : end + CONTEXT].split("\n", 1)[0]
    # A cut line ends at a whole word, marked with an ellipsis
    cut = start - len(before)
    if cut > 0 and text[cut - 1] != "\n" and " " in before:
        before = "… " + before.split(" ", 1)[1]
    cut = end + len(after)
    if cut < len(text) and text[cut] != "\n" and " " in after:
        after = after.rsplit(" ", 1)[0] + " …"
    return before, after


def search(slug: str, data: SearchQuery) -> SearchResult:
    regex = pattern(data.query, data.case_sensitive, data.whole_word)
    hits: list[SearchHit] = []
    total = 0
    found_in = 0
    for chapter in chapters.list_chapters(slug):
        text = chapters.current_content(slug, chapter.number)
        matches = list(regex.finditer(text))
        if not matches:
            continue
        found_in += 1
        total += len(matches)
        for match in matches[: max(0, MAX_HITS - len(hits))]:
            before, after = _excerpt(text, match.start(), match.end())
            hits.append(
                SearchHit(
                    chapter=chapter.number,
                    title=chapter.title,
                    chapter_status=chapter.status,
                    start=match.start(),
                    before=before,
                    match=match.group(0),
                    after=after,
                )
            )
    return SearchResult(hits=hits, total=total, chapters=found_in, truncated=total > len(hits))


def _replace_in_chapters(
    slug: str,
    regex: re.Pattern[str],
    replacement: Replacement,
    feedback: str,
    only: set[int] | None = None,
) -> ReplaceResult:
    start = variants.first_open(slug)
    numbers = [
        c.number
        for c in chapters.list_chapters(slug)
        if c.version_count > 0 and c.number >= start and (only is None or c.number in only)
    ]
    replaced = 0
    changed: list[int] = []
    unlocked: list[int] = []
    with ExitStack() as locks:
        for number in numbers:
            locks.enter_context(chapter_guard(slug, number))
        new_texts: dict[int, str] = {}
        for number in numbers:
            text = chapters.current_content(slug, number)
            new, count = regex.subn(replacement, text)
            if count and new != text:
                new_texts[number] = new
                replaced += count
        for number, text in new_texts.items():
            if chapters.get_chapter(slug, number).status == "approved":
                unlocked.append(number)
            chapters.unlock_for_fix(slug, number)
            chapters.add_version(slug, number, text, "replace", feedback)
            changed.append(number)
    return ReplaceResult(replaced=replaced, chapters=changed, unlocked=unlocked)


def replace(slug: str, data: ReplaceRequest) -> ReplaceResult:
    regex = pattern(data.query, data.case_sensitive, data.whole_word)
    only = set(data.chapters) if data.chapters is not None else None
    # The replacement is inserted literally, backslashes included
    text = data.replacement
    return _replace_in_chapters(
        slug, regex, lambda _m: text, f"{data.query} → {data.replacement}", only
    )


def _replace_json(value, regex: re.Pattern[str], replacement: Replacement):
    """Replaces in every string of a JSON value; returns (new value, count)."""
    if isinstance(value, str):
        return regex.subn(replacement, value)
    if isinstance(value, list):
        items = [_replace_json(v, regex, replacement) for v in value]
        return [v for v, _ in items], sum(n for _, n in items)
    if isinstance(value, dict):
        pairs = {k: _replace_json(v, regex, replacement) for k, v in value.items()}
        return {k: v for k, (v, _) in pairs.items()}, sum(n for _, n in pairs.values())
    return value, 0


def _replace_book_fields(slug: str, regex: re.Pattern[str], replacement: Replacement) -> int:
    total = 0
    start = variants.first_open(slug)
    with connect(slug) as conn:
        for table, (key, texts, jsons) in BOOK_FIELDS.items():
            columns = ", ".join((key, *texts, *jsons))
            own = f"{CHAPTER_COLUMN[table]} >= {start}" if table in CHAPTER_COLUMN else "1"
            rows = conn.execute(f"SELECT {columns} FROM {table} WHERE {own}").fetchall()
            for row in rows:
                changes: dict[str, str] = {}
                for column in texts:
                    new, count = regex.subn(replacement, row[column] or "")
                    if count:
                        changes[column] = new
                        total += count
                for column in jsons:
                    if not row[column]:
                        continue
                    new, count = _replace_json(json.loads(row[column]), regex, replacement)
                    if count:
                        changes[column] = json.dumps(new, ensure_ascii=False)
                        total += count
                if changes:
                    sets = ", ".join(f"{c} = ?" for c in changes)
                    conn.execute(
                        f"UPDATE {table} SET {sets} WHERE {key} = ?",
                        (*changes.values(), row[key]),
                    )
    return total


def rename_entity(slug: str, entity_id: int, data: RenameRequest) -> RenameResult:
    entity = bible.get_entity(slug, entity_id)
    new_name = " ".join(data.new_name.split())
    if not new_name or new_name == entity.name:
        raise bad_request("search.same_name", name=entity.name)
    aliases = [a for a in entity.aliases if a.casefold() != new_name.casefold()]
    if data.keep_alias:
        aliases.append(entity.name)
    # Checks name conflicts before any text changes
    updated = bible.update_entity(slug, entity_id, EntityUpdate(name=new_name, aliases=aliases))
    regex = name_pattern(entity.name)

    def rename(match: re.Match[str]) -> str:
        return new_name + genitive_suffix(match.group("suffix") or "", new_name)

    result = _replace_in_chapters(slug, regex, rename, f"{entity.name} → {new_name}")
    fields = _replace_book_fields(slug, regex, rename)
    fields += own_texts.replace(slug, lambda value: _replace_json(value, regex, rename))
    return RenameResult(
        **result.model_dump(), entity=bible.get_entity(slug, updated.id), book_fields=fields
    )
