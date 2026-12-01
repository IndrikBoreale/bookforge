"""KDP listing texts (M15): generate with Claude, store per project, check against KDP rules."""

import re
from datetime import UTC, datetime

from app.chapters import store as chapters
from app.db import row_to_dict
from app.errors import bad_request
from app.export.book import SCENE_BREAK, paragraphs
from app.generation import context
from app.genres import service as genres
from app.llm import client as llm
from app.marketing import rules
from app.marketing.models import (
    FIELDS,
    CategorySuggestion,
    MarketingField,
    MarketingOverview,
    MarketingTexts,
    MarketingUpdate,
)
from app.projects import store as projects
from app.projects.db import connect
from app.projects.models import Project

# Own table, created on demand so the shared project schema stays untouched.
SCHEMA = """
CREATE TABLE IF NOT EXISTS marketing (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

EXCERPT_CHAPTERS = 2  # candidates for the reading excerpt come from the first chapters
EXCERPT_MAX_WORDS = 1200
CANDIDATE_MAX_WORDS = 6000
GUIDELINE_MAX_CHARS = 4000

P = {
    "de": {
        "system": (
            "Du bist Werbetexter für Romane im Amazon-KDP-Selfpublishing. Du schreibst "
            "Verkaufstexte auf Deutsch für Amazon.de, die zum Ton des Buches passen, Leser "
            "des Genres ansprechen und die KDP-Regeln einhalten. Du erfindest keine Fakten "
            "über Handlung oder Autor und verrätst kein Ende."
        ),
        "book": "Buch",
        "title": "Titel",
        "subtitle": "Untertitel",
        "author": "Autor",
        "genre": "Genre",
        "description": "Projektbeschreibung des Autors",
        "style": "Stilrichtlinie des Buches",
        "summaries": "Kapitelzusammenfassungen",
        "bible": "Story Bible",
        "about": "Bisheriger Text „Über den Autor“",
        "current": "Aktuelle Fassung",
        "feedback": "Rückmeldung des Autors (unbedingt umsetzen)",
        "candidates": (
            "Absätze aus den ersten Kapiteln für die Leseprobe (Nummer in eckigen Klammern)"
        ),
        "task": "Erstelle die folgenden Texte und gib sie im JSON-Format aus:",
        "fields": {
            "blurb": (
                "blurb: Klappentext/Buchbeschreibung für KDP als HTML. Nur diese Tags: "
                "<p>, <br>, <b>, <i>, <em>, <u>, <h4>, <h5>, <h6>, <ul>, <ol>, <li>. Höchstens "
                "{max} Zeichen inklusive Tags, ideal 150 bis 250 Wörter. Aufbau: fetter "
                "Aufhänger, Hauptfigur und Konflikt, Einsatz, offene Frage. Keine Rezensionen, "
                "Zitate, Preise, Links, Kontaktdaten, Emojis, zeitgebundenen Angaben oder "
                "Keyword-Listen."
            ),
            "tagline": (
                "tagline: ein prägnanter Einzeiler (Pitch) für Werbung, höchstens {tagline} "
                "Zeichen, ohne Anführungszeichen."
            ),
            "keywords": (
                "keywords: genau {count} verschiedene KDP-Suchbegriffe, je 2 bis 4 Wörter, "
                "höchstens {kw_max} Zeichen pro Eintrag, so wie Leser auf Amazon.de suchen "
                "(Subgenre, Motive, Figurentypen, Schauplatz, Stimmung). Nicht erlaubt: Wörter "
                "aus dem Titel, Autorennamen, „kostenlos“, „Bestseller“, „neu“, „Kindle "
                "Unlimited“, „Buch“, Anführungszeichen, Kategorienamen."
            ),
            "categories": (
                "categories: genau {categories} passende Kategorien aus dem Kindle-eBook-"
                "Kategoriebaum von Amazon.de als Pfad mit „ › “ getrennt (z.B. „Fantasy › "
                "Epische Fantasy“), jeweils mit kurzer Begründung (reason). Wähle spezifische "
                "Unterkategorien, in denen das Buch Chancen hat."
            ),
            "author_bio": (
                "author_bio: Entwurf einer Autorenbiografie für Amazon Author Central in der "
                "dritten Person, 80 bis 180 Wörter. Nutze nur Angaben aus dem bisherigen Text "
                "„Über den Autor“; fehlt er, schreibe einen neutralen Entwurf mit Platzhaltern "
                "in eckigen Klammern statt erfundener Fakten. Keine Links oder Kontaktdaten."
            ),
            "excerpt": (
                "excerpt: wähle für die Leseprobe eine zusammenhängende, starke Passage vom "
                "Anfang des Buches, die neugierig macht, ohne zu viel zu verraten: Nummer des "
                "ersten (start) und letzten Absatzes (end), etwa 300 bis 900 Wörter, alles "
                "aus demselben Kapitel."
            ),
        },
    },
    "en": {
        "system": (
            "You are a copywriter for novels self-published on Amazon KDP. You write sales "
            "copy in US English for Amazon.com that matches the book's tone, appeals to "
            "readers of the genre and follows KDP's rules. You never invent facts about the "
            "plot or the author and never spoil the ending."
        ),
        "book": "Book",
        "title": "Title",
        "subtitle": "Subtitle",
        "author": "Author",
        "genre": "Genre",
        "description": "Author's project description",
        "style": "Style guide of the book",
        "summaries": "Chapter summaries",
        "bible": "Story bible",
        "about": "Current “About the author” text",
        "current": "Current version",
        "feedback": "Author's feedback (must be applied)",
        "candidates": "Paragraphs from the first chapters for the excerpt (number in brackets)",
        "task": "Write the following texts and return them as JSON:",
        "fields": {
            "blurb": (
                "blurb: book description for KDP as HTML. Only these tags: <p>, <br>, <b>, "
                "<i>, <em>, <u>, <h4>, <h5>, <h6>, <ul>, <ol>, <li>. At most {max} characters "
                "including tags, ideally 150 to 250 words. Structure: bold hook, protagonist "
                "and conflict, stakes, open question. No reviews, quotes, prices, links, "
                "contact details, emojis, time-sensitive claims or keyword lists."
            ),
            "tagline": (
                "tagline: one punchy line (pitch) for ads, at most {tagline} characters, no "
                "quotation marks."
            ),
            "keywords": (
                "keywords: exactly {count} distinct KDP search phrases, 2 to 4 words each, at "
                "most {kw_max} characters each, the way readers search on Amazon.com "
                "(subgenre, tropes, character types, setting, mood). Not allowed: words from "
                "the title, author names, “free”, “bestseller”, “new release”, “Kindle "
                "Unlimited”, “book”, quotation marks, category names."
            ),
            "categories": (
                "categories: exactly {categories} fitting categories from the Amazon.com "
                "Kindle eBook category tree as a path separated by “ › ” (e.g. “Science "
                "Fiction › Space Opera”), each with a short reason. Prefer specific "
                "subcategories where the book can stand out."
            ),
            "author_bio": (
                "author_bio: draft author bio for Amazon Author Central in third person, 80 to "
                "180 words. Only use facts from the current “About the author” text; if it is "
                "missing, write a neutral draft with placeholders in square brackets instead "
                "of invented facts. No links or contact details."
            ),
            "excerpt": (
                "excerpt: pick a coherent, strong passage from the beginning of the book for "
                "the reading sample that hooks readers without giving too much away: number "
                "of the first (start) and last paragraph (end), about 300 to 900 words, all "
                "from the same chapter."
            ),
        },
    },
}

SCHEMAS: dict[str, dict] = {
    "blurb": {"type": "string"},
    "tagline": {"type": "string"},
    "keywords": {"type": "array", "items": {"type": "string"}},
    "categories": {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {"path": {"type": "string"}, "reason": {"type": "string"}},
            "required": ["path", "reason"],
            "additionalProperties": False,
        },
    },
    "author_bio": {"type": "string"},
    "excerpt": {
        "type": "object",
        "properties": {"start": {"type": "integer"}, "end": {"type": "integer"}},
        "required": ["start", "end"],
        "additionalProperties": False,
    },
}


# --- Storage ---------------------------------------------------------------


def get_texts(slug: str) -> MarketingTexts:
    projects.get_project(slug)
    with connect(slug) as conn:
        conn.executescript(SCHEMA)
        row = conn.execute("SELECT data FROM marketing WHERE id = 1").fetchone()
    if row is None:
        return MarketingTexts()
    return MarketingTexts.model_validate(row_to_dict(row, json_fields=("data",))["data"])


def _save(slug: str, texts: MarketingTexts) -> MarketingTexts:
    texts.updated_at = datetime.now(UTC)
    with connect(slug) as conn:
        conn.executescript(SCHEMA)
        conn.execute(
            "INSERT INTO marketing (id, data, updated_at) VALUES (1, ?, ?)"
            " ON CONFLICT(id) DO UPDATE SET data = excluded.data,"
            " updated_at = excluded.updated_at",
            (texts.model_dump_json(), texts.updated_at.isoformat()),
        )
    return texts


def update(slug: str, data: MarketingUpdate) -> MarketingOverview:
    texts = get_texts(slug)
    changes = data.model_dump(exclude_unset=True)
    if "keywords" in changes and changes["keywords"] is not None:
        changes["keywords"] = [k.strip() for k in changes["keywords"]]
    merged = MarketingTexts.model_validate(
        {**texts.model_dump(), **{k: v for k, v in changes.items() if v is not None}}
    )
    _save(slug, merged)
    return overview(slug)


# --- Overview and checks ------------------------------------------------


def _book_text(slug: str) -> list[tuple[int, str]]:
    result = []
    for chapter in chapters.list_chapters(slug):
        content = chapters.current_content(slug, chapter.number)
        if content.strip():
            result.append((chapter.number, content))
    return result


def overview(slug: str) -> MarketingOverview:
    project = projects.get_project(slug)
    texts = get_texts(slug)
    lang = project.language
    issues = {
        "blurb": rules.check_blurb(texts.blurb),
        "tagline": rules.check_tagline(texts.tagline),
        "keywords": rules.check_keywords(texts.keywords, lang, project.title),
        "author_bio": rules.check_bio(texts.author_bio),
    }
    return MarketingOverview(
        texts=texts,
        issues={k: v for k, v in issues.items() if v},
        language=lang,
        marketplace=rules.MARKETPLACE[lang],
        limits={
            "description": rules.DESCRIPTION_MAX,
            "keyword": rules.KEYWORD_MAX,
            "keywords": rules.KEYWORD_COUNT,
            "categories": rules.CATEGORY_COUNT,
            "tagline": rules.TAGLINE_MAX,
        },
        blurb_length=len(texts.blurb),
        has_summaries=any(c.summary.strip() for c in chapters.list_chapters(slug)),
        has_text=bool(_book_text(slug)),
    )


# --- Generation ----------------------------------------------------------


def _excerpt_candidates(slug: str) -> list[tuple[int, str]]:
    """(chapter, paragraph) from the first chapters, without scene breaks."""
    result: list[tuple[int, str]] = []
    total = 0
    for number, content in _book_text(slug)[:EXCERPT_CHAPTERS]:
        for paragraph in paragraphs(content):
            if total >= CANDIDATE_MAX_WORDS:
                return result
            result.append((number, paragraph))
            total += len(paragraph.split())
    return result


def _book_section(project: Project) -> str:
    p = P[project.language]
    info = project.book
    lines = [f"{p['title']}: {project.title}"]
    if info.subtitle:
        lines.append(f"{p['subtitle']}: {info.subtitle}")
    if info.author:
        lines.append(f"{p['author']}: {info.author}")
    settings = project.genre_settings
    labels = []
    # Main genre first, then mixed-in genres (e.g. LitRPG: fantasy + science fiction)
    for i, g in enumerate(project.genres):
        genre = genres.load(g, project.language)
        sub_id = settings.subgenre if i == 0 else settings.extra_subgenres.get(g)
        sub = next((s for s in genre.subgenres if s.id == sub_id), None)
        labels.append(genre.label + (f" / {sub.label}: {sub.tone}" if sub else ""))
    if labels:
        lines.append(f"{p['genre']}: {' + '.join(labels)}")
    return "\n".join(lines)


def _prompt(
    project: Project,
    fields: list[MarketingField],
    current: MarketingTexts,
    feedback: str,
    candidates: list[tuple[int, str]],
) -> str:
    slug = project.slug
    p = P[project.language]
    t_chapter = "Kapitel {number}" if project.language == "de" else "Chapter {number}"
    parts = [f"## {p['book']}\n\n{_book_section(project)}"]
    if project.description.strip():
        parts.append(f"## {p['description']}\n\n{project.description.strip()}")
    guideline = project.style_profile.guideline.strip()
    if guideline:
        parts.append(f"## {p['style']}\n\n{guideline[:GUIDELINE_MAX_CHARS]}")
    summaries = [
        f"### {t_chapter.format(number=c.number)}"
        + (f": {c.title}" if c.title else "")
        + f"\n\n{c.summary.strip()}"
        for c in chapters.list_chapters(slug)
        if c.summary.strip()
    ]
    if summaries:
        parts.append(f"## {p['summaries']}\n\n" + "\n\n".join(summaries))
    parts.append(f"## {p['bible']}\n\n{context.bible_text(slug, project.language)}")
    if "author_bio" in fields:
        parts.append(f"## {p['about']}\n\n{project.book.about_author.strip() or '-'}")
    if "excerpt" in fields:
        numbered = "\n\n".join(
            f"[{i}] ({t_chapter.format(number=n)}) {text}"
            for i, (n, text) in enumerate(candidates, start=1)
        )
        parts.append(f"## {p['candidates']}\n\n{numbered}")
    if feedback.strip():
        current_lines = []
        for f in fields:
            value = getattr(current, f)
            if f == "categories":
                value = "\n".join(f"- {c.path}: {c.reason}" for c in value)
            elif f == "keywords":
                value = "\n".join(f"- {k}" for k in value)
            if value:
                current_lines.append(f"### {f}\n\n{value}")
        if current_lines:
            parts.append(f"## {p['current']}\n\n" + "\n\n".join(current_lines))
        parts.append(f"## {p['feedback']}\n\n{feedback.strip()}")
    params = {
        "max": rules.DESCRIPTION_MAX,
        "tagline": rules.TAGLINE_MAX,
        "count": rules.KEYWORD_COUNT,
        "kw_max": rules.KEYWORD_MAX,
        "categories": rules.CATEGORY_COUNT,
    }
    task = "\n".join(f"- {p['fields'][f].format(**params)}" for f in fields)
    parts.append(f"{p['task']}\n\n{task}")
    return "\n\n".join(parts)


def _clean_keyword(keyword: str) -> str:
    keyword = rules.TAG_RE.sub("", keyword)
    keyword = re.sub('["„“”«»]', "", keyword)
    return re.sub(r"\s+", " ", keyword).strip(" ,;")


def _clean_keywords(keywords: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for keyword in keywords:
        clean = _clean_keyword(keyword)
        if clean and clean.lower() not in seen:
            seen.add(clean.lower())
            result.append(clean)
    return result[: rules.KEYWORD_COUNT]


def _excerpt(candidates: list[tuple[int, str]], start: int, end: int) -> tuple[str, int | None]:
    """Verbatim passage from the candidates; stays within one chapter and the word limit."""
    if not candidates:
        return "", None
    start = min(max(start, 1), len(candidates))
    end = min(max(end, start), len(candidates))
    chapter = candidates[start - 1][0]
    chosen: list[str] = []
    total = 0
    for number, text in candidates[start - 1 : end]:
        if number != chapter:
            break
        if chosen and total + len(text.split()) > EXCERPT_MAX_WORDS:
            break
        chosen.append(text)
        total += len(text.split())
    while chosen and chosen[-1] == SCENE_BREAK:
        chosen.pop()
    return "\n\n".join(chosen), chapter


def generate(slug: str, fields: list[MarketingField], feedback: str = "") -> MarketingOverview:
    project = projects.get_project(slug)
    fields = [f for f in FIELDS if f in set(fields)]
    candidates = _excerpt_candidates(slug)
    has_summaries = any(c.summary.strip() for c in chapters.list_chapters(slug))
    if not has_summaries and not candidates:
        raise bad_request("marketing.no_content")
    if "excerpt" in fields and not candidates:
        if fields == ["excerpt"]:
            raise bad_request("marketing.no_text")
        fields.remove("excerpt")

    current = get_texts(slug)
    schema = {
        "type": "object",
        "properties": {f: SCHEMAS[f] for f in fields},
        "required": list(fields),
        "additionalProperties": False,
    }
    result = llm.complete_json(
        system=P[project.language]["system"],
        prompt=_prompt(project, fields, current, feedback, candidates),
        schema=schema,
        model=None,
        effort="medium",
    )

    texts = current.model_copy(deep=True)
    now = datetime.now(UTC)
    for f in fields:
        value = result.get(f)
        if value is None:
            continue
        if f == "blurb":
            texts.blurb = rules.strip_unsupported_tags(str(value))
        elif f == "keywords":
            texts.keywords = _clean_keywords([str(k) for k in value])
        elif f == "categories":
            texts.categories = [
                CategorySuggestion(
                    path=str(c.get("path", ""))[:300], reason=str(c.get("reason", ""))
                )
                for c in value
                if str(c.get("path", "")).strip()
            ][: rules.CATEGORY_COUNT]
        elif f == "excerpt":
            texts.excerpt, texts.excerpt_chapter = _excerpt(
                candidates, int(value.get("start", 1)), int(value.get("end", 1))
            )
        else:
            setattr(texts, f, str(value).strip().strip('"„“”'))
        texts.generated_at[f] = now
    _save(slug, texts)
    return overview(slug)


def blurb_markdown(slug: str) -> tuple[str, str]:
    """(placement, blurb as Markdown) for the book export. Placement 'none' = not included."""
    texts = get_texts(slug)
    if texts.blurb_in_export == "none" or not texts.blurb.strip():
        return "none", ""
    return texts.blurb_in_export, rules.html_to_markdown(texts.blurb)
