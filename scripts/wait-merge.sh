#!/usr/bin/env bash
# Waits until a pull request is merged or closed (multi-pr skill, orchestrator loop).
# Usage: scripts/wait-merge.sh <pr-number> [interval-seconds]
# Exit codes: 0 merged, 1 closed without merge, 2 usage or gh error.
set -uo pipefail

PR="${1:?Usage: scripts/wait-merge.sh <pr-number> [interval-seconds]}"
INTERVAL="${2:-180}"

while true; do
  STATE="$(gh pr view "$PR" --json state --jq .state)" || exit 2
  case "$STATE" in
    MERGED) echo "PR #$PR merged"; exit 0 ;;
    CLOSED) echo "PR #$PR closed without merge"; exit 1 ;;
  esac
  sleep "$INTERVAL"
done
