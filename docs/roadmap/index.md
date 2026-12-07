# BookForge roadmap

The shared basis for planning: goal, fixed decisions and one file per milestone with its status and decisions. Read it when planning a milestone or changing its status; for other tasks `CLAUDE.md` and the relevant spec under `docs/features/` are enough.

## Goal

A locally running tool that writes books chapter by chapter, using the author's style, an (incomplete) script and fixed rules.

- Every chapter is approved manually before the next one is written.
- The tool invents missing characters, places and terms. They go into the Story Bible and apply to all later chapters.
- At the end, logic, spelling and style checks run over the whole book.
- The system learns from the author's corrections and later through fine-tuning.
- Result: a DOCX file that can be imported directly into Kindle Create and published via KDP.

## Fixed decisions

| Topic | Decision |
|---|---|
| Language model | Claude API, default Claude Opus 5.5, model IDs configurable in `.env` |
| Interface | Local web UI (React + Vite), switchable between German and English |
| Backend | Python 3.12, FastAPI, uv |
| Book language | Primarily German; translation German to English as a separate feature |
| Script | Markdown, text, EPUB or PDF files (EPUB/PDF are converted to Markdown on upload) |
| Own style | Own texts count three times as much as reference books by default |
| Fine-tuning hardware | RTX 3060 with 12 GB |
| Data | Everything in `data/` (gitignored). Books, manuscripts and keys never go into the repository |
| Git | Every change via branch and PR. Only the owner merges (see `CLAUDE.md`) |
| Repository language | Documentation, PRs, PR descriptions, review comments and technical notes are in English |
| Export | DOCX for Kindle Create, plus Markdown and EPUB |

## Milestones

One file per milestone in this folder, `m<NN>-<name>.md` (sub-milestones `m<NN>.<n>-<name>.md`), so parallel PRs never edit the same table. Each file holds the title, a `Status:` line, the spec link and the milestone's decisions. Detailed specs live in `docs/features/`, one file per area. Read only the one you work on.

Status values: `planned` (file and spec exist, no code merged yet), `in progress` (some slices of a multi-PR milestone are merged) and `done`. The owner merging a PR is the acceptance, so there is no review status: the PR that completes a milestone sets its status to `done` itself. Open work: `grep -L "Status: done" docs/roadmap/m*.md`.

New milestone: add a file here and a spec under `docs/features/` (see the `new-feature` skill in `.claude/skills/`). Questions to clarify before a milestone and the decisions taken go into its file under "Decisions"; larger planning results go into a separate file under `docs/` linked from there.

## Notes for parallel sessions

- Code is written sequentially. Work that needs several PRs follows the `multi-pr` skill in `.claude/skills/` (slices, merge order, migrations).
- Research and planning for independent topics (export, fine-tuning) can run in parallel. Submit results as a file under `docs/` via PR.
