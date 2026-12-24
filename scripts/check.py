"""Runs the CI checks locally, but only for the parts this branch changes
(compared with origin/main, including uncommitted and untracked files). Backend changes run
only the affected test files plus a smoke set; --all runs everything, like CI.
Frontend changes also run the offline end-to-end tests, in two halves at the same time
(ports 8100/5180 and 8101/5181); CI runs all of them too, but in three parts.
--no-e2e skips them for a quick run in between, never before a push.
Prints failures only, plus the PR size and docs hints.

Usage: scripts/check.sh [--all] [--no-e2e]   (Windows: scripts/check.ps1 [--all] [--no-e2e])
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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USAGE = "Usage: scripts/check.sh [--all] [--no-e2e]  (Windows: scripts/check.ps1 ...)"

# Changes to these files run every check.
SHARED = re.compile(
    r"^(\.github/workflows/ci\.yml|frontend/scripts/check-size\.mjs|scripts/check\.(sh|ps1|py))$"
)
# The release scripts: their tests are in the backend, so they run too (as in CI).
RELEASE = re.compile(r"^scripts/release[^/]*\.py$")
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
# .github/workflows/ci.yml).
E2E = re.compile(
    r"^backend/(app/api/.*|app/llm/fake\.py|scripts/seed_demo\.py|tests/helpers/docx_edits\.py"
    r"|pyproject\.toml|uv\.lock)$"
)
# The first half of the end-to-end tests keeps the default ports of
# frontend/playwright.config.ts, the second gets its own pair.
E2E_HALF_ENVS = [
    {},
    {"BOOKFORGE_E2E_API_PORT": "8101", "BOOKFORGE_E2E_UI_PORT": "5181"},
]

# Backend changes that may affect any test: they run the whole suite.
BACKEND_FULL = re.compile(
    r"^backend/(pyproject\.toml|uv\.lock|tests/(conftest|fixtures|workflow)\.py|tests/helpers/.*"
    r"|tests/data/.*|app/(__init__|main|config|db|errors|table|jsonfile|clock|hooks)\.py"
    r"|app/llm/.*)$"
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

    def start(self, area: str) -> None:
        self.area = area

    def step(self, name: str, folder: str, *cmd: str) -> None:
        """Runs a command quietly in a sub folder; prints its output only on failure."""
        code, output = run_quietly(folder, cmd)
        if code == 0:
            self.passed.append(f"{self.area}/{name}")
            return
        show_failure(f"{self.area}/{name}", output)
        self.failed.append(f"{self.area}/{name}")

    def e2e(self) -> None:
        """Runs the end-to-end tests in two halves at the same time, each with its own
        ports and output folder. The outputs are kept apart; a failed half prints its own."""
        count = len(E2E_HALF_ENVS)

        def half(number: int) -> tuple[int, str, float]:
            began = time.monotonic()
            cmd = ("npx", "playwright", "test", f"--shard={number}/{count}")
            cmd += (f"--output=test-results/half-{number}",)
            code, output = run_quietly("frontend", cmd, E2E_HALF_ENVS[number - 1])
            return code, output, time.monotonic() - began

        numbers = range(1, count + 1)
        with ThreadPoolExecutor(count) as pool:
            results = list(pool.map(half, numbers))
        name = f"{self.area}/playwright"
        for number, (code, output, _) in zip(numbers, results, strict=True):
            if code != 0:
                show_failure(f"{name} half {number}/{count}", output)
        if any(code != 0 for code, _, _ in results):
            self.failed.append(name)
            return
        times = ", ".join(f"{seconds:.0f} s" for _, _, seconds in results)
        print(f"{self.area}: both halves passed ({times})", flush=True)
        self.passed.append(name)


def run_quietly(
    folder: str, cmd: tuple[str, ...], env: dict[str, str] | None = None
) -> tuple[int, str]:
    """Runs a command in a sub folder; returns its exit code and combined output."""
    exe = shutil.which(cmd[0]) or cmd[0]  # finds npm.cmd and uv.exe on Windows
    with tempfile.TemporaryFile() as log:
        try:
            code = subprocess.run(
                [exe, *cmd[1:]],
                cwd=ROOT / folder,
                env={**os.environ, **(env or {})},
                stdout=log,
                stderr=subprocess.STDOUT,
            ).returncode
        except OSError as exc:
            log.write(f"{exc}\n".encode())
            code = 1
        log.seek(0)
        return code, log.read().decode("utf-8", errors="replace")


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
    if logic > 900:
        band = "over 900, propose a split or say why not (mechanical PRs have no limit)"
    elif logic > 600:
        band = "600-900, add a Review guide to the PR description"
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


def fetched_recently(minutes: int = 10) -> bool:
    """True if origin/main was fetched in the last minutes (e.g. by the SessionStart hook)."""
    head = git("rev-parse", "--git-path", "FETCH_HEAD").stdout.strip()
    path = ROOT / head if head else None
    return bool(
        path and path.exists() and time.time() - path.stat().st_mtime < minutes * 60
    )


def backend_tests(changed: list[str]) -> list[str] | None:
    """Test files for the backend changes: test_<pkg>*.py and the tests importing app.<pkg>
    for every changed package, plus SMOKE_TESTS. None means the whole suite."""
    if any(SHARED.match(p) or BACKEND_FULL.match(p) for p in changed):
        return None
    tests = ROOT / "backend" / "tests"
    texts = {
        t.name: t.read_text("utf-8", errors="replace") for t in tests.glob("test_*.py")
    }
    picked = set(SMOKE_TESTS)
    for path in changed:
        if match := re.match(r"^backend/tests/(test_[^/]+\.py)$", path):
            picked.add(match.group(1))
            continue
        if match := re.match(r"^backend/scripts/([a-z_]+)\.py$", path):
            script = re.compile(rf"\bscripts\b.*\b{match.group(1)}\b")
            picked |= {n for n, t in texts.items() if script.search(t)}
            continue
        if RELEASE.match(path):
            picked |= {name for name in texts if name.startswith("test_release")}
            continue
        match = re.match(r"^backend/app/(?:api/|prompts/[^/]+/)?([a-z_]+)", path)
        if not match:
            if path.startswith(("backend/app/", "backend/tests/")):
                return None
            continue
        pkg = match.group(1)
        imports = re.compile(rf"\bapp\.{pkg}\b|from app import [^\n]*\b{pkg}\b")
        found = {
            n
            for n, t in texts.items()
            if n.startswith(f"test_{pkg}") or imports.search(t)
        }
        if not found:
            return None
        picked |= found
    return sorted(name for name in picked if name in texts)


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
    shared = any(SHARED.match(p) for p in changed)
    backend = shared or any(p.startswith("backend/") for p in changed)
    return {
        "backend": backend or any(RELEASE.match(p) for p in changed),
        "docs": any(DOCS.match(p) for p in changed),
        # the build generates api.gen.ts from the backend
        "frontend": backend or any(p.startswith("frontend/") for p in changed),
        "finetune": shared or any(p.startswith("finetune/") for p in changed),
        "e2e": shared or any(p.startswith("frontend/") or E2E.match(p) for p in changed),
    }, changed


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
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
    if not run_all:
        found = changed_areas()
        if found is None:
            print("No changes against origin/main. Use --all to run every check.")
            return 0
        areas, changed = found
        if areas["backend"]:
            tests = backend_tests(changed)
        if tests is not None and areas["docs"]:
            tests = sorted({*tests, "test_docs.py"})
    if not any(areas.values()):
        print("No backend, frontend, finetune or docs changes: nothing to check.")
        return 0

    r = Runner()
    if areas["backend"]:
        r.start("backend")
        r.step("ruff format", "backend", "uv", "run", "ruff", "format", "--check", ".")
        r.step("ruff check", "backend", "uv", "run", "ruff", "check", ".")
        if tests is None:
            r.step("pytest", "backend", "uv", "run", "pytest", "-q", "-n", "auto")
        else:
            print(
                f"backend: {len(tests)} affected test files (--all runs every test)",
                flush=True,
            )
            files = [f"tests/{name}" for name in tests]
            r.step(
                "pytest", "backend", "uv", "run", "pytest", "-q", "-n", "auto", *files
            )
    elif areas["docs"]:
        r.start("docs")
        r.step(
            "test_docs", "backend", "uv", "run", "pytest", "-q", "tests/test_docs.py"
        )
    if areas["frontend"]:
        r.start("frontend")
        if not (ROOT / "frontend" / "node_modules").is_dir():
            r.step("npm ci", "frontend", "npm", "ci")
        r.step("lint", "frontend", "npm", "run", "lint")
        # Generates src/api.gen.ts from the backend first (prebuild: gen:api).
        r.step("build", "frontend", "npm", "run", "build")
    if areas["e2e"] and no_e2e:
        print(paint("e2e skipped (--no-e2e): run the full check before a push", "33"))
    elif areas["e2e"]:
        r.start("e2e")
        if "frontend/build" in r.failed:
            print("e2e: skipped, the frontend build failed", flush=True)
        else:
            # Every e2e trigger also runs the frontend build, which generated api.gen.ts, so
            # not `npm run e2e`. A missing browser fails with Playwright's install hint.
            r.e2e()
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

    if not r.failed:
        print(paint(f"All {len(r.passed)} checks passed.", "32"))
        return 0
    total = len(r.passed) + len(r.failed)
    print(
        paint(f"{len(r.failed)} of {total} checks failed: {', '.join(r.failed)}", "31")
    )
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
