"""Connection to a local LanguageTool server (Docker, port 8010)."""

import logging
import re

import httpx

from app.checks.models import Issue, IssueKind
from app.config import get_settings

log = logging.getLogger(__name__)

LANGUAGE_CODES = {"de": "de-DE", "en": "en-US"}
CHUNK_CHARS = 15_000
TIMEOUT = httpx.Timeout(60.0, connect=2.0)


class LanguageToolUnavailable(Exception):
    pass


def is_available() -> bool:
    try:
        response = httpx.get(f"{get_settings().languagetool_url}/v2/languages", timeout=2.0)
        return response.status_code == 200
    except httpx.HTTPError:
        return False


def _chunks(text: str) -> list[tuple[int, str]]:
    """Split text at paragraph boundaries into chunks, each with its start position."""
    chunks: list[tuple[int, str]] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + CHUNK_CHARS)
        if end < len(text):
            boundary = text.rfind("\n\n", start, end)
            if boundary > start:
                end = boundary + 2
        chunks.append((start, text[start:end]))
        start = end
    return chunks


def _kind(match: dict) -> IssueKind:
    rule = match.get("rule", {})
    issue_type = rule.get("issueType", "")
    category = rule.get("category", {}).get("id", "")
    if issue_type == "misspelling" or category == "TYPOS":
        return "spelling"
    if issue_type == "typographical" or category in {"TYPOGRAPHY", "PUNCTUATION"}:
        return "typography"
    if issue_type == "grammar" or category in {"GRAMMAR", "CASING", "CONFUSED_WORDS"}:
        return "grammar"
    return "style"


def check(text: str, language: str) -> list[Issue]:
    url = f"{get_settings().languagetool_url}/v2/check"
    issues: list[Issue] = []
    for offset, chunk in _chunks(text):
        if not chunk.strip():
            continue
        try:
            response = httpx.post(
                url,
                data={"text": chunk, "language": LANGUAGE_CODES[language]},
                timeout=TIMEOUT,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise LanguageToolUnavailable(str(exc)) from exc
        for match in response.json().get("matches", []):
            start = offset + match["offset"]
            length = match["length"]
            rule = match.get("rule", {})
            issues.append(
                Issue(
                    kind=_kind(match),
                    offset=start,
                    length=length,
                    text=text[start : start + length],
                    rule_id=f"LT:{rule.get('id', 'UNKNOWN')}",
                    message=re.sub(r"\s+", " ", match.get("message", "")).strip(),
                    replacements=[r["value"] for r in match.get("replacements", [])[:5]],
                )
            )
    return issues
