"""Führt alle Prüfungen für ein Kapitel aus und filtert bekannte Namen und Ignoriertes."""

import hashlib
import logging
from collections import Counter
from datetime import UTC, datetime

from app.bible import store as bible
from app.chapters import store as chapters
from app.checks import languagetool, rules
from app.checks.models import CheckReport, Issue, issue_key
from app.errors import bad_request
from app.projects import store as projects
from app.projects.db import connect
from app.projects.models import ProjectUpdate

log = logging.getLogger(__name__)


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def ignored_keys(slug: str) -> set[str]:
    with connect(slug) as conn:
        return {r["issue_key"] for r in conn.execute("SELECT issue_key FROM ignored_issues")}


def ignore(slug: str, rule_id: str, text: str) -> None:
    with connect(slug) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO ignored_issues (issue_key, created_at) VALUES (?, ?)",
            (issue_key(rule_id, text), datetime.now(UTC).isoformat()),
        )


def add_to_dictionary(slug: str, word: str) -> list[str]:
    project = projects.get_project(slug)
    word = " ".join(word.split())
    if word.casefold() not in {w.casefold() for w in project.dictionary}:
        updated = sorted([*project.dictionary, word], key=str.casefold)
        projects.update_project(slug, ProjectUpdate(dictionary=updated))
    return projects.get_project(slug).dictionary


def _spelling_against_names(
    issue: Issue, known: set[str], parts: set[str]
) -> tuple[bool, list[Issue]]:
    """Rechtschreibtreffer mit der Story Bible abgleichen. Zusammensetzungen mit
    Bindestrich (Lindqvist-Familie) werden Teil für Teil geprüft.
    Rückgabe: (Treffer erledigt, stattdessen gemeldete Namenshinweise)."""
    if rules.is_known(issue.text, known):
        return True, []
    pieces = []
    cursor = 0
    for piece in issue.text.split("-"):
        pieces.append((issue.offset + cursor, piece))
        cursor += len(piece) + 1
    name_issues = []
    unexplained = False
    for offset, piece in pieces:
        if not piece or rules.is_known(piece, known):
            continue
        name = rules.closest_name(piece, parts)
        if name:
            name_issues.append(rules.name_issue(offset, piece, name))
        elif len(pieces) == 1 or piece[:1].isupper():
            unexplained = True
    if name_issues or not unexplained:
        return True, name_issues
    return False, []


def _glossary_issues(slug: str, text: str) -> list[Issue]:
    """In Übersetzungen: deutsche Namen, die laut Glossar übersetzt werden, im Text finden."""
    import re

    from app.translation.service import list_glossary

    issues = []
    for entry in list_glossary(slug):
        if entry.status != "confirmed" or entry.keep:
            continue
        for source_name in [entry.source_name, *entry.source_aliases]:
            if source_name.casefold() == entry.name.casefold():
                continue
            for m in re.finditer(rf"(?<!\w){re.escape(source_name)}(?!\w)", text):
                issues.append(
                    Issue(
                        kind="name",
                        offset=m.start(),
                        length=m.end() - m.start(),
                        text=m.group(0),
                        rule_id="BF:GLOSSARY",
                        message_key="check.glossary",
                        message_params={"source": source_name, "target": entry.name},
                        replacements=[entry.name],
                    )
                )
    return issues


def check_text(slug: str, text: str) -> tuple[list[Issue], str]:
    project = projects.get_project(slug)
    language = project.language
    names = bible.known_names(slug)
    parts = rules.name_parts(names)
    known = set(names) | parts | set(project.dictionary)

    issues: list[Issue] = []
    lt_status = "ok"
    try:
        lt_issues = languagetool.check(text, language)
    except languagetool.LanguageToolUnavailable:
        log.info("LanguageTool nicht erreichbar, Prüfung ohne Rechtschreibung")
        lt_status = "unavailable"
        lt_issues = []

    for issue in lt_issues:
        if issue.kind == "spelling":
            handled, name_issues = _spelling_against_names(issue, known, parts)
            issues += name_issues
            if handled:
                continue
        issues.append(issue)

    if lt_status == "unavailable":
        issues += rules.name_typos_heuristic(text, parts, known)
    if project.translation_of:
        glossary_issues = _glossary_issues(slug, text)
        spans = {(i.offset, i.length) for i in glossary_issues}
        # Glossarhinweis ersetzt den Rechtschreibtreffer an derselben Stelle
        issues = [i for i in issues if (i.offset, i.length) not in spans]
        issues += glossary_issues
    issues += rules.sentence_length(text, project.style.sentence_length_max)
    issues += rules.forbidden_words(text, project.style_profile.forbidden_words, language)
    issues += rules.typography(text, language)

    ignored = ignored_keys(slug)
    issues = [i for i in issues if i.key not in ignored]
    # Überlappende Treffer derselben Stelle nur einmal zeigen
    seen: set[tuple[int, int, str]] = set()
    unique = []
    for issue in sorted(issues, key=lambda i: (i.offset, i.length)):
        marker = (issue.offset, issue.length, issue.kind)
        if marker not in seen:
            seen.add(marker)
            unique.append(issue)
    return unique, lt_status


def check_chapter(slug: str, number: int) -> CheckReport:
    chapters.get_chapter(slug, number)
    text = chapters.current_content(slug, number)
    if not text.strip():
        raise bad_request("chapter.no_draft", number=number)
    issues, lt_status = check_text(slug, text)
    return CheckReport(
        chapter=number,
        content_hash=content_hash(text),
        languagetool=lt_status,
        issues=issues,
        counts=dict(Counter(i.kind for i in issues)),
        checked_at=datetime.now(UTC),
    )
