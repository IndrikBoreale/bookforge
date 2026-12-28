"""Says whether a PR needs an independent review before it is merged (multi-pr skill, section 5).

The paths are the least that always counts; CLAUDE.md names areas no path can tell, such as an
approval or a paid Claude call in a feature of its own. Used by .github/workflows/review-gate.yml
(sets the commit status "Review") and by scripts/check.py (prints a hint).

Usage: python scripts/review_gate.py --labels=release:minor,reviewed < changed-files.txt
Prints "<state>: <description>", state success or pending. Standard library only.
"""

import argparse
import re
import sys
from collections.abc import Iterable

REVIEWED = "reviewed"
FEATURES = {"release:major", "release:minor"}

# With every release label.
ALWAYS = (
    (r"backend/app/migrations/.+/.+\.py", "migration"),
    (r"scripts/release[^/]*\.py|\.github/workflows/release[^/]*\.yml", "release flow"),
    (r"scripts/review_gate\.py|\.github/workflows/review-gate\.yml", "review gate"),
)
# Not with release:none, which only moves code here.
BEHAVIOUR = (
    (r"backend/app/backup/.+|backend/app/api/backup\.py", "backup and restore"),
    (
        r"backend/app/(story_data|hooks)\.py|backend/app/series/removal\.py"
        r"|backend/app/variants/(discard|reset|restore)\.py|backend/app/projects/store\.py",
        "deleting and restoring",
    ),
    (
        r"backend/app/(chapters/store|generation/approval|api/chapters)\.py"
        r"|frontend/src/components/ChapterApproval\.tsx",
        "chapter texts and approval",
    ),
    (r"backend/app/config\.py", "settings and keys"),
    (
        r"backend/app/llm/.+|backend/app/(.+/)?(\w+_)?batch(_\w+)?\.py"
        r"|backend/app/(autofix/queue|beta_readers/jobs|finetune/dataset)\.py",
        "paid Claude calls",
    ),
    (
        r"frontend/src/use(Edits|EditForm|Loss|OpenForms|SavedOnBlur|UnsavedInput)\.tsx?"
        r"|frontend/src/components/useChapter(Draft|Actions)\.ts"
        r"|frontend/src/components/ui/(LeaveGuard|InputScope|UnsavedInputGuard)\.tsx",
        "unsaved input",
    ),
)


def reasons(files: Iterable[str], labels: Iterable[str]) -> list[str]:
    """Why a PR with these changed files and labels needs a review; empty if it needs none."""
    files, labels = list(files), set(labels)
    rules = ALWAYS if "release:none" in labels else ALWAYS + BEHAVIOUR
    found = ["new feature"] if labels & FEATURES else []
    return found + [why for path, why in rules if any(re.fullmatch(path, f) for f in files)]


def needs_review(files: Iterable[str], labels: Iterable[str]) -> bool:
    return bool(reasons(files, labels))


def status(files: Iterable[str], labels: Iterable[str]) -> tuple[str, str]:
    """State and description of the commit status. Never "failure": red would wake Auto-fix.
    A missing release label is no reason to wait: "Release label" blocks the merge until it is
    there, and the one a workflow sets starts no new run that could turn this status green."""
    labels = set(labels)
    if REVIEWED in labels:
        return "success", "Independent review done"
    if why := reasons(files, labels):
        return "pending", f"Review, then label '{REVIEWED}': {', '.join(why)}"[:140]
    return "success", "No label or path asks for a review"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--labels", default="", help="labels of the PR, separated by commas")
    args = parser.parse_args()
    files = [line.strip() for line in sys.stdin if line.strip()]
    print("{}: {}".format(*status(files, filter(None, args.labels.split(",")))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
