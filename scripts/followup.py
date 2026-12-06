"""Files one follow-up of a PR in a single call (follow-ups skill): duplicate search, TD number
for owner checks, issue creation, number re-check and the line in the PR's Follow-ups section.

Usage:
  python scripts/followup.py --pr 123 --kind owner-check --title "Import a real book" \\
      --body-file <file> [--search "import real book"] [--force]
--kind: owner-check (gets TD-nnn), bug or tech-debt. With --search, existing matches stop the
script (exit 3) unless --force. Needs only the standard library and the gh CLI.
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile

TD = re.compile(r"^TD-(\d+)")


def gh(*args: str) -> str:
    done = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        sys.exit(f"gh {' '.join(args[:2])} failed: {done.stderr.strip()}")
    return done.stdout


def td_numbers() -> list[tuple[int, int]]:
    """(TD number, issue number) of every owner check."""
    raw = gh("issue", "list", "--label", "owner-check", "--state", "all", "--limit", "1000",
             "--json", "number,title")  # fmt: skip
    found = []
    for issue in json.loads(raw):
        match = TD.match(issue["title"])
        if match:
            found.append((int(match.group(1)), issue["number"]))
    return found


def add_to_pr(pr: int, line: str) -> None:
    body = json.loads(gh("pr", "view", str(pr), "--json", "body"))["body"].replace("\r\n", "\n")
    head = "## Follow-ups"
    if head not in body:
        body = body.rstrip() + f"\n\n{head}\n{line}\n"
    else:
        before, after = body.split(head, 1)
        section, sep, rest = after.partition("\n## ")
        kept = [x for x in section.strip().splitlines() if x.strip() and x.strip() != "None"]
        kept = [x for x in kept if not x.lstrip().startswith("<!--")]
        section = "\n" + "\n".join([*kept, line]) + "\n\n"
        body = before + head + section + (sep.lstrip("\n") + rest if sep else "")
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(body)
    gh("pr", "edit", str(pr), "--body-file", f.name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--pr", type=int, required=True)
    parser.add_argument("--kind", choices=("owner-check", "bug", "tech-debt"), required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--body-file", required=True)
    parser.add_argument("--search", help="keywords for the duplicate search")
    parser.add_argument("--force", action="store_true", help="create despite matches")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if args.search:
        raw = gh("issue", "list", "--state", "all", "--search", args.search,
                 "--json", "number,title,state")  # fmt: skip
        matches = json.loads(raw)
        if matches and not args.force:
            for m in matches:
                print(f"#{m['number']} [{m['state']}] {m['title']}")
            print("Possible duplicates: comment on one of them, or re-run with --force.")
            return 3

    with open(args.body_file, encoding="utf-8") as f:
        body = f"**Created by:** PR #{args.pr}\n\n{f.read().strip()}\n"
    title = args.title
    if args.kind == "owner-check":
        title = f"TD-{max((n for n, _ in td_numbers()), default=0) + 1:03d}: {title}"
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(body)
    url = gh("issue", "create", "--title", title, "--label", args.kind, "--body-file", f.name)
    number = int(url.strip().rsplit("/", 1)[-1])

    if args.kind == "owner-check":
        mine = int(TD.match(title).group(1))
        taken = td_numbers()
        if any(n == mine and issue != number for n, issue in taken):
            title = TD.sub(f"TD-{max(n for n, _ in taken) + 1:03d}", title)
            gh("issue", "edit", str(number), "--title", title)

    td = TD.match(title)
    line = f"{td.group(0)} (#{number}): {args.title}" if td else f"#{number}: {title}"
    add_to_pr(args.pr, line)
    print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
