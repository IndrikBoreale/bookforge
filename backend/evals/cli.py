"""Commands of the quality comparison: `uv run python -m evals <command>`.

App modules are imported inside the commands, after the workspace has been set up.
"""

import argparse
import sys
import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING, Any

from evals.workspace import NoKey, UnsafeDataFolder, Workspace, open_workspace

if TYPE_CHECKING:
    from evals.cases import Case
    from evals.rundir import RunDir
    from evals.runner import Item
    from evals.suites.base import Suite


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m evals", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="suites, arms, pass marks and dollar limits")

    def paid(name: str, text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=text)
        command.add_argument("--confirm", action="store_true", help="call Claude and pay for it")
        command.add_argument("--limit-usd", type=float, help="stop before this estimated cost")
        return command

    run = paid("run", "run a suite; without --confirm only show what it would cost")
    run.add_argument("suite")
    run.add_argument("--only", nargs="+", default=[], help="beginnings of case names")
    run.add_argument("--cases", choices=["repo", "own", "all"], default="repo")
    resume = paid("resume", "go on with an interrupted run, nothing is paid twice")
    resume.add_argument("folder", type=Path)
    resume.add_argument("--batch-id", help="the last batch, if its ID got lost ('none': no batch)")
    judge = paid("judge", "Claude's opinion on a blind comparison, extra information only")
    judge.add_argument("folder", type=Path)
    for name, text in (
        ("report", "grade the stored answers again, without a call"),
        ("blind", "open the page of a blind comparison"),
        ("score", "resolve the key and apply the pass marks to your ratings"),
    ):
        commands.add_parser(name, help=text).add_argument("folder", type=Path)
    return parser


def _list() -> int:
    from evals.suites import SUITES

    for suite in SUITES.values():
        way = "Batch API" if suite.batch else "direct calls"
        print(f"{suite.name} (stage {suite.stage}, {way}, limit ${suite.limit_usd:.2f})")
        print(f"  {suite.title}; {suite.runs} run(s)")
        print(f"  arms: {', '.join(a.name for a in suite.arms)} (first one: today)")
        for mark in suite.pass_marks:
            print(f"  pass: {mark}")
    return 0


def _cases(suite: "Suite", meta: dict[str, Any], work: Workspace) -> "list[Case]":
    from evals import cases

    found = cases.load(suite.section, meta["cases_from"], work.own_cases)
    return cases.pick(found, meta["only"])


def _send(run: "RunDir", items: "list[Item]", limit: float) -> None:
    from evals import runner

    send = runner.run_batches if items[0].batch else runner.run_direct
    send(run, items, limit, runner.real_client(), print)


def _finish(run: "RunDir", suite: "Suite", cases: "list[Case]", items: "list[Item]") -> None:
    from evals import report

    result = suite.evaluate(run, cases)
    text = report.markdown(run, suite, result.criteria, result.details, items)
    (run.path / "report.md").write_text(text, "utf-8", newline="\n")
    run.write_json(run.path / "criteria.json", [vars(c) for c in result.criteria])
    print("\n" + "\n".join(report.criteria_table(result.criteria)))
    print(f"\nReport: {run.path / 'report.md'}")


def _go(run: "RunDir", items: "list[Item]", limit: float) -> int:
    """Sends what is missing; a stop still leaves a report of what is there."""
    from evals.runner import LimitReached, RunStopped

    try:
        _send(run, items, limit)
    except (LimitReached, RunStopped) as exc:
        print(f"\n{exc}\nFolder: {run.path}")
        return 1
    except KeyboardInterrupt:
        print(f"\nInterrupted. Go on with: python -m evals resume {run.path} --confirm")
        return 1
    return 0


def _run(args: argparse.Namespace) -> int:
    with open_workspace(paid=args.confirm) as work:
        from evals import report
        from evals.rundir import RunDir, fingerprint
        from evals.suites import SUITES

        suite = SUITES.get(args.suite)
        if suite is None:
            print(f"No suite {args.suite!r}. There are: {', '.join(SUITES)}")
            return 2
        limit = suite.limit_usd if args.limit_usd is None else args.limit_usd
        meta = {"cases_from": args.cases, "only": args.only, "partial": bool(args.only)}
        cases = _cases(suite, meta, work)
        if not cases:
            print("No such cases.")
            return 2
        if not args.confirm:
            print(report.dry_run(suite.name, suite.items(cases, "dry-run"), limit))
            return 0
        run = RunDir.create(work.results, suite.name, meta)
        items = suite.items(cases, run.meta["id"])
        run.meta["prompts"] = {i.key: fingerprint(i.params) for i in items}
        run.write_json(run.path / "run.json", run.meta)
        print(f"Results: {run.path}\nLimit: ${limit:.2f} (estimated)")
        code = _go(run, items, limit)
    # A fresh workspace: the answers are read by an app that has seen none of the requests
    _report(run.path)
    return code


def _open(folder: Path, work: Workspace) -> "tuple[RunDir, Suite, list[Case], list[Item]]":
    from evals.rundir import RunDir
    from evals.suites import SUITES

    run = RunDir(folder)
    suite = SUITES[run.meta["suite"]]
    cases = _cases(suite, run.meta, work)
    return run, suite, cases, suite.items(cases, run.meta["id"])


def _changed(run: "RunDir", items: "list[Item]") -> bool:
    from evals.rundir import fingerprint

    return run.meta.get("prompts") != {i.key: fingerprint(i.params) for i in items}


def _resume(args: argparse.Namespace) -> int:
    with open_workspace(paid=args.confirm) as work:
        from evals import report, runner

        run, suite, _cases_, items = _open(args.folder, work)
        if _changed(run, items):
            print("Prompts, cases or arms changed since this run began: start a new run.")
            return 2
        limit = suite.limit_usd if args.limit_usd is None else args.limit_usd
        if not args.confirm:
            missing = set(run.missing([i.key for i in items]))
            left = [i for i in items if i.key in missing]
            print(f"Spent so far: about ${run.spent():.2f}. Still to send:\n")
            print(report.dry_run(suite.name, left, limit - run.spent()))
            return 0
        if args.batch_id:
            runner.adopt(run, args.batch_id)
        code = _go(run, items, limit)
    _report(args.folder)
    return code


def _report(folder: Path) -> int:
    with open_workspace() as work:
        run, suite, _unused, items = _open(folder, work)
    if _changed(run, items):
        print("Note: prompts, cases or arms changed since this run was made.")
    with open_workspace() as work:
        _finish(run, suite, _cases(suite, run.meta, work), items)
    return 0


def _blind(folder: Path) -> int:
    from evals import blind

    page = folder / blind.PAGE
    if not page.exists():
        print("This run has no blind comparison (yet).")
        return 2
    webbrowser.open(page.resolve().as_uri())
    print(f"Page: {page}\nYour ratings go into: {folder / blind.RATINGS}")
    return 0


def _score(folder: Path) -> int:
    with open_workspace():
        from evals import blind, report
        from evals.rundir import RunDir
        from evals.suites import SUITES

        if not (folder / blind.KEY).exists():
            print("This run has no blind comparison (yet).")
            return 2
        suite: Any = SUITES[RunDir(folder).meta["suite"]]
        lines = report.criteria_table(blind.score(folder, suite))
        for t in blind.tally(folder):
            lines += [f"\nErrors in today's text, {t.candidate}: {e}" for e in t.today_errors]
        (folder / "score.md").write_text("\n".join(lines) + "\n", "utf-8", newline="\n")
        print("\n".join(lines))
    return 0


def _judge(args: argparse.Namespace) -> int:
    from evals import blind

    if not (args.folder / blind.KEY).exists():
        print("This run has no blind comparison (yet).")
        return 2
    with open_workspace() as work:
        _run_, suite, cases, _items = _open(args.folder, work)
    with open_workspace(paid=args.confirm):
        from evals import judge, report
        from evals.rundir import RunDir

        blind_suite: Any = suite
        texts = blind_suite.texts(RunDir(args.folder), cases)
        items = judge.items(args.folder, blind_suite, cases, texts)
        limit = judge.LIMIT_USD if args.limit_usd is None else args.limit_usd
        if not args.confirm:
            print(report.dry_run("judge", items, limit))
            return 0
        folder = args.folder / "judge"
        if not folder.exists():
            folder.mkdir()
            RunDir.write_json(folder / "run.json", {"id": f"{_run_.meta['id']}-j"})
        run = RunDir(folder)
        code = _go(run, items, limit)
        (args.folder / judge.FILE).write_text(judge.report(run, args.folder), "utf-8")
        print(f"Claude's opinion: {args.folder / judge.FILE} (rate first, then read)")
        return code


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = _parser().parse_args(argv)
    try:
        if args.command == "list":
            with open_workspace():
                return _list()
        if args.command == "run":
            return _run(args)
        if args.command == "resume":
            return _resume(args)
        if args.command == "judge":
            return _judge(args)
        return {"report": _report, "blind": _blind, "score": _score}[args.command](args.folder)
    except (NoKey, UnsafeDataFolder) as exc:
        print(exc)
        return 2
