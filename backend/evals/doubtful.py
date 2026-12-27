"""Questions the owner decides: `doubtful.yaml` in the folder of a run.

They do not say which model an answer came from. `score` and `report` apply what the owner wrote.
A question is known by its case with all that is expected there, by what was expected and by what
Claude said. So an answer never carries over to another text or to a changed expectation. Answers
to questions that are not asked at the moment are kept, in case they come back.
"""

import hashlib
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import yaml

from evals.graders.matching import Grade

FILE = "doubtful.yaml"
YES, NO = "yes", "no"
RESTING = "not_asked_now"
_HEAD = """\
# What the graders could not decide. For each question: does Claude's answer (`said`) mean what was
# expected in this case? Write yes or no after `answer:`, then run
#   uv run python -m evals score <this folder>
# Open ones stay doubtful. Your answers are kept when the file is written again.
"""


@dataclass(frozen=True)
class Question:
    case: str
    expected: str  # its id in the case file
    meaning: str  # the same in words
    said: str
    scope: str = ""  # what else has to be the same for an answer to hold: the case, the whole text

    @property
    def id(self) -> str:
        text = "\n".join((self.scope, self.case, self.expected, self.said))
        return hashlib.sha256(text.encode()).hexdigest()[:10]


def _answer(value: Any) -> str:
    """YAML reads a bare yes or no as a boolean. Anything else is handed on as it is."""
    if isinstance(value, bool):
        return YES if value else NO
    if isinstance(value, list):
        value = ", ".join(str(v) for v in value)
    text = str(value if value is not None else "").strip()
    return {"yes": YES, "ja": YES, "no": NO, "nein": NO}.get(text.casefold(), text)


def _rows(folder: Path) -> dict[str, dict[str, Any]]:
    path = folder / FILE
    if not path.exists():
        return {}
    rows = yaml.safe_load(path.read_text("utf-8")) or {}
    return {str(key): row or {} for key, row in rows.items()}


def read(folder: Path) -> dict[str, str]:
    return {key: _answer(row.get("answer")) for key, row in _rows(folder).items()}


def _block(key: str, row: dict[str, Any]) -> str:
    text = yaml.safe_dump({key: row}, allow_unicode=True, sort_keys=False, width=96)
    return text.replace("answer: null", "answer:")


def write(folder: Path, questions: list[Question], head: str = "") -> None:
    """Writes the questions with the answers given so far. `head`: more lines for the top."""
    before = _rows(folder)
    unique = {q.id: q for q in sorted(questions, key=lambda q: (q.case, q.said, q.expected))}
    if not unique and not before:
        return
    blocks = [
        _block(
            key,
            {
                "case": q.case,
                "expected": q.meaning,
                "said": q.said,
                "answer": _answer(before.get(key, {}).get("answer")) or None,
            },
        )
        for key, q in unique.items()
    ]
    blocks += [
        _block(key, {**row, "answer": _answer(row["answer"]), RESTING: True})
        for key, row in before.items()
        if key not in unique and _answer(row.get("answer"))
    ]
    text = _HEAD + head + "\n" + "\n".join(blocks)
    (folder / FILE).write_text(text, "utf-8", newline="\n")


def apply(
    grade: Grade, questions: dict[tuple[str, str], Question], answers: dict[str, str], reports: bool
) -> Grade:
    """Yes: found. No: it was not meant, and if `reports` (Claude reported something that has
    to be right) and nothing else fits, it is a false alarm. `questions`: by doubtful pair."""
    given = {pair: answers.get(questions[pair].id, "") for pair in grade.doubtful}
    decided = {pair: answer if answer in (YES, NO) else "" for pair, answer in given.items()}
    yes = {expected for (expected, _said), answer in decided.items() if answer == YES}
    kept = [pair for pair, answer in decided.items() if not answer and pair[0] not in yes]
    fitting = {said for (_e, said), answer in decided.items() if answer != NO}
    refused = {said for _e, said in grade.doubtful} - fitting if reports else set()
    return replace(
        grade,
        found=[*grade.found, *(m for m in grade.missed if m in yes)],
        missed=[m for m in grade.missed if m not in yes],
        false_alarms=[*grade.false_alarms, *sorted(refused)],
        doubtful=kept,
        critical_missed=[m for m in grade.critical_missed if m not in yes],
        open=len(kept),
        decided=[f"{answer}: {e} ← {said}" for (e, said), answer in decided.items() if answer],
    )
