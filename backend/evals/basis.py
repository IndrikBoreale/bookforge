"""What a result rests on besides the prompts: the cases with their expected results, the
graders and the pass marks. Kept with a run as hashes, so that a later change shows up."""

import hashlib
import inspect
from pathlib import Path
from typing import Any

from evals import scoring
from evals.cases import Case


def _hash(*texts: str) -> str:
    return hashlib.sha256("\n".join(texts).encode()).hexdigest()[:16]


def case_hash(case: Case) -> str:
    """The text and everything that is expected of it."""
    return _hash(case.book.model_dump_json(), case.text)


def _marks(suite: object) -> str:
    """The code that turns answers into verdicts. Any edit there counts, also one that changes
    no result: better one note too many."""
    files = [
        Path(inspect.getfile(type(suite))),
        Path(scoring.__file__),
        *sorted((Path(__file__).parent / "graders").glob("*.py")),
        *sorted((Path(__file__).parent / "suites").glob("*base.py")),
    ]
    return _hash(*(f.read_text("utf-8") for f in files))


def of(suite: object, cases: list[Case]) -> dict[str, Any]:
    return {
        "cases": {c.id: case_hash(c) for c in cases},
        "marks": _marks(suite),
    }


def changes(before: dict[str, Any] | None, now: dict[str, Any]) -> list[str]:
    """What is not as it was when the run began, as sentences for the report."""
    if before is None:
        return ["This run does not say which cases and pass marks it began with."]
    old, new = before["cases"], now["cases"]
    changed = sorted(c for c in old | new if old.get(c) != new.get(c))
    found = []
    if changed:
        found.append(f"Changed since this run began: the cases {', '.join(changed)}.")
    if before["marks"] != now["marks"]:
        found.append("Changed since this run began: graders or pass marks.")
    return found
