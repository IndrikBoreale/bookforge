"""Learning from corrections: differences between Claude's version and the approved
version plus feedback become general, cross-project style rules."""

import difflib
import json
import logging
from datetime import UTC, datetime

from app.chapters import store as chapters
from app.checks.rules import sentence_spans
from app.db import connect
from app.errors import not_found
from app.learning.models import LearnedRule, LearningRun, RuleCreate, RuleUpdate
from app.llm import client as llm
from app.projects import store as projects

log = logging.getLogger(__name__)

AI_KINDS = {"generated", "regenerated", "translated"}
MAX_PAIRS = 40
MIN_CHANGED_SENTENCES = 2
MAX_PROMPT_RULES = 30


# --- Rules ----------------------------------------------------------------------


def _row(row) -> LearnedRule:
    data = dict(row)
    data["examples"] = json.loads(data["examples"])
    data["sources"] = json.loads(data["sources"])
    return LearnedRule.model_validate(data)


def list_rules(
    language: str | None = None, status: str | None = None, genre: str | None = None
) -> list[LearnedRule]:
    """With genre: general rules plus the rules of this genre."""
    query = "SELECT * FROM learned_rules WHERE 1=1"
    params: list = []
    if language:
        query += " AND language = ?"
        params.append(language)
    if genre:
        query += " AND (genre IS NULL OR genre = ?)"
        params.append(genre)
    if status:
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY status = 'rejected', evidence_count DESC, updated_at DESC"
    with connect() as conn:
        return [_row(r) for r in conn.execute(query, params).fetchall()]


def get_rule(rule_id: int) -> LearnedRule:
    with connect() as conn:
        row = conn.execute("SELECT * FROM learned_rules WHERE id = ?", (rule_id,)).fetchone()
    if row is None:
        raise not_found("learning.rule_not_found", id=rule_id)
    return _row(row)


def create_rule(data: RuleCreate, source: str = "manual") -> LearnedRule:
    now = datetime.now(UTC).isoformat()
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO learned_rules (language, genre, text, status, sources, created_at,"
            " updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                data.language,
                data.genre,
                data.text.strip(),
                data.status,
                json.dumps([source]),
                now,
                now,
            ),
        )
        rule_id = cur.lastrowid
    return get_rule(rule_id)


def update_rule(rule_id: int, data: RuleUpdate) -> LearnedRule:
    rule = get_rule(rule_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if "genre" in changes:
        changes["genre"] = None if changes["genre"] == "general" else changes["genre"]
    merged = rule.model_copy(update=changes)
    with connect() as conn:
        conn.execute(
            "UPDATE learned_rules SET text = ?, status = ?, genre = ?, updated_at = ? WHERE id = ?",
            (
                merged.text.strip(),
                merged.status,
                merged.genre,
                datetime.now(UTC).isoformat(),
                rule_id,
            ),
        )
    return get_rule(rule_id)


def delete_rule(rule_id: int) -> None:
    get_rule(rule_id)
    with connect() as conn:
        conn.execute("DELETE FROM learned_rules WHERE id = ?", (rule_id,))


def active_rules(
    language: str, genre: str | None = None, extra_genres: list[str] | tuple = ()
) -> list[LearnedRule]:
    """General rules plus the rules of the genre and of mixed-in genres.

    Without genre (older projects) only the general rules.
    """
    genres = {genre, *extra_genres} if genre else set()
    rules = [r for r in list_rules(language, "active") if r.genre is None or r.genre in genres]
    return rules[:MAX_PROMPT_RULES]


# --- Differences ----------------------------------------------------------------


def changed_pairs(before: str, after: str) -> list[tuple[str, str]]:
    """Sentence-level differences: (before, after); an empty side = deleted or inserted."""
    a = [s for _, s in sentence_spans(before)]
    b = [s for _, s in sentence_spans(after)]
    pairs: list[tuple[str, str]] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        if tag == "replace" and i2 - i1 == j2 - j1:
            # Same number of sentences replaced: compare sentence by sentence
            pairs.extend((x, y) for x, y in zip(a[i1:i2], b[j1:j2], strict=True) if x != y)
        else:
            pairs.append((" ".join(a[i1:i2]), " ".join(b[j1:j2])))
    return pairs


def _learning_material(slug: str, number: int) -> tuple[list[tuple[str, str]], list[str]]:
    versions = chapters.list_versions(slug, number)  # newest first
    final = chapters.current_content(slug, number)
    feedback = [v.feedback.strip() for v in reversed(versions) if v.feedback.strip()]
    last_ai = next((v for v in versions if v.kind in AI_KINDS), None)
    if last_ai is None:
        return [], feedback
    ai_text = chapters.get_version(slug, number, last_ai.version).content
    return changed_pairs(ai_text, final), feedback


LEARN_SCHEMA = {
    "type": "object",
    "properties": {
        "rules": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "existing_rule_id": {"type": ["integer", "null"]},
                    "before": {"type": "string"},
                    "after": {"type": "string"},
                },
                "required": ["text", "existing_rule_id", "before", "after"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["rules"],
    "additionalProperties": False,
}

SYSTEM = {
    "de": (
        "Du analysierst, wie eine Autorin oder ein Autor die Texte einer KI korrigiert, und "
        "leitest daraus allgemeine, wiederverwendbare Stilregeln ab. Du formulierst nur Muster, "
        "die über dieses Kapitel hinaus gelten, nie inhaltliche Einzelentscheidungen."
    ),
    "en": (
        "You analyse how an author corrects an AI's texts and derive general, reusable style "
        "rules from it. You only state patterns that apply beyond this chapter, never one-off "
        "content decisions."
    ),
}

HEADINGS = {
    "de": (
        "Bestehende Regeln",
        "Rückmeldungen",
        "Korrekturen (KI-Fassung → Fassung des Autors)",
        "VORHER",
        "NACHHER",
        "(nichts)",
        "(gestrichen)",
    ),
    "en": (
        "Existing rules",
        "Feedback",
        "Corrections (AI version → author's version)",
        "BEFORE",
        "AFTER",
        "(nothing)",
        "(deleted)",
    ),
}

TASK = {
    "de": (
        "Leite aus den Korrekturen und Rückmeldungen höchstens 5 Stilregeln ab. Jede Regel ist "
        "eine kurze, prüfbare Anweisung an die KI (z. B. „Dialogbegleitsätze knapp halten, "
        "meist nur ‚sagte sie‘“). Entspricht eine Regel einer bestehenden Regel oben, gib deren "
        "Nummer als existing_rule_id an, sonst null. Gib je Regel ein kurzes Beispiel vorher und "
        "nachher aus den Korrekturen. Gibt es kein klares Muster (z. B. nur Tippfehler oder "
        "Handlungsänderungen), liefere eine leere Liste. Regeln auf Deutsch."
    ),
    "en": (
        "Derive at most 5 style rules from the corrections and feedback. Each rule is a short, "
        "checkable instruction to the AI (e.g. “Keep dialogue tags short, mostly ‘she said’”). "
        "If a rule matches an existing rule above, give its number as existing_rule_id, "
        "otherwise null. Give a short before and after example from the corrections for each "
        "rule. If there is no clear pattern (e.g. only typos or plot changes), return an empty "
        "list. Rules in English."
    ),
}


def _record_run(slug: str, number: int, status: str, **values) -> LearningRun:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO learning_runs (project, chapter, status, changes, new_rules,"
            " updated_rules, error, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                slug,
                number,
                status,
                values.get("changes", 0),
                values.get("new_rules", 0),
                values.get("updated_rules", 0),
                values.get("error"),
                datetime.now(UTC).isoformat(),
            ),
        )
        run_id = cur.lastrowid
        row = conn.execute("SELECT * FROM learning_runs WHERE id = ?", (run_id,)).fetchone()
    return LearningRun.model_validate(dict(row))


def learn_from_chapter(slug: str, number: int) -> LearningRun:
    project = projects.get_project(slug)
    lang = project.language
    pairs, feedback = _learning_material(slug, number)
    if len(pairs) < MIN_CHANGED_SENTENCES and not feedback:
        return _record_run(slug, number, "skipped", changes=len(pairs))

    existing = [r for r in list_rules(lang, genre=project.genre) if r.status != "rejected"]
    h_rules, h_feedback, h_pairs, before, after, nothing, deleted = HEADINGS[lang]
    parts = []
    if existing:
        parts.append(f"## {h_rules}\n\n" + "\n".join(f"{r.id}. {r.text}" for r in existing))
    if feedback:
        parts.append(f"## {h_feedback}\n\n" + "\n".join(f"- {f}" for f in feedback))
    if pairs:
        parts.append(
            f"## {h_pairs}\n\n"
            + "\n\n".join(
                f"{before}: {a or nothing}\n{after}: {b or deleted}" for a, b in pairs[:MAX_PAIRS]
            )
        )
    parts.append(TASK[lang])
    result = llm.complete_json(
        system=SYSTEM[lang], prompt="\n\n".join(parts), schema=LEARN_SCHEMA, effort="medium"
    )

    known = {r.id: r for r in existing}
    source = f"{slug}#{number}"
    new_rules = updated = 0
    now = datetime.now(UTC).isoformat()
    for raw in result.get("rules", [])[:5]:
        text = str(raw.get("text", "")).strip()
        if len(text) < 3:
            continue
        example = {
            "before": str(raw.get("before", ""))[:300],
            "after": str(raw.get("after", ""))[:300],
        }
        rule = known.get(raw.get("existing_rule_id"))
        with connect() as conn:
            if rule:
                examples = ([e.model_dump() for e in rule.examples] + [example])[-3:]
                sources = sorted(set(rule.sources) | {source})
                conn.execute(
                    "UPDATE learned_rules SET evidence_count = evidence_count + 1, examples = ?,"
                    " sources = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(examples, ensure_ascii=False), json.dumps(sources), now, rule.id),
                )
                updated += 1
            else:
                conn.execute(
                    "INSERT INTO learned_rules (language, genre, text, status, examples,"
                    " sources, created_at, updated_at) VALUES (?, ?, ?, 'proposed', ?, ?, ?, ?)",
                    (
                        lang,
                        project.genre,
                        text,
                        json.dumps([example], ensure_ascii=False),
                        json.dumps([source]),
                        now,
                        now,
                    ),
                )
                new_rules += 1
    return _record_run(
        slug, number, "done", changes=len(pairs), new_rules=new_rules, updated_rules=updated
    )


def learn_safely(slug: str, number: int) -> None:
    """For background tasks: log errors instead of disrupting the approval."""
    try:
        learn_from_chapter(slug, number)
    except Exception as exc:
        log.exception("Learning from chapter %s failed", number)
        detail = getattr(exc, "detail", None)
        code = detail.get("code") if isinstance(detail, dict) else "unknown"
        _record_run(slug, number, "failed", error=code)


def list_runs(limit: int = 20) -> list[LearningRun]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM learning_runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [LearningRun.model_validate(dict(r)) for r in rows]
