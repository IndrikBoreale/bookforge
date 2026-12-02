#!/usr/bin/env bash
# Runs the CI checks locally, but only for the parts this branch changes
# (compared with origin/main, including uncommitted and untracked files).
# Usage: scripts/check.sh [--all]
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

ALL=0
for arg in "$@"; do
  case "$arg" in
    --all) ALL=1 ;;
    -h | --help) echo "Usage: scripts/check.sh [--all]"; exit 0 ;;
    *) echo "Unknown argument: $arg" >&2; exit 2 ;;
  esac
done

LOG="$(mktemp -d)"
trap 'rm -rf "$LOG"' EXIT
FAILED=()
PASSED=()

# step <name> <dir> <command...>: runs quietly, prints the output only on failure.
step() {
  local name="$1" dir="$2"
  shift 2
  local out="$LOG/step.log"
  printf '  %-28s' "$name"
  if (cd "$ROOT/$dir" && "$@") >"$out" 2>&1; then
    echo "ok"
    PASSED+=("$AREA/$name")
  else
    echo "FAILED"
    tail -n 40 "$out" | sed 's/^/      /'
    FAILED+=("$AREA/$name")
  fi
}

backend=$ALL frontend=$ALL finetune=$ALL
if [ "$ALL" -eq 0 ]; then
  git fetch -q origin main 2>/dev/null || echo "warning: git fetch failed, comparing with the last known origin/main"
  changed="$(
    git diff --name-only origin/main...HEAD
    git diff --name-only HEAD 2>/dev/null
    git ls-files --others --exclude-standard
  )"
  if [ -z "$changed" ]; then
    echo "No changes against origin/main. Use --all to run every check."
    exit 0
  fi
  grep -qE '^(\.github/workflows/ci\.yml|frontend/scripts/check-size\.mjs|scripts/check\.(sh|ps1))$' <<<"$changed" \
    && backend=1 frontend=1 finetune=1
  grep -q '^backend/' <<<"$changed" && backend=1 && frontend=1
  grep -q '^frontend/' <<<"$changed" && frontend=1
  grep -q '^finetune/' <<<"$changed" && finetune=1
fi

if [ "$backend$frontend$finetune" = "000" ]; then
  echo "No backend, frontend or finetune changes: nothing to check."
  exit 0
fi

if [ "$backend" -eq 1 ]; then
  AREA=backend; echo "$AREA"
  step "ruff format" backend uv run ruff format --check .
  step "ruff check" backend uv run ruff check .
  step "pytest" backend uv run pytest -q -n auto
fi

if [ "$frontend" -eq 1 ]; then
  AREA=frontend; echo "$AREA"
  [ -d frontend/node_modules ] || step "npm ci" frontend npm ci
  step "lint" frontend npm run lint
  # Generates src/api.gen.ts from the backend first (prebuild: gen:api).
  step "build" frontend npm run build
fi

if [ "$finetune" -eq 1 ]; then
  AREA=finetune; echo "$AREA"
  ft() { uv run --no-project --python 3.12 --with pytest --with ruff --with pyyaml "$@"; }
  step "ruff check" finetune ft ruff check .
  step "ruff format" finetune ft ruff format --check .
  step "pytest" finetune ft python -m pytest -q tests
  step "py_compile" finetune ft python -m py_compile train.py serve.py
fi

echo
if [ "${#FAILED[@]}" -eq 0 ]; then
  echo "All ${#PASSED[@]} checks passed."
  exit 0
fi
echo "${#FAILED[@]} of $((${#PASSED[@]} + ${#FAILED[@]})) checks failed: $(IFS=,; echo "${FAILED[*]}" | sed 's/,/, /g')"
exit 1
