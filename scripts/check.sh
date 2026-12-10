#!/usr/bin/env bash
# Runs the CI checks locally, but only for the parts this branch changes
# (compared with origin/main, including uncommitted and untracked files).
# Usage: scripts/check.sh [--all] [--no-e2e]
# The logic lives in scripts/check.py; uv provides the Python interpreter.
exec uv run --no-project --quiet python "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/check.py" "$@"
