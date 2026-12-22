"""Editor round trip (feature 2): import the Word file an editor returned with tracked changes
and comments, place the changes on the chapters, let the author accept them per change.

Runs locally, only when the author uploads a file; nothing calls Claude. The file must come
from BookForge's own Word export: its paragraphs line up 1:1 with the chapter's paragraphs,
so a changed paragraph replaces exactly that paragraph and every untouched paragraph keeps its
original form (including Markdown emphasis). A chapter changed after the export is marked
stale instead of guessing. Comments become open issues of their chapter (source "editor").
"""

import re
import threading
from datetime import UTC, datetime
from difflib import SequenceMatcher

from app.chapters import issues
from app.chapters import store as chapters
from app.checks.runner import content_hash
from app.editor_import import docx_changes
from app.editor_import.docx_changes import EditedDocument, Para, Run, plain
from app.editor_import.models import (
    ApplyRequest,
    ChapterImport,
    EditorChange,
    EditorImport,
)
from app.errors import conflict, not_found
from app.export.book import LABELS, SCENE_BREAK, inline_runs, paragraphs
from app.export.typography import normalize
from app.jsonfile import JsonDoc
from app.projects import store as projects

HEADING_STYLES = {"Heading1", "berschrift1"}  # Word renames the style id in German Word
SOURCE = "editor"
CATEGORY = "editor_comment"

_lock = threading.Lock()
store = JsonDoc(lambda slug: projects.project_dir(slug) / "editor_import.json", EditorImport)


def _chapter_re(lang: str) -> re.Pattern[str]:
    label = re.escape(LABELS[lang]["chapter"]).replace(r"\{number\}", r"(\d+)")
    return re.compile(rf"^\s*{label}\s*$")


def _split(paras: list[Para], lang: str) -> dict[int, list[Para]]:
    """Paragraphs per chapter number; front and back matter are left out."""
    pattern = _chapter_re(lang)
    result: dict[int, list[Para]] = {}
    current: int | None = None
    for para in paras:
        if para.style in HEADING_STYLES or para.style.endswith("berschrift1"):
            match = pattern.match(para.text.split("\n", 1)[0])
            current = int(match.group(1)) if match else None
            if current is not None:
                result[current] = []
        elif current is not None:
            result[current].append(para)
    return result


def _stored_plain(paragraph: str, lang: str) -> str:
    if paragraph == SCENE_BREAK:
        return SCENE_BREAK
    return plain(normalize("".join(part for part, _b, _i in inline_runs(paragraph)), lang))


def _markdown(runs: list[Run]) -> str:
    """A paragraph from Word runs, with ** and * for bold and italic."""
    merged: list[Run] = []
    for run in runs:
        if merged and (merged[-1].bold, merged[-1].italic) == (run.bold, run.italic):
            merged[-1] = Run(merged[-1].text + run.text, run.bold, run.italic)
        else:
            merged.append(run)
    parts = []
    for run in merged:
        mark = ("**" if run.bold else "") + ("*" if run.italic else "")
        core = run.text.strip()
        if not mark or not core:
            parts.append(run.text)
            continue
        lead = run.text[: len(run.text) - len(run.text.lstrip())]
        tail = run.text[len(run.text.rstrip()) :]
        parts.append(f"{lead}{mark}{core}{mark[::-1]}{tail}")
    text = plain("".join(parts).replace("\n", " "))
    return SCENE_BREAK if text == SCENE_BREAK else text


def _changes(stored: list[str], before: list[Para], after: list[Para]) -> list[EditorChange]:
    matcher = SequenceMatcher(
        None, [plain(p.text) for p in before], [plain(p.text) for p in after], autojunk=False
    )
    result = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        new = [_markdown(p.runs) for p in after[j1:j2]]
        result.append(
            EditorChange(id=len(result) + 1, start=i1, end=i2, old=stored[i1:i2], new=new)
        )
    return result


def _comment_issues(slug: str, number: int, doc: EditedDocument, paras: list[Para]) -> int:
    count = 0
    for cid in dict.fromkeys(c for p in paras for c in p.comments):
        comment = doc.comments.get(cid)
        if comment is None:
            continue
        quote = doc.quotes.get(cid, "")[:300]
        explanation = f"{comment.author}: {comment.text}" if comment.author else comment.text
        fp = issues.fingerprint(CATEGORY, [number], quote + comment.text)
        issues.add_issue(slug, SOURCE, [number], CATEGORY, "medium", quote, explanation, "", fp)
        count += 1
    return count


def import_file(slug: str, filename: str, data: bytes) -> EditorImport:
    project = projects.get_project(slug)
    doc = docx_changes.read(data)
    lang = project.language
    before = _split(doc.before, lang)
    after = _split(doc.after, lang)
    result = []
    for chapter in chapters.list_chapters(slug):
        number = chapter.number
        if number not in before or number not in after:
            continue
        content = chapters.current_content(slug, number)
        stored = paragraphs(content)
        item = ChapterImport(chapter=number, title=chapter.title, status="pending")
        item.comments = _comment_issues(slug, number, doc, after[number])
        if [_stored_plain(p, lang) for p in stored] != [plain(p.text) for p in before[number]]:
            item.status = "stale"
        else:
            item.base_hash = content_hash(content)
            item.changes = _changes(stored, before[number], after[number])
        if item.changes or item.comments or item.status == "stale":
            result.append(item)
    imported = EditorImport(
        filename=filename[:200],
        imported_at=datetime.now(UTC),
        chapters=result,
        tracked=doc.changed,
        comments=sum(c.comments for c in result),
    )
    with _lock:
        store.save(slug, imported)
    return imported


def get_import(slug: str) -> EditorImport | None:
    projects.get_project(slug)
    return store.load(slug)


def apply(slug: str, number: int, data: ApplyRequest) -> EditorImport:
    """Accepts the chosen changes of one chapter as a new version of kind "editor"; an
    approved chapter loses its approval (like an auto-fix). Rejecting all just closes it."""
    from app.generation.pipeline import chapter_guard

    with _lock:
        imported = store.load(slug)
        item = (
            next((c for c in imported.chapters if c.chapter == number), None) if imported else None
        )
        if imported is None or item is None or item.status != "pending":
            raise not_found("editor.no_changes", number=number)
        with chapter_guard(slug, number):
            content = chapters.current_content(slug, number)
            if content_hash(content) != item.base_hash:
                item.status = "stale"
                store.save(slug, imported)
                raise conflict("editor.chapter_changed", number=number)
            chosen = [c for c in item.changes if c.id in set(data.accept)]
            if chosen:
                stored = paragraphs(content)
                result: list[str] = []
                position = 0
                for change in sorted(chosen, key=lambda c: c.start):
                    result += stored[position : change.start] + change.new
                    position = change.end
                result += stored[position:]
                feedback = f"Lektorat: {imported.filename} ({len(chosen)}/{len(item.changes)})"
                chapters.unlock_for_fix(slug, number)
                chapters.add_version(slug, number, "\n\n".join(result), "editor", feedback)
            item.status = "applied" if chosen else "discarded"
        store.save(slug, imported)
    return imported
