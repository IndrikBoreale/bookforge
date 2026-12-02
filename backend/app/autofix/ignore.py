"""Ignore list for the whole-book review (M20): the findings the author dismissed are passed
to the next review, so Claude does not report them again. `issues.replace_from_review` also
drops any finding whose fingerprint matches a dismissed one."""

from app.chapters import issues
from app.prompts import load_prompts

T = load_prompts("autofix")
MAX_TEXT = 200


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT].rstrip() + "…"


def review_section(slug: str, lang: str) -> str:
    """Prompt section listing the dismissed findings, or "" if there are none."""
    dismissed = issues.dismissed_findings(slug)
    if not dismissed:
        return ""
    t = T[lang]
    lines = []
    for issue in dismissed:
        where = t["chapter"].format(number=", ".join(map(str, issue.chapters)))
        quote = f' "{_short(issue.quote)}"' if issue.quote.strip() else ""
        lines.append(f"- [{issue.category}, {where}]{quote}: {_short(issue.explanation)}")
    return f"## {t['ignored_title']}\n\n" + "\n".join(lines) + f"\n\n{t['ignored_task']}"
