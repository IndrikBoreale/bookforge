"""Style profile of a project: weight sources, bundle metrics, generate the guide."""

from datetime import UTC, datetime

from pydantic import BaseModel

from app.errors import bad_request
from app.genres import service as genres
from app.library import store as library
from app.library.models import LibraryItem
from app.llm.client import complete
from app.projects import store as projects
from app.projects.models import Project, ProjectUpdate, StyleProfile, StyleTargets
from app.style.metrics import AggregatedMetrics, aggregate
from app.style.passages import chunk_passages

EXCERPT_WORDS = 200
MAX_EXCERPTS = 4


class StyleSourceView(BaseModel):
    item: LibraryItem
    weight: float


class StyleOverview(BaseModel):
    profile: StyleProfile
    sources: list[StyleSourceView]
    aggregated: AggregatedMetrics | None
    targets: StyleTargets


def _resolved_sources(project: Project) -> list[StyleSourceView]:
    known = {item.id: item for item in library.list_items()}
    views = []
    for source in project.style_profile.sources:
        item = known.get(source.item_id)
        if item is not None:
            weight = item.weight if source.weight is None else source.weight
            views.append(StyleSourceView(item=item, weight=weight))
    return views


def overview(slug: str) -> StyleOverview:
    project = projects.get_project(slug)
    sources = _resolved_sources(project)
    metrics = [(library.get_metrics(s.item.id), s.weight) for s in sources]
    aggregated = aggregate([(m, w) for m, w in metrics if m is not None])
    return StyleOverview(
        profile=project.style_profile, sources=sources, aggregated=aggregated, targets=project.style
    )


def _clean_words(values: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for value in values:
        word = " ".join(value.split())
        if word and word.casefold() not in seen:
            seen[word.casefold()] = word
    return list(seen.values())


def save_profile(slug: str, profile: StyleProfile) -> StyleOverview:
    known = {item.id for item in library.list_items()}
    unknown = [s.item_id for s in profile.sources if s.item_id not in known]
    if unknown:
        raise bad_request("style.unknown_source", ids=unknown)
    current = projects.get_project(slug).style_profile
    cleaned = profile.model_copy(
        update={
            "preferred_words": _clean_words(profile.preferred_words),
            "forbidden_words": _clean_words(profile.forbidden_words),
            # The generation timestamp stays until it is generated again.
            "guideline_generated_at": profile.guideline_generated_at
            or current.guideline_generated_at,
        }
    )
    projects.update_project(slug, ProjectUpdate(style_profile=cleaned))
    return overview(slug)


def apply_suggestion(slug: str) -> StyleOverview:
    data = overview(slug)
    if data.aggregated is None:
        raise bad_request("style.no_sources")
    target = data.aggregated.suggested_sentence_target
    maximum = max(data.aggregated.suggested_sentence_max, target)
    projects.update_project(
        slug,
        ProjectUpdate(
            style=StyleTargets(
                sentence_length_target=target,
                sentence_length_max=maximum,
                chapter_words=data.targets.chapter_words,
            )
        ),
    )
    return overview(slug)


def _excerpts(sources: list[StyleSourceView]) -> list[tuple[str, str]]:
    """A few short excerpts, preferably from the most heavily weighted sources."""
    excerpts: list[tuple[str, str]] = []
    for source in sorted(sources, key=lambda s: s.weight, reverse=True):
        passages = chunk_passages(library.read_text(source.item.id))
        if not passages:
            continue
        # Take from the middle: beginnings often contain front matter or a foreword.
        passage = passages[len(passages) // 2]
        short = " ".join(passage.split()[:EXCERPT_WORDS])
        excerpts.append((source.item.title, short))
        if len(excerpts) >= MAX_EXCERPTS:
            break
    return excerpts


SYSTEM_PROMPT = {
    "de": (
        "Du bist Lektorin für Belletristik. Du beschreibst Schreibstile so präzise, dass eine "
        "Autorin oder ein Sprachmodell daran neue Kapitel im selben Stil schreiben kann. "
        "Du kopierst keine Formulierungen aus den Auszügen, sondern beschreibst Muster."
    ),
    "en": (
        "You are a fiction editor. You describe writing styles precisely enough that an author "
        "or a language model can write new chapters in the same style. You never copy phrases "
        "from the excerpts; you describe patterns."
    ),
}

INSTRUCTIONS = {
    "de": (
        "Erstelle eine Stilrichtlinie auf Deutsch als Markdown mit diesen Abschnitten: "
        "Erzählperspektive und Zeitform, Satzbau und Rhythmus, Wortwahl, Dialoge, "
        "Beschreibungen und Bildsprache, Tempo und Absatzgestaltung, Dos and Don'ts. "
        "Jeder Abschnitt hat 2 bis 5 knappe, prüfbare Regeln. Eigene Texte des Autors "
        "(Art: eigener Text) haben Vorrang vor Referenzbüchern."
    ),
    "en": (
        "Write a style guide in English as Markdown with these sections: point of view and "
        "tense, sentence structure and rhythm, word choice, dialogue, description and imagery, "
        "pacing and paragraphing, dos and don'ts. Each section has 2 to 5 concise, checkable "
        "rules. The author's own texts (kind: own text) take precedence over reference books."
    ),
}


def generate_guideline(slug: str) -> StyleOverview:
    project = projects.get_project(slug)
    data = overview(slug)
    if data.aggregated is None:
        raise bad_request("style.no_sources")
    lang = project.language
    agg = data.aggregated
    kind_label = {
        "de": {"own": "eigener Text", "reference": "Referenzbuch"},
        "en": {"own": "own text", "reference": "reference book"},
    }[lang]

    lines = [f"Buchsprache: {lang}"]
    for i, genre in enumerate(project.genres):
        info = genres.load(genre, lang)
        settings = project.genre_settings
        sub_id = settings.subgenre if i == 0 else settings.extra_subgenres.get(genre)
        sub = next((s for s in info.subgenres if s.id == sub_id), None)
        prefix = "Genre" if i == 0 else "Beigemischtes Genre"
        lines.append(f"{prefix}: {info.label}" + (f" ({sub.label})" if sub else ""))
        if sub:
            lines.append(f"Ton des Subgenres: {sub.tone}")
    lines += [
        "Quellen:",
        *[
            f"- {s.item.title} ({kind_label[s.item.kind]}, Gewicht {s.weight:g})"
            for s in data.sources
        ],
        "",
        "Kennzahlen (gewichtet):",
        f"- Satzlänge Mittel {agg.sentence_length_mean:.1f}, Median "
        f"{agg.sentence_length_median:.1f}, 90%-Wert {agg.sentence_length_p90:.1f} Wörter",
        f"- Absatzlänge Mittel {agg.paragraph_length_mean:.1f} Wörter",
        f"- Dialoganteil {agg.dialogue_ratio:.0%}",
        f"- Wortschatzbreite {agg.lexical_variety:.2f}",
        f"- Häufige Inhaltswörter: {', '.join(w for w, _ in agg.top_words[:20])}",
    ]
    profile = project.style_profile
    if profile.preferred_words:
        lines.append(f"- Bevorzugte Wörter des Autors: {', '.join(profile.preferred_words)}")
    if profile.forbidden_words:
        lines.append(f"- Verbotene Wörter: {', '.join(profile.forbidden_words)}")
    lines.append("")
    for title, text in _excerpts(data.sources):
        lines += [f"Auszug aus „{title}“:", "<auszug>", text, "</auszug>", ""]
    lines.append(INSTRUCTIONS[lang])

    guideline = complete(system=SYSTEM_PROMPT[lang], prompt="\n".join(lines), effort="medium")
    updated = profile.model_copy(
        update={"guideline": guideline, "guideline_generated_at": datetime.now(UTC)}
    )
    projects.update_project(slug, ProjectUpdate(style_profile=updated))
    return overview(slug)
