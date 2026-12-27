"""The blind comparison: a page to read, a file to rate in, and a key nobody should open.

Every pair is today's version and one candidate in random order. Today's version of a case
comes up once per candidate, so the pairs are laid out in rounds: each round has every case
once, which keeps the repeats of a case as far apart as possible.
"""

import html
import json
import random
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from evals.cases import Case
from evals.graders.matching import Grade
from evals.rundir import RunDir
from evals.scoring import (
    FAIL,
    INCOMPLETE,
    PASS,
    TOO_MANY_LEFT_OUT,
    ArmStats,
    Criterion,
    Graded,
    Mark,
    judge,
    percent,
)

if TYPE_CHECKING:
    from evals.suites.blind_base import BlindSuite, Sheet, Texts

PAGE, KEY, RATINGS = "blind.html", "key.json", "ratings.yaml"
VALUES = {"better", "equal", "worse"}
FLIPPED = {"better": "worse", "worse": "better", "equal": "equal"}
_HEAD = """\
# Your ratings. Read blind.html, then fill in one block per pair:
#   text_2_is: better, equal or worse (compared with text 1)
#   error_in_1, error_in_2: leave empty, or name the factual, name or joining error
# Then run: uv run python -m evals score <this folder>
"""
_STYLE = """
body { font: 17px/1.55 Georgia, serif; max-width: 1200px; margin: 2rem auto; padding: 0 1rem;
  color: #222; background: #fff }
h1, h2, h3, summary { font-family: system-ui, sans-serif }
section { border-top: 2px solid #999; margin-top: 3rem }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 2rem }
.around { color: #666 }
@media (max-width: 800px) { .pair { grid-template-columns: 1fr } }
"""


@dataclass(frozen=True)
class Pair:
    id: str
    case: str
    candidate: str
    candidate_is: int  # 1 or 2


def make_pairs(cases: list[str], candidates: list[str], rng: random.Random) -> list[Pair]:
    """Each candidate meets today's version once per case; the sides are balanced."""
    sides = {}
    for candidate in candidates:
        half = [1 + i % 2 for i in range(len(cases))]
        rng.shuffle(half)
        sides[candidate] = dict(zip(cases, half, strict=True))
    offset = {case: rng.randrange(len(candidates)) for case in cases}
    pairs = []
    for number in range(len(candidates)):
        order = list(cases)
        rng.shuffle(order)
        for case in order:
            candidate = candidates[(offset[case] + number) % len(candidates)]
            pairs.append(Pair(f"{len(pairs) + 1:02}", case, candidate, sides[candidate][case]))
    return pairs


# --- Writing ---------------------------------------------------------------------------


def _paragraphs(text: str, css: str = "") -> str:
    kind = f' class="{css}"' if css else ""
    blocks = [b for b in text.split("\n\n") if b.strip()]
    return "\n".join(f"<p{kind}>{html.escape(b).replace(chr(10), '<br>')}</p>" for b in blocks)


def _column(number: int, sheet: "Sheet", text: str) -> str:
    return (
        f"<div><h3>Text {number}</h3>{_paragraphs(sheet.before, 'around')}"
        f"{_paragraphs(text)}{_paragraphs(sheet.after, 'around')}</div>"
    )


def _section(pair: Pair, sheet: "Sheet", first: str, second: str) -> str:
    task = "".join(f"<h3>{html.escape(h)}</h3>{_paragraphs(t)}" for h, t in sheet.task if t)
    return (
        f'<section id="p{pair.id}"><h2>Pair {pair.id}</h2>'
        f"<details><summary>What was asked</summary>{task}</details>"
        f'<div class="pair">{_column(1, sheet, first)}{_column(2, sheet, second)}</div></section>'
    )


def _page(body: str) -> str:
    return (
        '<!DOCTYPE html>\n<html lang="de"><head><meta charset="utf-8">'
        f"<title>Blind comparison</title><style>{_STYLE}</style></head><body>"
        "<h1>Blind comparison</h1><p>Which text would you rather have in your book? Write your"
        f" ratings into <code>{RATINGS}</code> next to this page. Grey text is the unchanged"
        " chapter around a passage: check that the new text joins it. A case comes up again in"
        " a later round, so rate the rounds on different days if you can.</p>"
        f"{body}</body></html>\n"
    )


def _filled_gap(folder: Path, suite: "BlindSuite", texts: "Texts") -> bool:
    """`resume` brought a text of today's version that was missing, and nothing is rated yet."""
    today = suite.arms[0].name
    gone = json.loads((folder / KEY).read_text("utf-8"))["no_today"]
    if not any((today, case) in texts.found for case in gone):
        return False
    ratings = yaml.safe_load((folder / RATINGS).read_text("utf-8")) or {}
    return not any(value for row in ratings.values() for value in (row or {}).values())


def write(run: RunDir, suite: "BlindSuite", cases: list[Case], texts: "Texts") -> list[Pair]:
    """Page, key and an empty rating file. Existing ones stay: they may hold ratings."""
    if (run.path / KEY).exists() and not _filled_gap(run.path, suite, texts):
        return read_key(run.path)
    today, *candidates = (a.name for a in suite.arms)
    pairs = make_pairs([c.id for c in cases], candidates, random.SystemRandom())
    sheets = {c.id: suite.sheet(c) for c in cases}
    body, shown = [], []
    no_answer: list[tuple[str, str]] = []
    # Without today's text there is nothing to compare with, which is not the candidate's fault
    no_today = [c.id for c in cases if (today, c.id) not in texts.found]
    for pair in pairs:
        old = texts.found.get((today, pair.case))
        new = texts.found.get((pair.candidate, pair.case))
        if old is None or new is None:
            if new is None:
                no_answer.append((pair.candidate, pair.case))
            continue
        first, second = (new, old) if pair.candidate_is == 1 else (old, new)
        body.append(_section(pair, sheets[pair.case], first, second))
        shown.append(pair)
    (run.path / PAGE).write_text(_page("\n".join(body)), "utf-8", newline="\n")
    blocks = [f'"{p.id}":\n  text_2_is:\n  error_in_1:\n  error_in_2:\n' for p in shown]
    (run.path / RATINGS).write_text(_HEAD + "\n" + "\n".join(blocks), "utf-8", newline="\n")
    key = {
        "cases": [c.id for c in cases],
        "pairs": [vars(p) for p in shown],
        "no_today": no_today,
        "no_answer": no_answer,
    }
    RunDir.write_json(run.path / KEY, key)
    return shown


# --- Scoring ---------------------------------------------------------------------------


def read_key(folder: Path) -> list[Pair]:
    return [Pair(**p) for p in json.loads((folder / KEY).read_text("utf-8"))["pairs"]]


def _error(value: Any) -> str:
    """The text of an error box; "no", "-" and an empty box mean there is none."""
    if value in (None, False) or str(value).strip().casefold() in ("", "-", "no", "none", "nein"):
        return ""
    return "marked" if value is True else str(value).strip()


@dataclass
class Tally:
    """What the owner thinks of a candidate, with the key resolved."""

    candidate: str
    ratings: dict[str, str]  # case -> better, equal or worse
    errors: list[str]
    today_errors: list[str]
    unrated: list[str]


def tally(folder: Path) -> list[Tally]:
    ratings = yaml.safe_load((folder / RATINGS).read_text("utf-8")) or {}
    found: dict[str, Tally] = {}
    for pair in read_key(folder):
        t = found.setdefault(pair.candidate, Tally(pair.candidate, {}, [], [], []))
        row = ratings.get(pair.id) or {}
        value = str(row.get("text_2_is") or "").strip().casefold()
        if value not in VALUES:
            t.unrated.append(pair.id)
            continue
        t.ratings[pair.case] = value if pair.candidate_is == 2 else FLIPPED[value]
        for side in (1, 2):
            if error := _error(row.get(f"error_in_{side}")):
                target = t.errors if side == pair.candidate_is else t.today_errors
                target.append(f"pair {pair.id} ({pair.case}): {error}")
    return [found[name] for name in sorted(found)]


def _share(t: Tally, mark: str, cases: list[str], least: float) -> Criterion:
    """The plain count decides, as in the spec. The interval over the cases is only shown."""
    good = {case for case, value in t.ratings.items() if value != "worse"}
    split = ", ".join(
        f"{sum(1 for v in t.ratings.values() if v == name)} {name}"
        for name in ("better", "equal", "worse")
    )
    shown = f"{len(good)} of {len(cases)} ({split})"
    stats = ArmStats(t.candidate, rows=[Graded(c, 1, Grade()) for c in cases])
    share = Mark(
        mark,
        lambda _c: shown,
        lambda _k, c: sum(x in good for x in c) / len(c),
        least,
        True,
        percent,
        plain=True,
    )
    return judge(share, stats, stats, cases)


def score(folder: Path, suite: "BlindSuite") -> list[Criterion]:
    key = json.loads((folder / KEY).read_text("utf-8"))
    by_name = {t.candidate: t for t in tally(folder)}
    gone = key["no_today"]
    cases = [c for c in key["cases"] if c not in gone]
    left_out = f"; without {', '.join(gone)}: no text of today's version" if gone else ""
    result = []
    for arm in suite.arms[1:]:
        t = by_name.get(arm.name) or Tally(arm.name, {}, [], [], [])
        gap = ""
        if t.unrated:
            gap = f"not rated yet: {', '.join(t.unrated)}"
        elif len(gone) >= TOO_MANY_LEFT_OUT:
            gap = f"no text of today's version: {', '.join(gone)}"
        if gap:
            result += [Criterion(arm.name, m, gap, INCOMPLETE) for m in suite.pass_marks]
            continue
        share = _share(t, suite.pass_marks[0], cases, suite.min_share)
        result.append(replace(share, value=share.value + left_out))
        errors = "; ".join(t.errors)
        state = FAIL if errors else PASS
        result.append(Criterion(arm.name, suite.pass_marks[1], errors or "none", state))
    return result
