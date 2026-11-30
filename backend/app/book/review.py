"""Gesamtprüfung des Buchs: Kontinuität (Claude), Kapitelprüfungen, Stil-Drift,
Wiederholungen. Das Ergebnis wird in project.db gespeichert."""

import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.chapters import store as chapters
from app.checks import runner
from app.errors import bad_request
from app.generation import context
from app.generation.prompts import T
from app.genres import service as genres
from app.llm import client as llm
from app.projects import store as projects
from app.projects.db import connect
from app.style.metrics import compute_metrics
from app.text.analysis import words
from app.text.stopwords import BY_LANGUAGE

DRIFT_THRESHOLD = 0.25
LENGTH_THRESHOLD = 0.4

Category = Literal["contradiction", "timeline", "knowledge", "open_thread", "name"]


class Finding(BaseModel):
    category: Category
    severity: Literal["high", "medium", "low"]
    chapters: list[int]
    quote: str
    explanation: str
    suggestion: str


class ChapterCheck(BaseModel):
    number: int
    title: str
    counts: dict[str, int]
    total: int


class DriftRow(BaseModel):
    number: int
    title: str
    words: int
    sentence_length_mean: float
    dialogue_ratio: float
    flags: list[str] = Field(default_factory=list)


class Repetition(BaseModel):
    phrase: str
    total: int
    chapters: list[int]
    continues: bool = False  # Teil einer längeren wiederholten Passage


class BookReport(BaseModel):
    created_at: datetime
    chapters: list[int]
    continuity: list[Finding] | None
    continuity_error: dict | None = None
    languagetool: str
    checks: list[ChapterCheck]
    drift: list[DriftRow]
    book_means: dict[str, float]
    repetitions: list[Repetition]

    @property
    def issue_count(self) -> int:
        return len(self.continuity or []) + sum(c.total for c in self.checks)


REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": ["contradiction", "timeline", "knowledge", "open_thread", "name"],
                    },
                    "severity": {"type": "string", "enum": ["high", "medium", "low"]},
                    "chapters": {"type": "array", "items": {"type": "integer"}},
                    "quote": {"type": "string"},
                    "explanation": {"type": "string"},
                    "suggestion": {"type": "string"},
                },
                "required": [
                    "category",
                    "severity",
                    "chapters",
                    "quote",
                    "explanation",
                    "suggestion",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["findings"],
    "additionalProperties": False,
}


def _book_chapters(slug: str) -> list[tuple[int, str, str]]:
    result = []
    for chapter in chapters.list_chapters(slug):
        content = chapters.current_content(slug, chapter.number)
        if content.strip():
            result.append((chapter.number, chapter.title, content))
    return result


def continuity(slug: str, book: list[tuple[int, str, str]]) -> list[Finding]:
    project = projects.get_project(slug)
    lang = project.language
    t = T[lang]
    manuscript = "\n\n".join(
        f"# {t['chapter'].format(number=n)}" + (f": {title}" if title else "") + f"\n\n{text}"
        for n, title, text in book
    )
    prompt = "\n\n".join(
        [
            f"## {t['bible']}\n\n{context.bible_text(slug, lang)}",
            f"## {'Manuskript' if lang == 'de' else 'Manuscript'}\n\n{manuscript}",
            genres.review_section(project),
            t["review_task"],
        ]
    )
    result = llm.complete_json(
        system=t["review_system"], prompt=prompt, schema=REVIEW_SCHEMA, effort="high"
    )
    return [Finding.model_validate(f) for f in result.get("findings", [])]


def drift(slug: str, book: list[tuple[int, str, str]]) -> tuple[list[DriftRow], dict[str, float]]:
    project = projects.get_project(slug)
    rows = []
    for n, title, text in book:
        m = compute_metrics(text, project.language)
        rows.append(
            DriftRow(
                number=n,
                title=title,
                words=m.word_count,
                sentence_length_mean=m.sentence_length_mean,
                dialogue_ratio=m.dialogue_ratio,
            )
        )
    if not rows:
        return rows, {}
    means = {
        "sentence_length_mean": round(sum(r.sentence_length_mean for r in rows) / len(rows), 2),
        "dialogue_ratio": round(sum(r.dialogue_ratio for r in rows) / len(rows), 3),
        "words": round(sum(r.words for r in rows) / len(rows)),
    }
    target_len = project.style.sentence_length_target
    target_words = project.style.chapter_words
    for r in rows:
        if abs(r.sentence_length_mean - target_len) > DRIFT_THRESHOLD * target_len:
            r.flags.append(
                "sentence_long" if r.sentence_length_mean > target_len else "sentence_short"
            )
        if len(rows) > 1 and means["dialogue_ratio"] > 0.05:
            ratio = r.dialogue_ratio / means["dialogue_ratio"]
            if ratio > 1 + DRIFT_THRESHOLD * 2:
                r.flags.append("dialogue_high")
            elif ratio < 1 - DRIFT_THRESHOLD * 2:
                r.flags.append("dialogue_low")
        if abs(r.words - target_words) > LENGTH_THRESHOLD * target_words:
            r.flags.append("too_long" if r.words > target_words else "too_short")
    return rows, means


def repetitions(slug: str, book: list[tuple[int, str, str]], limit: int = 20) -> list[Repetition]:
    """Wendungen, die in mehreren Kapiteln wiederkehren. Kurze (3 bis 4 Wörter) ab drei
    Vorkommen, lange (ab 5 Wörtern) schon ab zwei, weil sie deutlich auffallen."""
    project = projects.get_project(slug)
    stop = BY_LANGUAGE[project.language]
    totals: Counter[str] = Counter()
    where: dict[str, set[int]] = defaultdict(set)
    first_seen: dict[str, tuple[int, int]] = {}
    for n, _title, text in book:
        tokens = [w.lower() for w in words(text)]
        for size in range(3, 9):
            for i in range(len(tokens) - size + 1):
                gram = tokens[i : i + size]
                content = [w for w in gram if w not in stop and len(w) > 2]
                if len(content) < 2:
                    continue
                phrase = " ".join(gram)
                first_seen.setdefault(phrase, (n, i))
                totals[phrase] += 1
                where[phrase].add(n)
    candidates = [
        p
        for p, c in totals.items()
        if len(where[p]) >= 2 and c >= (2 if len(p.split()) >= 5 else 3)
    ]

    # Längere Wendungen bevorzugen, enthaltene kürzere mit gleicher Häufigkeit weglassen
    # Überlappende Ausschnitte derselben wiederholten Passage zu Gruppen zusammenfassen
    # (gemeinsame Dreiwortfolge, gleiche Kapitel, auch über Zwischenstücke hinweg) und je
    # Gruppe nur die längste, häufigste Wendung melden.
    parent = {p: p for p in candidates}

    def find(p: str) -> str:
        while parent[p] != p:
            parent[p] = parent[parent[p]]
            p = parent[p]
        return p

    by_gram: dict[tuple[str, frozenset[int]], str] = {}
    for phrase in candidates:
        t = phrase.split()
        places = frozenset(where[phrase])
        for i in range(len(t) - 2):
            key = (" ".join(t[i : i + 3]), places)
            if key in by_gram:
                parent[find(phrase)] = find(by_gram[key])
            else:
                by_gram[key] = phrase

    groups: dict[str, list[str]] = defaultdict(list)
    for phrase in candidates:
        groups[find(phrase)].append(phrase)
    # Vertreter: der Anfang der Passage (früheste Fundstelle), bei Gleichstand der längste
    representative: dict[str, bool] = {}
    for members in groups.values():
        rep = min(members, key=lambda p: (first_seen[p], -len(p.split())))
        # Fortsetzung nur, wenn die Gruppe Text enthält, der über den Vertreter hinausgeht
        representative[rep] = any(m not in rep for m in members)
    chosen = list(representative)
    chosen.sort(key=lambda p: (-totals[p], p))
    return [
        Repetition(
            phrase=p, total=totals[p], chapters=sorted(where[p]), continues=representative[p]
        )
        for p in chosen[:limit]
    ]


def run_review(slug: str, with_continuity: bool = True) -> BookReport:
    book = _book_chapters(slug)
    if not book:
        raise bad_request("book.no_text")

    findings = None
    continuity_error = None
    if with_continuity:
        try:
            findings = continuity(slug, book)
        except Exception as exc:  # Claude-Fehler sollen die übrige Prüfung nicht verhindern
            detail = getattr(exc, "detail", None)
            continuity_error = detail if isinstance(detail, dict) else {"code": "unknown"}

    checks = []
    lt_status = "ok"
    for n, title, text in book:
        issues, status = runner.check_text(slug, text)
        if status != "ok":
            lt_status = status
        counts = dict(Counter(i.kind for i in issues))
        checks.append(ChapterCheck(number=n, title=title, counts=counts, total=len(issues)))

    rows, means = drift(slug, book)
    report = BookReport(
        created_at=datetime.now(UTC),
        chapters=[n for n, _, _ in book],
        continuity=findings,
        continuity_error=continuity_error,
        languagetool=lt_status,
        checks=checks,
        drift=rows,
        book_means=means,
        repetitions=repetitions(slug, book),
    )
    with connect(slug) as conn:
        conn.execute(
            "INSERT INTO book_reports (data, created_at) VALUES (?, ?)",
            (report.model_dump_json(), report.created_at.isoformat()),
        )
    return report


def latest(slug: str) -> BookReport | None:
    projects.get_project(slug)
    with connect(slug) as conn:
        row = conn.execute("SELECT data FROM book_reports ORDER BY id DESC LIMIT 1").fetchone()
    return BookReport.model_validate(json.loads(row["data"])) if row else None
