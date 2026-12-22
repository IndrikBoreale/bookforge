"""Voice profiles of characters (feature 4): suggest one from the approved chapters and check a
chapter's dialogue against them. Both are one Claude call, only when the author asks for it.

The profile itself is a field of the Story Bible entry (`app/bible/models.py` `Voice`). The
lines a check finds become open issues of the chapter (source "voice"), so marks in the text,
auto-fix and dismissing work as for every other finding.
"""

import re

from app.bible import store as bible
from app.bible.models import Entity, Voice
from app.chapters import issues
from app.chapters import store as chapters
from app.craft.service import anchor
from app.errors import bad_request, not_found
from app.generation.bible_select import mentioned
from app.generation.context import series_entities, voice_line
from app.llm.typed import complete_model
from app.projects import store as projects
from app.prompts import load_prompts
from app.text.analysis import is_dialogue, split_paragraphs
from app.voices.models import VoiceCheckResult, VoiceDraft, VoiceFindings

T = load_prompts("voices")
SOURCE = "voice"
CATEGORY = "voice"
MAX_FINDINGS = 12
# Passages sent for a suggestion, spread evenly over the approved chapters
MAX_PASSAGES = 40
SPEECH_RE = re.compile(r"[„“”\"»«]")


def _characters(slug: str) -> list[Entity]:
    """Confirmed characters of the project's and the series Bible."""
    entities = bible.list_entities(slug) + series_entities(slug)
    return [e for e in entities if e.type == "character" and e.status == "confirmed"]


def _has_speech(paragraph: str) -> bool:
    return is_dialogue(paragraph) or bool(SPEECH_RE.search(paragraph))


def passages(entity: Entity, texts: list[str]) -> list[str]:
    """Paragraphs with speech that name the character or stand next to one that does, each
    with its neighbours: who speaks often only follows from them."""
    found = []
    for text in texts:
        paras = split_paragraphs(text)
        for i, para in enumerate(paras):
            around = "\n\n".join(paras[max(0, i - 1) : i + 2])
            if _has_speech(para) and mentioned(entity, around.casefold()):
                found.append(around)
    if len(found) <= MAX_PASSAGES:
        return found
    step = len(found) / MAX_PASSAGES
    return [found[int(i * step)] for i in range(MAX_PASSAGES)]


def suggest(slug: str, entity_id: int) -> Voice:
    """A profile drafted from the approved chapters. It is returned, not saved."""
    project = projects.get_project(slug)
    entity = next((e for e in _characters(slug) if e.id == entity_id), None)
    if entity is None:
        raise not_found("voices.not_a_character")
    texts = [
        chapters.current_content(slug, c.number)
        for c in chapters.list_chapters(slug)
        if c.status == "approved"
    ]
    found = passages(entity, texts)
    if not found:
        raise bad_request("voices.no_dialogue", name=entity.name)
    t = T[project.language]
    prompt = t["suggest_task"].format(
        name=entity.name,
        aliases=", ".join(entity.aliases) or "-",
        description=entity.description.strip() or "-",
        passages="\n\n---\n\n".join(found),
    )
    draft = complete_model(
        VoiceDraft,
        profile="voice_suggest",
        action="voice_suggest",
        system=t["suggest_system"],
        prompt=prompt,
    )
    return draft.voice()


def check(slug: str, number: int) -> VoiceCheckResult:
    """Compares the chapter's dialogue with the voice profiles. Findings of an earlier check
    that are gone are removed, dismissed ones do not come back."""
    project = projects.require_original(projects.get_project(slug), "voices.translation")
    chapters.get_chapter(slug, number)
    text = chapters.current_content(slug, number)
    if not text.strip():
        raise bad_request("chapter.no_draft", number=number)
    speakers = [e for e in _characters(slug) if not e.voice.empty and mentioned(e, text.casefold())]
    if not speakers:
        raise bad_request("voices.no_profiles", number=number)
    lang = project.language
    t = T[lang]
    prompt = t["check_task"].format(
        profiles="\n".join(f"- {e.name}: {voice_line(e.voice, lang)}" for e in speakers),
        text=text,
    )
    result = complete_model(
        VoiceFindings,
        profile="voice_check",
        action="voice_check",
        system=t["check_system"],
        prompt=prompt,
    )
    names = {n.casefold(): e.name for e in speakers for n in [e.name, *e.aliases]}
    found = {}
    for finding in result.findings:
        name = names.get(finding.character.strip().casefold())
        spot = anchor(text, finding.quote)
        if name is None or spot is None or len(found) >= MAX_FINDINGS:
            continue
        quote = text[spot[0] : spot[0] + spot[1]]
        found[issues.fingerprint(CATEGORY, [number], quote)] = (name, quote, finding)
    return VoiceCheckResult(
        characters=[e.name for e in speakers], findings=_store(slug, number, found)
    )


def _store(slug: str, number: int, found: dict) -> int:
    dismissed = issues.fingerprints(slug, SOURCE, "dismissed")
    outdated = [
        i.id
        for i in issues.list_issues(slug, "open", number)
        if i.source == SOURCE and i.fingerprint not in found
    ]
    issues.delete_open(slug, outdated)
    added = 0
    for fp, (name, quote, finding) in found.items():
        if fp in dismissed:
            continue
        explanation = f"{name}: {finding.explanation.strip()}"
        issues.add_issue(
            slug, SOURCE, [number], CATEGORY, finding.severity, quote, explanation,
            finding.suggestion.strip(), fp,
        )  # fmt: skip
        added += 1
    return added
