# BookForge: working rules for Claude

Each rule lives in one place. Side rules: [backend/CLAUDE.md](backend/CLAUDE.md), [frontend/CLAUDE.md](frontend/CLAUDE.md). Where a feature's code lives: [docs/features/index.md](docs/features/index.md).

## Language
- Everything in the repository and on GitHub is in English. Exceptions: German UI texts in `frontend/src/i18n/de/*.json` and German book content.

## Git and pull requests
- Never commit or push to `main`; every change goes through its own branch, from the latest `origin/main`. Update the branch from `main` only on conflicts or if code it builds on changed there.
- **Never open a pull request automatically**: only when the owner approves it in chat or uses the "Create PR" button. Exception: a slice table approved in chat (`multi-pr` skill) lets each of its slices open its PR. Auto-fix only works on an existing PR.
- **Never merge pull requests**, even if GitHub allows it: only the owner does, and on a red `main` only the fix or the revert.
- Only the owner contributes code (`CONTRIBUTING.md`): never review, fix, rebase or reuse a pull request by anyone else. Issues by others are normal input.
- Run `scripts/check` before every push; a red CI run wakes Auto-fix and costs a session.
- Merge conflicts: `resolve-conflicts` skill.
- A PR touching migrations, deleting, backup/restore, unsaved text, approval, the release flow or keys needs an independent review before it is ready (`multi-pr`, section 5).
- PR body: `.github/pull_request_template.md` (three-sentence summary, Risks, Follow-ups, Docs). Anything that needs a later action becomes a GitHub issue via the `follow-ups` skill, never a Risks bullet. Before working in an area, check its open `bug`/`tech-debt` issues.
- Every PR gets exactly one `release:major|minor|patch|none` label (CI checks it); never edit version numbers or `CHANGELOG.md` ([docs/releasing.md](docs/releasing.md)).

### Splitting pull requests
- Split by concern, not by line count; what only works together stays together (e.g. a migration and its code).
- Never mix mechanical changes (renames, moves, extraction, formatting) with new logic: they get their own PR, merged first, saying "no behaviour change", with no line limit.
- Size in **logic lines** (added plus deleted in `backend/app/` and `frontend/src/`, without tests, i18n, prompts, migrations, docs); `scripts/check` prints it. Up to 600: one PR. 600–900: one PR if it only works together, with a "Review guide" (reading order, 3–6 lines). Over 900: propose a split first.
- Split anyway when a part needs its own review (rewriting data, delete paths, keys or security, CI or setup). A planned slice under ~150 logic lines joins its neighbour; bookkeeping rides along with the next real PR.
- Several PRs: announce slices and merge order, wait for approval, then follow the `multi-pr` skill.

## Data
- Never commit `data/`, `.env`, reference books, manuscripts or model weights.

## Code
- Docs, guides, i18n files: Grep the heading or key, read only that part.
- Test at the cheapest level that finds the error (function, then API, then end-to-end); a removed test names the test that still protects the behaviour. Every bug fix starts with a test that fails for the right reason.
- While working run only the affected test file (`cd backend && uv run pytest tests/test_<feature>.py -q`) and `uv run ruff format .`; `scripts/check` (`--all` for everything, `--no-e2e` for a quick run in between) runs what CI runs for the branch, end-to-end tests included.
- `frontend/src/api.gen.ts` is generated and not committed: never read or edit it; after backend model or route changes during dev run `cd frontend && npm run gen:api`.
- UI texts only via i18n keys, backend errors as `{code, params}`, prompt texts in YAML: details in the side rules. New feature: `new-feature` skill.
- Source files stay under 15 KB (`npm run lint`); split an oversized one first.
- Specs: `docs/features/<area>.md`, open only the one you need. `docs/roadmap/` (index plus one file per milestone): only when planning a milestone or changing its status.

## Docs that must follow the code
- README Features list: written by the release PR, never edited in a PR. A change that adds, removes or renames a user-visible feature edits the `readme:` HTML comment above the title of its guide page (bold name plus 1–2 sentences for the author; format in `backend/scripts/readme_features.py`).
- `README.md` by hand, in the same PR, for a new `.env` variable, requirement, start-script step or guide in `docs/`. Not for internal refactors or per slice.
- `docs/guide/<page>.md` (user guide), in the same PR, when a change adds, removes or changes a user-visible feature, tab, page, panel, button label or workflow step. Each page keeps the sections What it does, Where to find it (English and German labels), How to use it, Example, Tips and limits, and links the specs it covers; a new page goes into `docs/guide/index.md`.
- `docs/setup.md` when setup steps, start scripts or requirements change; `SECURITY.md` when reachability (host, ports, CORS, login), secret storage or supported versions change; `CONTRIBUTING.md` when the issue or PR process changes.
- `backend/tests/test_docs.py` checks the README `.env` table, links and the user guide (sections, a page per spec, every tab and sidebar page, the Features list). `scripts/check` prints "Docs to check"; answer it in the PR's `Docs` section.
