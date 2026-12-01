# BookForge: working rules for Claude

## Language
- Everything in the repository and on GitHub is written in English: documentation, PR titles, PR descriptions, review and PR comments, commit messages and technical notes.
- Exception: the German UI texts in `frontend/src/i18n/de.json` and German book content.

## Git and pull requests
- Never commit or push directly to `main`. Every change goes through its own branch and a pull request.
- **Never open a pull request automatically.** A pull request is only created when the human explicitly approves it in chat, or when they start it themselves with the "Create PR" button. This also applies when Auto-fix is active (it is on by default): Auto-fix may only work on a pull request that already exists, never open a new one.
- **Never merge pull requests yourself**, even if GitHub technically allows it (the repository runs on GitHub Free, where the branch rule is not enforced). Only the repository owner merges, after their approval.
- No force push to `main`.

### Pull request structure
Every pull request follows this structure:
- **Number:** PRs are referred to as `PR #<number>`. Numbering is sequential (the GitHub-assigned number); always reference PRs by it.
- **Title:** unambiguous and self-explanatory, stating what changes and where. No cryptic titles such as "Gateways adjusted"; prefer e.g. "Add retry with backoff to the export gateway".
- **Summary:** the description opens with exactly three sentences that make the core content of the PR clear (what changes, why, and the effect).
- **Merge risks:** a dedicated "Risks" section points the reviewer to the risks of merging this PR (e.g. breaking changes, data or migration impact, config or setup changes, affected areas without tests). If there are none known, say so explicitly.

## Data
- Never commit `data/`, `.env`, reference books, manuscripts or model weights.

## Code
- Backend: `cd backend && uv run ruff format . && uv run ruff check . && uv run pytest`
- Frontend: `cd frontend && npm run lint && npm run build`
- UI texts always go through i18n keys in `frontend/src/i18n/de.json` and `en.json`, never hard-coded. Backend errors as `{code, params}` (see `backend/app/errors.py`).
- Plan, decisions and milestones: `docs/ROADMAP.md` (read first). Update the status there at every milestone.
- User-facing setup guides: `docs/setup-windows.md` and `docs/setup-macos.md`. Keep them in sync when setup steps, start scripts or requirements change.
