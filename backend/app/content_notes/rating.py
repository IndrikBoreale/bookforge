"""Local, deterministic age recommendation from the content levels (no Claude).

Loosely follows the age steps of German youth protection (0, 6, 12, 16, 18). It is a
recommendation for the author, not an official rating."""

from app.content_notes.models import CATEGORIES, Category
from app.projects.models import Project

AGES = (0, 6, 12, 16, 18)

# Minimum age per category and level (index 0..3)
AGE_BY_LEVEL: dict[Category, tuple[int, int, int, int]] = {
    "violence": (0, 6, 12, 16),
    "sexual": (0, 12, 16, 18),
    "language": (0, 0, 12, 16),
    "substances": (0, 6, 12, 16),
    "self_harm": (0, 12, 16, 16),
    "abuse": (0, 12, 16, 18),
    "death": (0, 0, 6, 12),
    "horror": (0, 6, 12, 16),
    "discrimination": (0, 6, 12, 16),
}

# Youngest reader of the youth subgenres (app/genres/data/youth.*.yaml)
TARGET_AGE = {"children": 6, "middle_grade": 9, "young_adult": 13}

# Levels from which a category counts for the content notes page
NOTE_LEVEL = 2
# Level of explicit content (KDP's question about sexually explicit content)
EXPLICIT_LEVEL = 3


def clamp(level: int) -> int:
    return max(0, min(3, level))


def min_age(levels: dict[Category, int]) -> tuple[int, list[Category]]:
    """(recommended minimum age, categories that set it, highest first)."""
    ages = {c: AGE_BY_LEVEL[c][clamp(levels.get(c, 0))] for c in CATEGORIES}
    age = max(ages.values(), default=0)
    reasons = sorted(
        (c for c in CATEGORIES if ages[c] > 0), key=lambda c: (-ages[c], CATEGORIES.index(c))
    )
    return age, reasons


def target_age(project: Project) -> int | None:
    """Youngest target reader when the book is (or mixes in) children's or YA fiction."""
    settings = project.genre_settings
    candidates = []
    if project.genre == "youth" and settings.subgenre:
        candidates.append(settings.subgenre)
    if "youth" in (project.extra_genres or []):
        candidates.append(settings.extra_subgenres.get("youth", ""))
    ages = [TARGET_AGE[s] for s in candidates if s in TARGET_AGE]
    return min(ages) if ages else None
