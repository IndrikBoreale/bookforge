"""The dry run on screen, and the report of a finished or interrupted run."""

from collections import Counter
from statistics import fmean

from evals import basis, prices, runner
from evals.cases import Case
from evals.rundir import RunDir
from evals.runner import Item
from evals.scoring import INCOMPLETE, Criterion, percent, unseen
from evals.suites.base import Result, Suite
from evals.wire import NO_USAGE, Answer

ESTIMATE = (
    f"All amounts are estimates ({prices.EXPECTED_CHARS} characters per token, assumed answer"
    " lengths)."
)
_USAGE = ("input", "output", "cache_read", "cache_write_5m", "cache_write_1h")


def _arm(key: str) -> str:
    return key.split("/", 1)[0]


def dry_run(name: str, items: list[Item], limit: float) -> str:
    """Calls, tokens and expected cost per arm. Nothing was sent to get here."""
    arms = list(dict.fromkeys(_arm(i.key) for i in items))
    lines = [
        f"{name}: dry run, no call to Claude",
        "",
        f"{'arm':<28}{'calls':>6}{'input tokens':>14}{'output tokens':>15}{'expected':>10}",
    ]
    for arm in arms:
        own = [i for i in items if _arm(i.key) == arm]
        tokens = sum(prices.expected_input(i.params) for i in own)
        output = sum(min(i.output, i.params["max_tokens"]) for i in own)
        cost = sum(i.expected for i in own)
        lines.append(f"{arm:<28}{len(own):>6}{tokens:>14,}{output:>15,}{f'${cost:.2f}':>10}")
    total, most = sum(i.expected for i in items), sum(i.at_most for i in items)
    lines += ["", f"Expected in total: ${total:.2f}. Limit: ${limit:.2f}. {ESTIMATE}"]
    if items and items[0].batch:
        lines.append("Prices are those of the Batch API (half price).")
        parts = runner.parts_needed(items, limit)
        lines.append(
            f"Reserve for all requests: ${most:.2f}. It assumes that every answer fills its"
            " `max_tokens` and is not the expected bill. The limit is held against it, so the"
            + (f" run goes out in about {parts} batch(es)." if parts else " run would stop early.")
            + " A higher --limit-usd means fewer batches, not a higher cost."
        )
    elif items:
        reserve = max(i.at_most for i in items)
        lines.append(
            f"Reserve per request: up to ${reserve:.2f}, if the answer filled its `max_tokens`."
            " It is not the expected bill, but the run stops when less than that is left."
        )
    lines.append("Nothing was sent. Add --confirm to run it.")
    return "\n".join(lines)


def usage_table(answers: dict[str, Answer]) -> list[str]:
    lines = [
        "| Arm | Calls | Input | Output | Cache read | Write 5 min | Write 1 h | Stop reasons"
        " | Seconds per call | Cost |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for arm in dict.fromkeys(_arm(k) for k in answers):
        own = [a for k, a in answers.items() if _arm(k) == arm]
        total = {name: sum(a.usage[name] for a in own) for name in NO_USAGE}
        stops = Counter(a.stop_reason or a.error or a.status for a in own)
        seconds = [a.seconds for a in own if a.seconds is not None]
        cells = [
            arm,
            str(len(own)),
            *(f"{total[name]:,}" for name in _USAGE),
            ", ".join(f"{name} {n}" for name, n in stops.most_common()),
            f"{fmean(seconds):.0f}" if seconds else "batch",
            f"${sum(a.cost for a in own):.3f}",
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def other_models(answers: dict[str, Answer], items: list[Item]) -> list[str]:
    """Answers another model gave than the one asked for: they measure nothing."""
    asked = {i.key: i.params["model"] for i in items}
    return [
        f"- {key}: asked {asked[key]}, answered by {a.model}"
        for key, a in answers.items()
        if a.model and key in asked and not a.model.startswith(asked[key])
    ]


def criteria_table(criteria: list[Criterion]) -> list[str]:
    lines = ["| Arm | Pass mark | Measured | Result |", "|---|---|---|---|"]
    return lines + [f"| {c.arm} | {c.name} | {c.value} | **{c.state}** |" for c in criteria]


def qualify(criteria: list[Criterion], meta: dict) -> list[Criterion]:
    """The pass marks were fixed for the full set of built-in cases. On any other set they are
    only an indication."""
    if not meta.get("partial") and meta.get("cases_from", "repo") == "repo":
        return criteria
    return [Criterion(c.arm, c.name, c.value, f"decides nothing ({c.state})") for c in criteria]


def markdown(
    run: RunDir,
    suite: Suite,
    criteria: list[Criterion],
    result: Result,
    items: list[Item],
    cases: list[Case],
) -> str:
    """`criteria` as they are shown, see `qualify`."""
    missing = run.missing([i.key for i in items])
    lines = [
        f"# {suite.name}: {suite.title}",
        "",
        f"Run {run.meta['id']}, {len(items) - len(missing)} of {len(items)} answers, about"
        f" ${run.spent():.2f} by the usage values of the API.",
        "",
    ]
    if notes := basis.changes(run.meta.get("basis"), basis.of(suite, cases)):
        lines += [*(f"**{n}** The figures below follow the present ones." for n in notes), ""]
    lines += [line for notice in result.notices for line in (f"**{notice}**", "")]
    lines += [
        *criteria_table(criteria),
        "",
        f"With {len(cases)} cases a problem in up to {percent(unseen(len(cases)))} of all chapters"
        " could go unseen even if every case agrees. Close results need a look, not a decision.",
        "",
    ]
    if run.meta.get("partial"):
        lines += ["Only some of the cases ran (--only): this decides nothing.", ""]
    if run.meta.get("cases_from", "repo") != "repo":
        lines += ["With your own cases: the pass marks were fixed for the built-in ones.", ""]
    if missing:
        lines += [f"**{INCOMPLETE}**: {len(missing)} answers are missing, see `resume`.", ""]
    if strangers := other_models(run.answers, items):
        lines += ["## Answered by another model", "", *strangers, ""]
    lines += ["## Usage", "", *usage_table(run.answers), "", "## Details", "", *result.details]
    return "\n".join(lines) + "\n"
