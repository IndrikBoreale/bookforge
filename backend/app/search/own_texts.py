"""Texts the author reads or publishes that are stored outside the book tables: appendix lines,
the content notes page, KDP texts, the project description and the script timeline. A rename
changes them too. The author's thanks and biography name real people and are never changed."""

from collections.abc import Callable

from app.appendix import service as appendix
from app.content_notes import service as content_notes
from app.marketing import service as marketing
from app.marketing.models import MarketingTexts
from app.projects import store as projects
from app.projects.models import ProjectUpdate
from app.timeline import script as script_timeline

# Replaces the name in every string of a JSON value; returns (new value, count)
Replace = Callable[[object], tuple[object, int]]


def replace(slug: str, change: Replace) -> int:
    return (
        _appendix(slug, change)
        + _content_notes(slug, change)
        + _marketing(slug, change)
        + _script_timeline(slug, change)
        + _description(slug, change)
    )


def _appendix(slug: str, change: Replace) -> int:
    with appendix._save_lock:
        stored = appendix.store.load(slug)
        data, count = change({"texts": stored.texts, "previously": stored.previously})
        if count:
            appendix.store.save(slug, stored.model_copy(update=data))
    return count


def _content_notes(slug: str, change: Replace) -> int:
    with content_notes._save_lock:
        stored = content_notes.store.load(slug)
        text, count = change(stored.text)
        if count:
            content_notes.store.save(slug, stored.model_copy(update={"text": text}))
    return count


def _marketing(slug: str, change: Replace) -> int:
    texts = marketing.get_texts(slug).model_dump(mode="json", exclude={"author_bio"})
    data, count = change(texts)
    if count:
        bio = marketing.get_texts(slug).author_bio
        marketing._save(slug, MarketingTexts.model_validate({**data, "author_bio": bio}))
    return count


def _script_timeline(slug: str, change: Replace) -> int:
    stored = script_timeline._load(slug)
    total = 0
    for event in stored.events:
        for field in ("time_anchor", "event"):
            text, count = change(getattr(event, field))
            if count:
                setattr(event, field, text)
                total += count
    if total:
        script_timeline._save(slug, stored)
    return total


def _description(slug: str, change: Replace) -> int:
    text, count = change(projects.get_project(slug).description)
    if count:
        projects.update_project(slug, ProjectUpdate(description=text))
    return count
