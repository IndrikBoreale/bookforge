"""An optional second opinion on a blind comparison, by Claude. It never decides anything.

Every pair is judged in both orders, because a judge tends to favour a position. Only a
preference that survives the swap counts. The result goes into a file of its own.
"""

import json
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel

from app.llm import client as llm
from app.llm.schema import strict_schema
from app.llm.typed import lenient
from evals import blind
from evals.arms import OPUS_55, Arm
from evals.cases import Case
from evals.rundir import RunDir
from evals.runner import Item
from evals.suites.blind_base import BlindSuite, Sheet, Texts
from evals.wire import OK

TEXTS = yaml.safe_load((Path(__file__).parent / "texts.yaml").read_text("utf-8"))
ARM = Arm(OPUS_55, "low", output=900)
LIMIT_USD = 4.0
MAX_TOKENS = 4000
FILE = "judge.md"


class Verdict(BaseModel):
    better: Literal["1", "2", "equal"]
    errors_1: list[str]
    errors_2: list[str]
    reason: str


def _task(sheet: Sheet) -> str:
    parts = [f"### {heading}\n\n{text}" for heading, text in sheet.task if text]
    if sheet.before:
        parts.append(f"### Text davor\n\n{sheet.before}")
    if sheet.after:
        parts.append(f"### Text danach\n\n{sheet.after}")
    return "\n\n".join(parts)


def items(folder: Path, suite: BlindSuite, cases: list[Case], texts: Texts) -> list[Item]:
    """Two requests per pair: `judge/<pair>/today-first` and `.../candidate-first`."""
    by_id = {c.id: c for c in cases}
    found = []
    for pair in blind.read_key(folder):
        old = texts.found[(suite.arms[0].name, pair.case)]
        new = texts.found[(pair.candidate, pair.case)]
        task = _task(suite.sheet(by_id[pair.case]))
        for order, first, second in (("today-first", old, new), ("candidate-first", new, old)):
            key = f"judge/{pair.id}/{order}"
            request = llm.batch_request(
                key,
                system=TEXTS["judge_system"],
                prompt=TEXTS["judge_task"].format(task=task, first=first, second=second),
                model=ARM.model,
                max_tokens=MAX_TOKENS,
                effort="low",
                schema=strict_schema(Verdict),
            )
            found.append(Item(key, request["params"], ARM.output, batch=True))
    return found


def _verdict(run: RunDir, key: str) -> Verdict | None:
    answer = run.answers.get(key)
    if answer is None or answer.status != OK:
        return None
    try:
        return lenient(json.loads(answer.text), Verdict)
    except ValueError:
        return None


def opinion(today_first: Verdict, candidate_first: Verdict) -> str:
    """The candidate against today's version; "undecided" if the order made the difference."""
    a = {"1": "worse", "2": "better", "equal": "equal"}[today_first.better]
    b = {"1": "better", "2": "worse", "equal": "equal"}[candidate_first.better]
    return a if a == b else "undecided"


def report(run: RunDir, folder: Path) -> str:
    """Markdown of all opinions, per candidate."""
    names = ("better", "equal", "worse", "undecided", "no answer")
    table: dict[str, dict[str, int]] = {}
    errors: list[str] = []
    for pair in blind.read_key(folder):
        row = table.setdefault(pair.candidate, dict.fromkeys(names, 0))
        first = _verdict(run, f"judge/{pair.id}/today-first")
        second = _verdict(run, f"judge/{pair.id}/candidate-first")
        if first is None or second is None:
            row["no answer"] += 1
            continue
        row[opinion(first, second)] += 1
        found = [*first.errors_2, *second.errors_1]
        errors += [f"- {pair.candidate}, pair {pair.id} ({pair.case}): {e}" for e in found]
    lines = [
        "# Claude's opinion (extra information, decides nothing)",
        "",
        "Read it after your own ratings. `undecided`: the opinion changed with the order.",
        "",
        "| Candidate | " + " | ".join(names) + " |",
        "|---" * (len(names) + 1) + "|",
        *(f"| {c} | " + " | ".join(str(row[n]) for n in names) + " |" for c, row in table.items()),
    ]
    if errors:
        lines += ["", "## Errors it named in a candidate's text (check them yourself)", "", *errors]
    return "\n".join(lines) + "\n"
