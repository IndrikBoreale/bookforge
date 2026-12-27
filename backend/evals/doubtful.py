"""Doubtful matches the owner decides: `doubtful.yaml` in the folder of a run.

Every question comes up once, however many runs and arms gave the same answer, and does not say
which model it was. `score` and `report` apply the answers; open questions stay doubtful.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from evals.graders.matching import Grade

FILE = "doubtful.yaml"
YES, NO = "yes", "no"
_HEAD = """\
# Matches the graders could not decide. For each one: does Claude's answer (`said`) mean what was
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

    @property
    def id(self) -> str:
        return question_id(self.case, self.expected, self.said)


def question_id(case: str, expected: str, said: str) -> str:
    return hashlib.sha256(f"{case}\n{expected}\n{said}".encode()).hexdigest()[:10]


def _answer(value: Any) -> str:
    """YAML reads a bare yes or no as a boolean."""
    if isinstance(value, bool):
        return YES if value else NO
    text = str(value or "").strip().casefold()
    return {"yes": YES, "ja": YES, "no": NO, "nein": NO}.get(text, "")


def read(folder: Path) -> dict[str, str]:
    path = folder / FILE
    if not path.exists():
        return {}
    rows = yaml.safe_load(path.read_text("utf-8")) or {}
    return {str(key): _answer((row or {}).get("answer")) for key, row in rows.items()}


def write(folder: Path, questions: list[Question]) -> int:
    """Writes the questions with the answers given so far; returns how many are open."""
    answers = read(folder)
    unique = {q.id: q for q in sorted(questions, key=lambda q: (q.case, q.expected, q.said))}
    if not unique and not answers:
        return 0
    blocks = [
        yaml.safe_dump(
            {
                key: {
                    "case": q.case,
                    "expected": q.meaning,
                    "said": q.said,
                    "answer": answers.get(key) or None,
                }
            },
            allow_unicode=True,
            sort_keys=False,
            width=96,
        ).replace("answer: null", "answer:")
        for key, q in unique.items()
    ]
    (folder / FILE).write_text(_HEAD + "\n" + "\n".join(blocks), "utf-8", newline="\n")
    return sum(1 for key in unique if not answers.get(key))


def apply(grade: Grade, case: str, answers: dict[str, str], reports: bool) -> Grade:
    """Yes: found. No: it was not meant, and if `reports` (Claude reported something that has
    to be right) and nothing else fits, it is a false alarm."""
    decided = {pair: answers.get(question_id(case, *pair), "") for pair in grade.doubtful}
    if not any(decided.values()):
        return grade
    yes = {expected for (expected, _said), answer in decided.items() if answer == YES}
    kept = [pair for pair, answer in decided.items() if not answer and pair[0] not in yes]
    fitting = {said for (_e, said), answer in decided.items() if answer == YES}
    fitting |= {said for (_e, said), answer in decided.items() if not answer}
    refused = {said for _e, said in grade.doubtful} - fitting if reports else set()
    return Grade(
        found=[*grade.found, *(m for m in grade.missed if m in yes)],
        missed=[m for m in grade.missed if m not in yes],
        false_alarms=[*grade.false_alarms, *sorted(refused)],
        doubtful=kept,
        critical_missed=[m for m in grade.critical_missed if m not in yes],
        notes=grade.notes,
        parts=grade.parts,
    )
