"""KDP listing texts (M15): generate with Claude, store per project, check against KDP rules."""

import re
from datetime import UTC, datetime

from pydantic import BaseModel, create_model

from app.chapters import store as chapters
from app.content_notes import rating
from app.content_notes import service as content_notes
from app.db import row_to_dict
from app.errors import bad_request
from app.export.book import SCENE_BREAK, paragraphs
from app.generation import context
from app.genres import service as genres
from app.llm import client as llm
from app.llm import profiles
from app.llm.schema import strict_schema
from app.marketing import rules
from app.marketing.models import (
    FIELDS,
    CategorySuggestion,
    ContentLevel,
    ContentRating,
    MarketingField,
    MarketingOverview,
    MarketingTexts,
    MarketingUpdate,
)
from app.projects import store as projects
from app.projects.db import connect
from app.projects.models import Project
from app.prompts import load_prompts

EXCERPT_CHAPTERS = 2  # candidates for the reading excerpt come from the first chapters
EXCERPT_MAX_WORDS = 1200
CANDIDATE_MAX_WORDS = 6000
GUIDELINE_MAX_CHARS = 4000

P = load_prompts("marketing")
CHAPTER_LABEL = load_prompts("export", "chapter")
CATEGORY_LABEL = load_prompts("content_notes", "category")
TONE_FIELDS = {"blurb", "tagline"}  # texts that promise a tone


class _Category(BaseModel):
    path: str
    reason: str


class _Excerpt(BaseModel):
    start: int
    end: int


# Answer type per marketing field; a run asks only for the fields it generates.
FIELD_TYPES: dict[str, object] = {
    "blurb": str,
    "tagline": str,
    "keywords": list[str],
    "categories": list[_Category],
    "author_bio": str,
    "excerpt": _Excerpt,
}


# --- Storage ---------------------------------------------------------------


def get_texts(slug: str) -> MarketingTexts:
    projects.get_project(slug)
    with connect(slug) as conn:
        row = conn.execute("SELECT data FROM marketing WHERE id = 1").fetchone()
    if row is None:
        return MarketingTexts()
    return MarketingTexts.model_validate(row_to_dict(row, json_fields=("data",))["data"])


def _save(slug: str, texts: MarketingTexts) -> MarketingTexts:
    texts.updated_at = datetime.now(UTC)
    with connect(slug) as conn:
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


def content_rating(slug: str) -> ContentRating | None:
    """Age and strong categories from the stored content notes; None before any rating."""
    notes = content_notes.overview(slug)
    if notes.min_age is None:
        return None
    strong = [
        ContentLevel(category=c, level=level)
        for c, level in notes.book_levels.items()
        if level >= rating.NOTE_LEVEL
    ]
    return ContentRating(
        min_age=notes.min_age,
        target_age=notes.target_age,
        categories=sorted(strong, key=lambda item: -item.level),
        adult=notes.book_levels.get("sexual", 0) >= rating.EXPLICIT_LEVEL,
        unrated=len(notes.todo),
    )


def overview(slug: str) -> MarketingOverview:
    project = projects.get_project(slug)
    texts = get_texts(slug)
    lang = project.language
    issues = {
        "blurb": rules.check_blurb(texts.blurb),
        "tagline": rules.check_tagline(texts.tagline),
        "keywords": rules.check_keywords(texts.keywords, lang, project.title),
        "author_bio": rules.check_bio(texts.author_bio),
        "aplus": rules.check_aplus(texts.aplus),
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
            "aplus_headline": rules.APLUS_HEADLINE_MAX,
            "aplus_text": rules.APLUS_TEXT_MAX,
        },
        blurb_length=len(texts.blurb),
        has_summaries=any(c.summary.strip() for c in chapters.list_chapters(slug)),
        has_text=bool(_book_text(slug)),
        content_rating=content_rating(slug),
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


def _content_section(slug: str, language: str) -> str:
    """How strong the book's content is, so the blurb promises the right tone."""
    found = content_rating(slug)
    if found is None:
        return ""
    p = P[language]
    labels = CATEGORY_LABEL[language]
    levels = [f"- {labels[c.category]}: {c.level}/3" for c in found.categories]
    lines = [p["content_age"].format(age=found.min_age), *(levels or [p["content_mild"]])]
    return f"## {p['content']}\n\n" + "\n".join(lines) + f"\n\n{p['content_rule']}"


def _prompt(
    project: Project,
    fields: list[MarketingField],
    current: MarketingTexts,
    feedback: str,
    candidates: list[tuple[int, str]],
) -> str:
    slug = project.slug
    p = P[project.language]
    t_chapter = CHAPTER_LABEL[project.language]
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
    if TONE_FIELDS & set(fields) and (content := _content_section(slug, project.language)):
        parts.append(content)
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


def answer_schema(fields: list[str]) -> dict:
    """The answer schema with only the requested fields, all of them required."""
    answer = create_model("MarketingAnswer", **{f: (FIELD_TYPES[f], ...) for f in fields})
    return strict_schema(answer)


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
    # Stays on complete_json: the schema is a dynamic field subset and a missing field keeps
    # the current text, so there is no fixed answer model.
    result = llm.complete_json(
        system=P[project.language]["system"],
        prompt=_prompt(project, fields, current, feedback, candidates),
        schema=answer_schema(fields),
        **profiles.kwargs("marketing"),
    )

    # The author may have edited texts during the call: apply the answer to a fresh copy.
    texts = get_texts(slug)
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
