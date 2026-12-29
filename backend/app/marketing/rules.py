"""KDP limits and checks for listing texts. Sources: docs/kdp-marketing.md."""

import re
from html import unescape

from pydantic import BaseModel, Field

DESCRIPTION_MAX = 4000  # characters, HTML tags included
KEYWORD_COUNT = 7
KEYWORD_MAX = 50  # characters per keyword box
CATEGORY_COUNT = 3
TAGLINE_MAX = 150  # BookForge guideline, not a KDP field
# A+ content: BookForge guidelines so a module fits common layouts, not Amazon limits
APLUS_MODULES = 5
APLUS_HEADLINE_MAX = 100
APLUS_TEXT_MAX = 500

# Tags the KDP description editor accepts.
ALLOWED_TAGS = ("br", "p", "b", "em", "i", "u", "h4", "h5", "h6", "ol", "ul", "li")

MARKETPLACE = {"de": "amazon.de", "en": "amazon.com"}

# Terms KDP forbids or discourages in keywords (lowercase, matched as whole words).
BANNED_KEYWORD_TERMS = {
    "de": [
        "kostenlos",
        "gratis",
        "bestseller",
        "brandneu",
        "neuerscheinung",
        "angebot",
        "kindle unlimited",
        "kdp select",
        "kindle",
        "buch",
    ],
    "en": [
        "free",
        "bestseller",
        "bestselling",
        "best selling",
        "new release",
        "brand new",
        "on sale",
        "available now",
        "kindle unlimited",
        "kdp select",
        "kindle",
        "book",
    ],
}

# Possessive (`*+`, `++`): a long run of spaces or digits after "<" is read only once
TAG_RE = re.compile(r"<\s*+(/?)\s*+([a-zA-Z0-9]++)[^>]*>")
# Only from the start of a run of such characters: what is not found from there is not found from
# further inside. Reading the rest again from every word would take quadratic time.
URL_RE = re.compile(
    r"(https?://|www\.)\S+|(?<![\w.-])[.-]*+\w[\w.-]*\.(com|de|net|org|io|at|ch)\b", re.I
)
EMAIL_RE = re.compile(r"(?<![\w.+-])[.+-]*+\w[\w.+-]*+@[\w-]++\.[\w.-]+\b")
PHONE_RE = re.compile(r"(?:\+|\b0)\d[\d\s/-]{6,}\d")
EMOJI_RE = re.compile("[\U0001f000-\U0001faff☀-➿]")


class Issue(BaseModel):
    """A finding for one field; the UI translates the code (marketing.issue.<code>)."""

    code: str
    params: dict = Field(default_factory=dict)


def html_tags(html: str) -> list[str]:
    return [m.group(2).lower() for m in TAG_RE.finditer(html)]


def strip_unsupported_tags(html: str) -> str:
    """Remove tags KDP does not accept, keep their text. Attributes are dropped too."""

    def repl(m: re.Match) -> str:
        closing, tag = m.group(1), m.group(2).lower()
        if tag not in ALLOWED_TAGS:
            return ""
        if tag == "br":
            return "<br>"
        return f"<{closing}{tag}>"

    return TAG_RE.sub(repl, html).strip()


def html_to_markdown(html: str) -> str:
    """Blurb HTML as Markdown paragraphs for the book export."""
    text = re.sub(r"<\s*+br\s*+/?>", "\n", html, flags=re.I)
    text = re.sub(r"<\s*+/?\s*+(p|h4|h5|h6|ul|ol)\s*+>", "\n\n", text, flags=re.I)
    text = re.sub(r"<\s*+li\s*+>", "\n\n- ", text, flags=re.I)
    text = re.sub(r"<\s*+/?\s*+(b|strong)\s*+>", "**", text, flags=re.I)
    text = re.sub(r"<\s*+/?\s*+(i|em)\s*+>", "*", text, flags=re.I)
    text = TAG_RE.sub("", text)
    text = unescape(text)
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text)]
    return "\n\n".join(b for b in blocks if b)


def _contact_issues(text: str) -> list[Issue]:
    issues = []
    if URL_RE.search(text) or EMAIL_RE.search(text) or PHONE_RE.search(text):
        issues.append(Issue(code="contact"))
    if EMOJI_RE.search(text):
        issues.append(Issue(code="emoji"))
    return issues


def check_blurb(blurb: str) -> list[Issue]:
    if not blurb.strip():
        return []
    issues = []
    if len(blurb) > DESCRIPTION_MAX:
        issues.append(Issue(code="too_long", params={"length": len(blurb), "max": DESCRIPTION_MAX}))
    bad = sorted({t for t in html_tags(blurb) if t not in ALLOWED_TAGS})
    if bad:
        issues.append(Issue(code="tags", params={"tags": ", ".join(f"<{t}>" for t in bad)}))
    return issues + _contact_issues(TAG_RE.sub(" ", blurb))


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def check_keywords(keywords: list[str], language: str, title: str = "") -> list[Issue]:
    issues = []
    filled = [k for k in keywords if k.strip()]
    if len(keywords) > KEYWORD_COUNT:
        issues.append(Issue(code="count", params={"count": len(keywords), "max": KEYWORD_COUNT}))
    title_words = {w for w in re.findall(r"\w+", title.lower()) if len(w) > 3}
    seen: set[str] = set()
    for i, keyword in enumerate(keywords, start=1):
        if not keyword.strip():
            continue
        norm = _norm(keyword)
        if len(keyword) > KEYWORD_MAX:
            issues.append(
                Issue(
                    code="keyword_too_long",
                    params={"index": i, "length": len(keyword), "max": KEYWORD_MAX},
                )
            )
        if any(q in keyword for q in '"„“”«»'):
            issues.append(Issue(code="keyword_quotes", params={"index": i}))
        if TAG_RE.search(keyword):
            issues.append(Issue(code="keyword_html", params={"index": i}))
        for term in BANNED_KEYWORD_TERMS.get(language, []):
            if re.search(rf"\b{re.escape(term)}\b", norm):
                issues.append(Issue(code="keyword_banned", params={"index": i, "term": term}))
                break
        overlap = sorted(title_words & set(re.findall(r"\w+", norm)))
        if overlap:
            issues.append(
                Issue(code="keyword_in_title", params={"index": i, "words": ", ".join(overlap)})
            )
        if norm in seen:
            issues.append(Issue(code="keyword_duplicate", params={"index": i}))
        seen.add(norm)
    if 0 < len(filled) < KEYWORD_COUNT:
        issues.append(Issue(code="unused", params={"count": len(filled), "max": KEYWORD_COUNT}))
    return issues


def check_tagline(tagline: str) -> list[Issue]:
    issues = []
    if len(tagline) > TAGLINE_MAX:
        issues.append(Issue(code="too_long", params={"length": len(tagline), "max": TAGLINE_MAX}))
    return issues + _contact_issues(tagline)


def check_bio(bio: str) -> list[Issue]:
    return _contact_issues(bio)


def check_aplus(modules: list) -> list[Issue]:
    """Lengths and contact details per module (1-based `module` in the params)."""
    issues = []
    for i, module in enumerate(modules, start=1):
        if len(module.headline) > APLUS_HEADLINE_MAX:
            params = {"module": i, "length": len(module.headline), "max": APLUS_HEADLINE_MAX}
            issues.append(Issue(code="aplus_headline", params=params))
        if len(module.text) > APLUS_TEXT_MAX:
            params = {"module": i, "length": len(module.text), "max": APLUS_TEXT_MAX}
            issues.append(Issue(code="aplus_text", params=params))
        issues += _contact_issues(f"{module.headline} {module.text}")
    return issues
