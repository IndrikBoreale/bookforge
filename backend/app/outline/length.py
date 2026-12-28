"""Length planning: chapter word targets within the project's length limits.

Pure logic without Claude calls. Limits are optional; without them the guide value
`style.chapter_words` applies and Claude chooses the lengths freely."""

import math
from collections.abc import Collection

from app.outline.models import LengthReport
from app.projects.models import LengthLimits, Project

STEP = 50  # Word targets are rounded to this step
EXPAND_ROOM = 1.15
MIN_WORDS = 100
MAX_WORDS = 50_000


def _bounds(limits: LengthLimits) -> tuple[int, int]:
    return limits.chapter_words_min or MIN_WORDS, limits.chapter_words_max or MAX_WORDS


def clamp(value: int, limits: LengthLimits) -> int:
    low, high = _bounds(limits)
    return max(low, min(high, value))


def guide_words(project: Project, chapters: int | None = None) -> int:
    """Default chapter length: the style guide value, raised so that `chapters` chapters
    reach the book minimum and lowered so they stay under the book maximum."""
    limits = project.length
    words = project.style.chapter_words
    if chapters:
        if limits.book_words_min:
            words = max(words, math.ceil(limits.book_words_min / chapters / STEP) * STEP)
        if limits.book_words_max:
            words = min(words, limits.book_words_max // chapters // STEP * STEP)
    return clamp(words, limits)


def expand_limit(target: int, limits: LengthLimits) -> int:
    """Most words an expanded chapter should have: a little above its target, because Claude
    cannot count exactly, but never above the chapter maximum."""
    upper = math.ceil(target * EXPAND_ROOM / STEP) * STEP
    return max(target, clamp(upper, limits))


def fit_targets(
    targets: list[int | None], project: Project, fixed: Collection[int] = ()
) -> list[int]:
    """Fills missing targets with the guide value, keeps every target within the chapter
    limits and scales all targets so their sum meets the book limits where possible.
    The targets at the positions `fixed` count in the sum, but stay as they are; if they leave
    the others too little room, the sum misses the book limits."""
    limits = project.length
    guide = guide_words(project, len(targets))
    values = [
        (t or guide) if i in fixed else clamp(t or guide, limits) for i, t in enumerate(targets)
    ]
    kept = sum(values[i] for i in fixed)
    goal = None
    total = sum(values)
    if limits.book_words_min and total < limits.book_words_min:
        goal, rounding = limits.book_words_min, math.ceil
    elif limits.book_words_max and total > limits.book_words_max:
        goal, rounding = limits.book_words_max, math.floor
    if goal is None or total <= kept:
        return values
    least = limits.chapter_words_min or guide // 2
    if fixed and goal - kept < least * (len(values) - len(fixed)):
        return values  # No room for real chapters: the length report warns instead
    for _ in range(5):  # Clamping can leave a rest: spread it over the remaining chapters
        factor = (goal - kept) / (total - kept)
        values = [
            v if i in fixed else clamp(int(rounding(v * factor / STEP) * STEP), limits)
            for i, v in enumerate(values)
        ]
        total = sum(values)
        done = total >= goal if rounding is math.ceil else total <= goal
        if done or factor == 1:
            break
    return values


def report(words: dict[int, int], limits: LengthLimits) -> LengthReport:
    """Compares chapter lengths (planned targets or written words) with the limits."""
    total = sum(words.values())
    issues: list[str] = []
    if words and limits.book_words_min and total < limits.book_words_min:
        issues.append("book_below_min")
    if limits.book_words_max and total > limits.book_words_max:
        issues.append("book_above_max")
    if words and limits.chapters_min and len(words) < limits.chapters_min:
        issues.append("chapters_below_min")
    if limits.chapters_max and len(words) > limits.chapters_max:
        issues.append("chapters_above_max")
    short = sorted(
        n for n, w in words.items() if limits.chapter_words_min and w < limits.chapter_words_min
    )
    long = sorted(
        n for n, w in words.items() if limits.chapter_words_max and w > limits.chapter_words_max
    )
    if short:
        issues.append("chapter_below_min")
    if long:
        issues.append("chapter_above_max")
    return LengthReport(
        total=total, chapters=len(words), issues=issues, short_chapters=short, long_chapters=long
    )


def plan_report(targets: list[int | None], project: Project) -> LengthReport:
    """Planned book length: outline targets, missing ones count with the guide value."""
    guide = guide_words(project, len(targets))
    return report({i: t or guide for i, t in enumerate(targets, start=1)}, project.length)


def _range_text(t: dict, prefix: str, low: int | None, high: int | None) -> str:
    if low and high:
        return t[f"{prefix}_range"].format(min=low, max=high)
    if low:
        return t[f"{prefix}_min"].format(n=low)
    if high:
        return t[f"{prefix}_max"].format(n=high)
    return ""


def prompt_texts(project: Project, target_chapters: int | None, t: dict) -> tuple[str, str]:
    """(chapter count, length) sentences for the outline prompt."""
    limits = project.length
    if target_chapters:
        count = t["count_fixed"].format(n=target_chapters)
    else:
        count = _range_text(t, "count", limits.chapters_min, limits.chapters_max)
        count = count or t["count_free"]
    guide = guide_words(project, target_chapters)
    parts = [t["length_targets"].format(words=guide)]
    parts.append(_range_text(t, "length_book", limits.book_words_min, limits.book_words_max))
    parts.append(
        _range_text(t, "length_chapter", limits.chapter_words_min, limits.chapter_words_max)
    )
    return count, " ".join(p for p in parts if p)
