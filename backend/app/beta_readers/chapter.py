"""Reader findings of one chapter (M21 chapter panel) and their hand-over to the M20 auto-fix.

"Add as issue" turns non-positive findings into open `chapter_issues` with source
`beta_reader` and the fingerprint `beta:<chapter>:<normalized quote>`. From there the M20
auto-fix handles them unchanged. A finding the author dismissed is not added again, and a new
whole-book review leaves them alone (it only replaces its own sources).
"""

import re

from app.beta_readers import reading_store, store
from app.beta_readers.models import (
    SEVERITIES,
    AddIssuesRequest,
    AddIssuesResult,
    BetaChapter,
    ChapterFinding,
    ChapterReaction,
)
from app.beta_readers.reading import digest
from app.chapters import issues
from app.chapters import store as chapters
from app.craft.service import anchor
from app.errors import bad_request

SOURCE = "beta_reader"
POSITIVE = "highlight"


def fingerprint(number: int, quote: str) -> str:
    normalized = " ".join(re.findall(r"\w+", quote.lower()))
    return f"beta:{number}:{normalized}"


def _issue_states(slug: str) -> dict[str, tuple[int, str]]:
    """(issue id, status) by fingerprint; an open issue wins over a dismissed or fixed one."""
    states: dict[str, tuple[int, str]] = {}
    for status in ("fixed", "dismissed", "open"):
        for fp, issue_id in issues.fingerprints(slug, SOURCE, status).items():
            states[fp] = (issue_id, status)
    return states


def chapter_view(slug: str, number: int) -> BetaChapter:
    """Reactions and findings of the stored run for one chapter, anchored in its current text."""
    chapters.get_chapter(slug, number)
    text = chapters.current_content(slug, number)
    current = digest(text)
    names = {p.id: p.name for p in store.list_personas(slug)}
    order = {pid: i for i, pid in enumerate(names)}
    rows = [r for r in reading_store.chapter_rows(slug, number) if r["persona_id"] in names]
    rows.sort(key=lambda r: order[r["persona_id"]])
    states = _issue_states(slug)
    reactions, findings = [], []
    for row in rows:
        reaction, name = row["reaction"], names[row["persona_id"]]
        outdated = row["text_hash"] != current
        reactions.append(
            ChapterReaction(
                **reaction.model_dump(exclude={"findings", "characters", "guesses", "questions"}),
                name=name,
                outdated=outdated,
                created_at=row["created_at"],
            )
        )
        for finding in reaction.findings:
            spot = anchor(text, finding.quote) if finding.quote.strip() else None
            fp = fingerprint(number, finding.quote)
            issue_id, status = states.get(fp, (None, None))
            findings.append(
                ChapterFinding(
                    **finding.model_dump(exclude={"offset", "length"}),
                    offset=spot[0] if spot else None,
                    length=spot[1] if spot else None,
                    persona_id=row["persona_id"],
                    name=name,
                    outdated=outdated,
                    fingerprint=fp,
                    issue_id=issue_id,
                    issue_status=status,
                )
            )
    return BetaChapter(
        chapter=number,
        outdated=any(r.outdated for r in reactions),
        reactions=reactions,
        findings=findings,
    )


def add_issues(slug: str, number: int, data: AddIssuesRequest) -> AddIssuesResult:
    """Adds the chosen (or all) non-positive findings of the chapter as open issues. Findings
    of several personas on the same passage become one issue."""
    view = chapter_view(slug, number)
    wanted = None if data.fingerprints is None else set(data.fingerprints)
    chosen = [
        f
        for f in view.findings
        if f.category != POSITIVE and (wanted is None or f.fingerprint in wanted)
    ]
    if wanted is not None and not chosen:
        raise bad_request("beta.no_findings")
    groups: dict[str, list[ChapterFinding]] = {}
    for finding in chosen:
        groups.setdefault(finding.fingerprint, []).append(finding)
    result = AddIssuesResult(issue_ids=[])
    for fp, group in groups.items():
        if group[0].issue_status == "dismissed":
            result.skipped_dismissed += 1
            continue
        if group[0].offset is None:
            result.skipped_missing += 1
            continue
        main = max(group, key=lambda f: SEVERITIES.index(f.severity))
        explanation = "\n".join(
            f"{f.name}: {f.explanation.strip()}" if f.explanation.strip() else f.name for f in group
        )
        issue = issues.add_issue(
            slug, SOURCE, [number], main.category, main.severity, main.quote.strip(),
            explanation, "", fp,
        )  # fmt: skip
        result.issue_ids.append(issue.id)
    return result
