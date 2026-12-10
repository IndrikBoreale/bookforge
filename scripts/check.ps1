# Runs the CI checks locally, but only for the parts this branch changes
# (compared with origin/main, including uncommitted and untracked files).
# Usage: scripts/check.ps1 [--all] [--no-e2e]
# The logic lives in scripts/check.py; uv provides the Python interpreter.
uv run --no-project --quiet python (Join-Path $PSScriptRoot 'check.py') @args
exit $LASTEXITCODE
