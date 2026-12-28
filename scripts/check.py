"""Runs the CI checks locally, but only for the parts this branch changes
(compared with origin/main, including uncommitted and untracked files). It is a quick filter
before a push: backend changes run only the affected test files plus a smoke set, and of the
end-to-end tests only the spec files the branch changes, each test three times. The complete
suites run in CI.
Prints failures only, plus the PR size and docs hints.

--all runs everything, like CI. --no-e2e skips the end-to-end tests. --e2e <spec> ... runs only
these end-to-end specs (e.g. --e2e 09-navigation), for work on them.

Test runs and builds of all worktrees take turns (check_queue.py), with few processes and a low
priority, so the computer stays usable while several sessions work.

Usage: scripts/check.sh [--all] [--no-e2e] [--e2e <spec> ...]   (Windows: scripts/check.ps1 ...)
The wrappers only start this file; it needs nothing beyond the standard library.
"""

import contextlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import check_queue
import review_gate

ROOT = Path(__file__).resolve().parent.parent
USAGE = (
    "Usage: scripts/check.sh [--all] [--no-e2e] [--e2e <spec> ...]"
    "  (Windows: scripts/check.ps1 ...)"
)

# pytest processes: a third of the CPU threads, so the computer stays usable. CI uses all.
WORKERS = max(2, (os.cpu_count() or 2) // 3)
# Up to this many test files run in one process: starting more takes longer than it saves.
FEW_FILES = 5
# A step that hangs is stopped after this time: it would block the checks of every worktree.
STEP_MINUTES = 30

# Changes to these files run the checks of every area.
SHARED = re.compile(
    r"^(\.github/workflows/ci\.yml|frontend/scripts/check-size\.mjs|scripts/check(_queue)?\.(sh|ps1|py))$"
)
# The release scripts: their tests are in the backend, so they run too (as in CI).
RELEASE = re.compile(r"^scripts/release[^/]*\.py$")
# Other scripts whose tests are in the backend, and those tests.
SCRIPT_TESTS = {
    "scripts/review_gate.py": "test_review_gate.py",
    "scripts/followup.py": "test_followup.py",
}
FINETUNE = ["uv", "run", "--no-project", "--python", "3.12"]
FINETUNE += ["--with", "pytest", "--with", "ruff", "--with", "pyyaml"]

# backend/tests/test_docs.py checks these files; a docs-only change runs just that test.
# It also reads the project tabs, sidebar pages and UI texts the user guide must name.
DOCS = re.compile(
    r"^(README\.md|CONTRIBUTING\.md|SECURITY\.md|docs/.*"
    r"|frontend/src/components/[^/]+Tab\.tsx|frontend/src/pages/[^/]+\.tsx"
    r"|frontend/src/i18n/.*)$"
)

# Backend code the end-to-end tests depend on beyond the frontend (same list as "e2e" in
# .github/workflows/ci.yml). Here it only decides whether to say that CI runs them.
E2E = re.compile(
    r"^backend/(app/api/.*|app/llm/fake\.py|scripts/seed_demo\.py|tests/helpers/docx_edits\.py"
    r"|pyproject\.toml|uv\.lock)$"
)

# The end-to-end tests' own foundation: a change to it runs one short spec.
E2E_BASE = re.compile(
    r"^frontend/(playwright\.config\.ts|e2e/(fixtures\.ts|runFolder\.ts|backend\.mjs))$"
)
E2E_SMOKE = "09-navigation.spec.ts"

# Backend code nearly every test uses: only the tests named after it run here, not all that
# import it. The rest is left to CI.
BACKEND_CORE = re.compile(
    r"^backend/app/((__init__|main|config|db|errors|table|jsonfile|clock|hooks)\.py|llm/.*)$"
)
# Always run with a selection: app start, prompt files, migrations, job and cost registries.
SMOKE_TESTS = [
    "test_health.py",
    "test_prompts.py",
    "test_migrations.py",
    "test_jobs_registry.py",
]

# Changed file -> document that may need an update (CLAUDE.md, "Code"). Hints only, never fail.
DOC_HINTS = [
    (r"^backend/app/config\.py$", "README.md", "settings changed: .env table"),
    (
        r"^(start\.(cmd|ps1|sh)|docker-compose\.yml)$",
        "docs/setup.md",
        "start scripts changed",
    ),
    (
        r"^(start\.(cmd|ps1|sh)|docker-compose\.yml)$",
        "README.md",
        "start scripts: Quick start",
    ),
    (r"^backend/app/main\.py$", "SECURITY.md", "app setup changed: CORS, host, ports"),
    (
        r"^\.github/ISSUE_TEMPLATE/.*$",
        "CONTRIBUTING.md",
        "contribution or issue process changed",
    ),
    (
        r"^frontend/src/(components|pages)/.*\.tsx$",
        "docs/guide/",
        "UI changed: where and how",
    ),
    (r"^frontend/src/i18n/(de|en)/.*\.json$", "docs/guide/", "UI texts changed: names"),
    (
        r"^backend/app/api/[^_/][^/]*\.py$",
        "docs/guide/",
        "feature behaviour may have changed",
    ),
]

COLOR = sys.stdout.isatty() and "NO_COLOR" not in os.environ


def paint(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if COLOR else text


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def lines(*args: str) -> list[str]:
    return [line for line in git(*args).stdout.splitlines() if line]


class Runner:
    def __init__(self) -> None:
        self.area = ""
        self.passed: list[str] = []
        self.failed: list[str] = []
        self.waited = 0.0
        self.queue = shared_git_folder()

    def start(self, area: str) -> None:
        self.area = area

    def heavy(self, name: str, folder: str, *cmd: str) -> None:
        """A step that loads the computer: waits for the heavy steps of other worktrees."""
        with check_queue.turn(self.queue, f"{ROOT.name} {self.area}/{name}") as waited:
            self.waited += waited
            self.step(name, folder, *cmd)

    def step(self, name: str, folder: str, *cmd: str) -> None:
        """Runs a command quietly in a sub folder; prints its output only on failure."""
        code, output = run_quietly(folder, cmd)
        if code == 0:
            self.passed.append(f"{self.area}/{name}")
            return
        show_failure(f"{self.area}/{name}", output)
        self.failed.append(f"{self.area}/{name}")


def shared_git_folder() -> Path:
    """The Git folder all worktrees of this clone share."""
    folder = git("rev-parse", "--git-common-dir").stdout.strip()
    return (ROOT / folder).resolve() if folder else Path(tempfile.gettempdir())


def run_quietly(folder: str, cmd: tuple[str, ...]) -> tuple[int, str]:
    """Runs a command in a sub folder; returns its exit code and combined output."""
    exe = shutil.which(cmd[0]) or cmd[0]  # finds npm.cmd and uv.exe on Windows
    with tempfile.TemporaryFile() as log:
        try:
            process = subprocess.Popen(
                [exe, *cmd[1:]],
                cwd=ROOT / folder,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0),
            )
            try:
                code = process.wait(STEP_MINUTES * 60)
            except subprocess.TimeoutExpired:
                stop(process)
                log.seek(0, os.SEEK_END)
                log.write(f"\nStopped after {STEP_MINUTES} minutes.\n".encode())
                code = 1
        except OSError as exc:
            log.write(f"{exc}\n".encode())
            code = 1
        log.seek(0)
        return code, log.read().decode("utf-8", errors="replace")


def stop(process: subprocess.Popen) -> None:
    """Ends a step; on Windows with the processes it started, which would live on otherwise."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        process.terminate()
    process.wait()


def show_failure(name: str, output: str) -> None:
    print(paint(f"{name} FAILED", "31"), flush=True)
    for line in output.splitlines()[-40:]:
        print(f"      {line}")


def renamed_to(path: str) -> str:
    """The new path of a numstat rename entry ("a/{b => c}/d", "a => b"), else the path."""
    path = re.sub(r"\{[^{}]* => ([^{}]*)\}", r"\1", path).replace("//", "/")
    return path.split(" => ", 1)[-1]


def size_report() -> None:
    """Prints the PR size in logic lines and its band (see "Splitting pull requests"
    in CLAUDE.md). Informational only, never fails."""
    base = git("merge-base", "origin/main", "HEAD")
    if base.returncode != 0:
        return
    rows: list[tuple[int, str]] = []
    # -M -C: a moved, renamed or copied file counts only its edited lines, so a mechanical
    # split is not counted twice.
    for line in lines("diff", "-M", "-C", "--numstat", base.stdout.strip()):
        added, deleted, path = line.split("\t", 2)
        if added != "-":
            rows.append((int(added) + int(deleted), renamed_to(path)))
    for path in lines("ls-files", "--others", "--exclude-standard"):
        with contextlib.suppress(OSError):
            rows.append(((ROOT / path).read_bytes().count(b"\n"), path))
    logic = tests = other = 0
    for n, path in rows:
        if re.search(r"(^|/)tests?/", path) or re.search(r"\.test\.[jt]sx?$", path):
            tests += n
        elif re.search(r"/(i18n|prompts|migrations)/", path):
            other += n
        elif re.match(r"^backend/app/.*\.py$", path) or re.match(
            r"^frontend/src/.*\.(ts|tsx|css)$", path
        ):
            logic += n
        else:
            other += n
    if logic > 1200:
        band = "over 1200, propose a split or say why not (mechanical commits do not count)"
    elif logic > 600:
        band = "600-1200, add a Review guide to the PR description"
    else:
        band = "up to 600, one PR"
    print(
        f"PR size: {logic} logic lines (+{tests} tests, +{other} other). Band: {band}"
    )


def docs_hints(changed: list[str]) -> None:
    """Names documents that may need an update for this branch's changes. Informational only."""
    hints = [
        f"{doc} ({why})"
        for pattern, doc, why in DOC_HINTS
        if not any(
            p == doc or (doc.endswith("/") and p.startswith(doc)) for p in changed
        )
        and any(re.match(pattern, p) for p in changed)
    ]
    added = lines("diff", "--name-only", "--diff-filter=A", "origin/main...HEAD")
    added += lines("ls-files", "--others", "--exclude-standard")
    if "README.md" not in changed:
        guides = [p for p in added if re.match(r"^docs/[^/]+\.md$", p)]
        hints += [f"README.md (new guide {p}: link it)" for p in guides]
    if hints:
        print(paint("Docs to check:", "33"), "; ".join(dict.fromkeys(hints)))


def review_hint(changed: list[str]) -> None:
    """Says if the paths ask for an independent review. Informational only: the labels are not
    known here, so a new feature or code that is only moved is up to the reader."""
    if why := review_gate.reasons(changed, ()):
        print(paint("Independent review before the PR:", "33"), ", ".join(why))


def fetched_recently(minutes: int = 10) -> bool:
    """True if origin/main was fetched in the last minutes (e.g. by the SessionStart hook)."""
    head = git("rev-parse", "--git-path", "FETCH_HEAD").stdout.strip()
    path = ROOT / head if head else None
    return bool(
        path and path.exists() and time.time() - path.stat().st_mtime < minutes * 60
    )


def helper_users(module: str, texts: dict[str, str]) -> set[str]:
    """Tests that use a module of backend/tests, also through another helper."""
    folder = ROOT / "backend" / "tests" / "helpers"
    helpers = {h.stem: h.read_text("utf-8", errors="replace") for h in folder.glob("*.py")}
    todo, seen, found = [module], set(), set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        uses = re.compile(
            rf"\btests\.(helpers\.)?{name}\b"
            rf"|from tests(\.helpers)? import (\([^)]*|[^\n(]*)\b{name}\b"
        )
        found |= {n for n, t in texts.items() if uses.search(t)}
        todo += [h for h, t in helpers.items() if uses.search(t)]
    return found


def tests_for(path: str, texts: dict[str, str]) -> set[str]:
    """The test files that a changed file affects most directly."""
    if path in SCRIPT_TESTS:
        return {SCRIPT_TESTS[path]}
    if SHARED.match(path) or RELEASE.match(path):
        prefixes = ("test_release",) if RELEASE.match(path) else ("test_check", "test_release")
        return {n for n in texts if n.startswith(prefixes)}
    if match := re.match(r"^backend/tests/(test_[^/]+\.py)$", path):
        return {match.group(1)}
    if match := re.match(r"^backend/tests/(?:helpers/)?([a-z_]+)\.py$", path):
        return helper_users(match.group(1), texts)
    if match := re.match(r"^backend/tests/data/(?:.*/)?([^/]+)$", path):
        return {n for n, t in texts.items() if match.group(1) in t}
    if match := re.match(r"^backend/scripts/([a-z_]+)\.py$", path):
        script = re.compile(rf"\bscripts\b.*\b{match.group(1)}\b")
        return {n for n, t in texts.items() if script.search(t)}
    if match := re.match(r"^backend/app/(?:api/|prompts/[^/]+/)?([a-z_]+)", path):
        pkg = match.group(1)
        named = {n for n in texts if n.startswith(f"test_{pkg}")}
        if BACKEND_CORE.match(path):
            return named
        imports = re.compile(rf"\bapp\.{pkg}\b|from app import [^\n]*\b{pkg}\b")
        return named | {n for n, t in texts.items() if imports.search(t)}
    return set()


def backend_tests(changed: list[str]) -> list[str]:
    """Test files for the changes: those each changed file affects, plus SMOKE_TESTS. Never
    the whole suite, that is left to CI (or --all)."""
    folder = ROOT / "backend" / "tests"
    texts = {t.name: t.read_text("utf-8", errors="replace") for t in folder.glob("test_*.py")}
    picked = set(SMOKE_TESTS).union(*(tests_for(path, texts) for path in changed))
    return sorted(name for name in picked if name in texts)


def e2e_specs(changed: list[str]) -> list[str]:
    """The end-to-end specs the branch changes, plus a short one if their foundation changed."""
    folder = ROOT / "frontend" / "e2e"
    specs = {p.rsplit("/", 1)[1] for p in changed if re.match(r"^frontend/e2e/[^/]+\.spec\.ts$", p)}
    if any(E2E_BASE.match(p) for p in changed):
        specs.add(E2E_SMOKE)
    return sorted(name for name in specs if (folder / name).is_file())


def changed_areas() -> tuple[dict[str, bool], list[str]] | None:
    """Areas the branch touches and the changed files; None if nothing changed."""
    if not fetched_recently() and git("fetch", "-q", "origin", "main").returncode != 0:
        print("warning: git fetch failed, comparing with the last known origin/main")
    changed = lines("diff", "--name-only", "origin/main...HEAD")
    changed += lines("diff", "--name-only", "HEAD")
    changed += lines("ls-files", "--others", "--exclude-standard")
    changed = list(dict.fromkeys(changed))
    if not changed:
        return None
    size_report()
    docs_hints(changed)
    review_hint(changed)
    shared = any(SHARED.match(p) for p in changed)
    backend = shared or any(p.startswith("backend/") for p in changed)
    return {
        "backend": backend or any(RELEASE.match(p) or p in SCRIPT_TESTS for p in changed),
        "docs": any(DOCS.match(p) for p in changed),
        # the build generates api.gen.ts from the backend
        "frontend": backend or any(p.startswith("frontend/") for p in changed),
        "finetune": shared or any(p.startswith("finetune/") for p in changed),
        "e2e": shared or any(p.startswith("frontend/") or E2E.match(p) for p in changed),
    }, changed


def install_frontend(r: Runner) -> None:
    if not (ROOT / "frontend" / "node_modules").is_dir():
        r.step("npm ci", "frontend", "npm", "ci")


def run_backend_tests(r: Runner, tests: list[str] | None) -> None:
    """Runs these test files, or every test for None."""
    files = [f"tests/{name}" for name in tests or []]
    split = [] if tests is not None and len(tests) <= FEW_FILES else ["-n", str(WORKERS)]
    r.heavy("pytest", "backend", "uv", "run", "pytest", "-q", *split, *files)


def run_e2e(r: Runner, specs: list[str], *more: str) -> None:
    """Runs these end-to-end specs, or all of them for an empty list."""
    # api.gen.ts exists by now, so not `npm run e2e`. A missing browser fails with Playwright's
    # install hint.
    r.start("e2e")
    began, waited = time.monotonic(), r.waited
    r.heavy("playwright", "frontend", "npx", "playwright", "test", *specs, *more)
    print(f"e2e: {time.monotonic() - began - (r.waited - waited):.0f} s", flush=True)


def report(r: Runner) -> int:
    if r.waited >= 1:
        print(f"Waited {r.waited:.0f} s for checks in other worktrees.")
    if not r.failed:
        print(paint(f"All {len(r.passed)} checks passed.", "32"))
        return 0
    total = len(r.passed) + len(r.failed)
    print(paint(f"{len(r.failed)} of {total} checks failed: {', '.join(r.failed)}", "31"))
    return 1


def only_e2e(specs: list[str]) -> int:
    """--e2e: just these end-to-end specs."""
    if not specs or any(spec.startswith("-") for spec in specs):
        print(f"--e2e needs the names of specs and nothing else.\n{USAGE}", file=sys.stderr)
        return 2
    r = Runner()
    r.start("frontend")
    install_frontend(r)
    r.step("gen:api", "frontend", "npm", "run", "gen:api")
    if not r.failed:
        run_e2e(r, specs)
    return report(r)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(os, "nice"):  # Windows: creationflags in run_quietly
        os.nice(10)
    if argv and argv[0] == "--e2e":
        return only_e2e(argv[1:])
    run_all = False
    no_e2e = False
    for arg in argv:
        if arg in ("--all", "-All", "-all"):
            run_all = True
        elif arg in ("--no-e2e", "-NoE2e", "-no-e2e"):
            no_e2e = True
        elif arg in ("-h", "--help"):
            print(USAGE)
            return 0
        else:
            print(f"Unknown argument: {arg}", file=sys.stderr)
            return 2

    areas = dict.fromkeys(("backend", "frontend", "finetune", "e2e"), True)
    areas["docs"] = False
    tests: list[str] | None = None
    specs: list[str] = []
    if not run_all:
        found = changed_areas()
        if found is None:
            print("No changes against origin/main. Use --all to run every check.")
            return 0
        areas, changed = found
        if areas["backend"]:
            tests = backend_tests(changed)
            if areas["docs"]:
                tests = sorted({*tests, "test_docs.py"})
        specs = e2e_specs(changed)
        if areas["e2e"] and not specs:
            print("e2e: no spec changed, CI runs the end-to-end tests")
            areas["e2e"] = False
    if not any(areas.values()):
        print("No backend, frontend, finetune or docs changes: nothing to check.")
        return 0

    r = Runner()
    if areas["backend"]:
        r.start("backend")
        r.step("ruff format", "backend", "uv", "run", "ruff", "format", "--check", ".")
        r.step("ruff check", "backend", "uv", "run", "ruff", "check", ".")
        if tests is not None:
            print(f"backend: {len(tests)} affected test files, CI runs all", flush=True)
        run_backend_tests(r, tests)
    elif areas["docs"]:
        r.start("docs")
        r.heavy("test_docs", "backend", "uv", "run", "pytest", "-q", "tests/test_docs.py")
    if areas["frontend"]:
        r.start("frontend")
        install_frontend(r)
        r.step("lint", "frontend", "npm", "run", "lint")
        # Generates src/api.gen.ts from the backend first (prebuild: gen:api).
        r.heavy("build", "frontend", "npm", "run", "build")
    if areas["e2e"] and no_e2e:
        print(paint("e2e skipped (--no-e2e)", "33"))
    elif areas["e2e"]:
        if "frontend/build" in r.failed:
            print("e2e: skipped, the frontend build failed", flush=True)
        else:
            # Three times: a test that fails now and then is found before the PR, not after it
            run_e2e(r, specs, *(["--repeat-each=3"] if specs else []))
    if areas["finetune"]:
        r.start("finetune")
        r.step("ruff check", "finetune", *FINETUNE, "ruff", "check", ".")
        r.step("ruff format", "finetune", *FINETUNE, "ruff", "format", "--check", ".")
        r.step("pytest", "finetune", *FINETUNE, "python", "-m", "pytest", "-q", "tests")
        compile_files = ["train.py", "serve.py", "retrain.py"]
        r.step(
            "py_compile",
            "finetune",
            *FINETUNE,
            "python",
            "-m",
            "py_compile",
            *compile_files,
        )

    return report(r)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
