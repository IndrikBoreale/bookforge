"""Learning from corrections: differences between Claude's version and the approved
version plus feedback become general, cross-project style rules."""

import difflib
import json
from datetime import UTC, datetime

from pydantic import BaseModel

from app.chapters import store as chapters
from app.chapters.history import author_segments
from app.checks.rules import sentence_spans
from app.costs import tracker
from app.db import connect
from app.hooks import on_chapter_approved
from app.learning import exemplars  # noqa: F401  (registers its approval hook)
from app.learning.models import LearnedRule, LearningRun, RuleCreate, RuleUpdate
from app.llm.schema import strict_schema
from app.llm.tasks import run_safely
from app.llm.typed import complete_model
from app.projects import store as projects
from app.prompts import load_prompts
from app.table import Table
from app.variants import guards as variants

MAX_PAIRS = 40
MIN_CHANGED_SENTENCES = 2
MAX_PROMPT_RULES = 30


# --- Rules ----------------------------------------------------------------------


_rules = Table(
    "learned_rules",
    LearnedRule,
    json_fields=("examples", "sources"),
    not_found_code="learning.rule_not_found",
    connect=lambda _key: connect(),
)
_row = _rules.row
GLOBAL = "global"  # the key of the global database (ignored by `connect`)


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
    return _rules.get(GLOBAL, rule_id)


def create_rule(data: RuleCreate, source: str = "manual") -> LearnedRule:
    return _rules.insert(
        GLOBAL,
        {
            "language": data.language,
            "genre": data.genre,
            "text": data.text.strip(),
            "status": data.status,
            "sources": [source],
        },
    )


def update_rule(rule_id: int, data: RuleUpdate) -> LearnedRule:
    rule = get_rule(rule_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if "genre" in changes:
        changes["genre"] = None if changes["genre"] == "general" else changes["genre"]
    merged = rule.model_copy(update=changes)
    return _rules.update(
        GLOBAL,
        rule_id,
        {"text": merged.text.strip(), "status": merged.status, "genre": merged.genre},
    )


def delete_rule(rule_id: int) -> None:
    _rules.delete(GLOBAL, rule_id)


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
    # Notes of autopilot (M19), fix (M20) and replace versions describe Claude's own or
    # mechanical changes, not the author's feedback
    feedback = [
        v.feedback.strip()
        for v in reversed(versions)
        if v.feedback.strip() and v.kind not in ("autopilot", "fix", "replace")
    ]
    # Only the author's own edits count; Claude's passage rewrites (M16) are left out
    pairs = [
        p for before, after in author_segments(slug, number) for p in changed_pairs(before, after)
    ]
    return pairs, feedback


class _Rule(BaseModel):
    text: str
    existing_rule_id: int | None = None
    before: str = ""
    after: str = ""


class _Rules(BaseModel):
    rules: list[_Rule]


LEARN_SCHEMA = strict_schema(_Rules)

SYSTEM = load_prompts("learning", "system")

HEADINGS = load_prompts("learning", "headings")

TASK = load_prompts("learning", "task")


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
    variants.refuse_variant(project, "variants.no_learning")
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
    result = complete_model(
        _Rules,
        profile="learning",
        system=SYSTEM[lang],
        prompt="\n\n".join(parts),
        # Booked to the approval or the request, as before (not to the profile).
        action=tracker.current().action,
    )

    known = {r.id: r for r in existing}
    source = f"{slug}#{number}"
    new_rules = updated = 0
    now = datetime.now(UTC).isoformat()
    for item in result.rules[:5]:
        text = item.text.strip()
        if len(text) < 3:
            continue
        example = {"before": item.before[:300], "after": item.after[:300]}
        rule = known.get(item.existing_rule_id)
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


@on_chapter_approved
def learn_safely(slug: str, number: int) -> None:
    """For background tasks: log errors instead of disrupting the approval. A plot variant
    (M31) teaches nothing: its chapters may be discarded."""
    if projects.is_variant(slug):
        return
    run_safely(
        lambda: learn_from_chapter(slug, number),
        f"Learning from chapter {number} failed",
        on_error=lambda code: _record_run(slug, number, "failed", error=code),
    )


def list_runs(limit: int = 20) -> list[LearningRun]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM learning_runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [LearningRun.model_validate(dict(r)) for r in rows]
