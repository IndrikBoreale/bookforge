# BookForge Roadmap

This file is the shared basis for planning: goal, fixed decisions, milestone status and open questions. Read it when planning a milestone or updating its status; for other tasks `CLAUDE.md` and the relevant spec under `docs/features/` are enough.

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

Detailed specs live in `docs/features/`, one file per area. Read only the one you work on.

Status values: `planned` (row and spec exist, no code merged yet), `in progress` (some slices of a multi-PR milestone are merged) and `done`. The owner merging a PR is the acceptance, so there is no review status: the PR that completes a milestone sets its row to `done` itself.

| | Content | Status | Spec |
|---|---|---|---|
| M0 | Scaffolding, CI, repository rules | done | |
| M1 | Projects, script import, Story Bible, German/English UI; script review | done | [script-review](features/script-review.md) |
| M2 | Library (PDF/EPUB/TXT/MD), style metrics, style profile, style guide | done | |
| M3 | Chapter pipeline: scene plan, draft, revision, approval | done | [chapters](features/chapters.md) |
| M3.1 | Chapter planning ahead, review workflow per chapter, fixing logic errors from the whole-book check | done | [chapters](features/chapters.md#m31-chapter-planning-ahead-and-review-workflow) |
| M4 | Per-chapter checks: LanguageTool, sentence lengths, word lists, names | done | [checks](features/checks.md) |
| M5 | Whole-book checks and Kindle Create export | done | [export](features/export.md) |
| M6 | Translation German to English with glossary | done | [translation](features/translation.md) |
| M7 | Learning from feedback | done | [learning](features/learning.md) |
| M8 | Fine-tuning a local model | done (training locally in WSL2) | [finetune](features/finetune.md), guide: [style-model](style-model.md) |
| M9 | Genre per project (fantasy/sci-fi), genre guidelines, style model per genre | done | [genres](features/genres.md), research: [GENRES](GENRES.md) |
| M9.1 | Mixed genres: main genre plus mixed-in genres (e.g. LitRPG) | done | [genres](features/genres.md#m91-mixed-genres) |
| M9.2 | Fiction genre catalogue: 12 genres with subgenre rules, style model per family, combination recipes, info icons | done | [genres](features/genres.md#m92-fiction-genre-catalogue), research: [GENRES](GENRES.md) |
| M10 | Context sync between devices via a private GitHub repository | done | [sync](features/sync.md), guide: [sync](sync.md) |
| M11 | Book outline, plot threads and setups (foreshadowing) | done | [outline](features/outline.md) |
| M12 | Timeline and character state per chapter | done | [timeline](features/timeline.md) |
| M13 | Cost and token tracking: every Claude call recorded, price table, estimates before expensive actions, project budget | done | [costs](features/costs.md) |
| M14 | Project backup and restore: archive export/import, automatic backups after approval, series included | done | [backup](features/backup.md), guide: [sync](sync.md#moving-projects-to-another-device) |
| M15 | KDP listing texts: blurb, tagline, keywords, categories, author bio, excerpt | done | [marketing](features/marketing.md), rules: [kdp-marketing](kdp-marketing.md) |
| M16 | Version diff and passage rewrite | done | [chapters](features/chapters.md#m16-version-diff-and-passage-rewrite) |
| M17 | Editorial craft review per chapter: metrics, pacing chart, Claude's editorial comment | done | [craft](features/craft.md) |
| M18 | Series support: volumes, shared settings and series Bible, recap of earlier volumes, shared translation glossary | done | [series](features/series.md) |
| M19 | Autopilot per chapter: draft, checks, combined Claude review, targeted passage rewrites until quality gates, rounds or cost limit stop it; approval stays manual | done | [autopilot](features/autopilot.md) |
| M20 | Whole-book review auto-fix: located edit proposals per finding (also across chapters) as one-click diffs, version kind `fix`, re-check | done | [autofix](features/autofix.md) |
| M21 | Simulated beta readers: reader personas from the target audience read the book spoiler-free (Batch API), engagement curve per persona, overall report (twists, characters, ending), findings handed to the M20 auto-fix | done | [beta-readers](features/beta-readers.md) |
| M22 | Automatic style-model retraining: detects enough new approved text per language/genre, trains incrementally in WSL2 when the GPU is free, evaluates against the active adapter on a fixed held-out set and swaps only if better, with versions and rollback | done | [retrain](features/retrain.md) |
| M23 | Frontend redesign: platform look with sidebar app shell, design tokens for light and dark, grouped project tabs, KPI dashboard, Ctrl+K command palette, display fixes on every page | done | [redesign](features/redesign.md) |
| M24 | Activity feed: append-only event log per project (drafts, approvals, checks, contradictions, beta reader reports, autopilot), shown on the dashboard and beside the chapter list | done | [activity](features/activity.md) |
| M25 | Writing insight: context inspector (what Claude sees for a draft, with tokens and cost, per-chapter parts can be left out) and live writing view (phase stepper, current scene, live cost counter) | done | [writing-insight](features/writing-insight.md) |
| M26 | Clarifying questions and decisions: Claude asks a few multiple-choice questions before a draft (answers go into the chapter context or the Story Bible), decision cards for continuity findings and script contradictions, passage rewrite variants side by side | done | [clarify](features/clarify.md) |
| M27 | Jobs and autopilot made visible: autopilot round timeline with gate charts and per-round diffs, one progress display and a sidebar job tray for every long process (autopilot, beta readers, translation, auto-fix, retraining, scene plans, whole-book review) | done | [jobs](features/jobs.md) |
| M28 | Editor insight: check and whole-book findings marked right in the chapter text with a card per finding, style deviation per paragraph, focus mode with a quiet word-target progress | done | [editor-insight](features/editor-insight.md) |
| M29 | Story overview: scene plans as a board of scene cards (point of view, place, time, characters) with drag and drop, a chapter briefing before writing, a story matrix of chapters against characters and threads | done | [story-overview](features/story-overview.md) |
| M30 | Chapter workspace and UI polish: editor with a tool rail and step bar instead of stacked panels, info tips and descriptions for every feature, breadcrumbs and palette actions, calmer editorial look with the existing colours | in progress | [ui-workspace](features/ui-workspace.md) |

New milestone: add a row here and a spec under `docs/features/` (see the `new-feature` skill in `.claude/skills/`).

## Open questions

Collect here what needs to be clarified before a milestone. Store planning results from other sessions as a separate file under `docs/` and link them here.

- M6 decided: US English, Claude suggests name translations (personal names stay), all chapters translated via the Batch API, approval per chapter.
- M5 decided: e-book only, heading "Chapter N" with title, scene breaks * * *, extra pages: imprint, acknowledgments, about the author.
- M9.1 decided: mixed genres as main genre plus mixed-in genres (not a list of equal genres), so the style model and fine-tuning data stay unambiguous.
- M9 decided: only fantasy and sci-fi as a required choice, one adapter per genre, learned rules optionally per genre, research content adopted in full (approved in chat, adjustable per project in the app).
- M9.2 style families decided: every genre gets a local style model; related genres share one in six families (fantasy, scifi, suspense, romance, literary, light; approved in chat).
- M10 decided: separate private repository (not the code repository), no Git LFS. Reference books, projects and model weights are not synced. Authentication via the device's Git login, no token in BookForge.
- M19 decided: autopilot per chapter only (approval stays mandatory), runs in a background thread with a JSON log per chapter, Sonnet as reviewer and Haiku for verifying rewritten passages by default, Opus writes; new version kind `autopilot` so learning (M7) ignores its notes; scene plan required.
- M21 decided: parallel reading only (reader recaps as memory, no per-persona memory chain), only approved chapters, reader findings go to the M20 auto-fix as issues with `source` `beta_reader` only when the author adds them.
- M22 decided: default mode `propose` (automatic is opt-in), automatic runs 01:00-06:00 after 30 min idle with a 2 USD cap for neutral versions, local deterministic evaluation (held-out loss and style-score AUC) decides the swap, no Claude judging in M22, training never runs during an autopilot run.
- M8 decided: style reviser and style rating, training in WSL2, BookForge shows the amount of text with a traffic light. Default base model in finetune/train.py, changeable via --base-model.

## Notes for parallel sessions

- Code is written sequentially. Work that needs several PRs follows the `multi-pr` skill in `.claude/skills/` (slices, merge order, migrations).
- Research and planning for independent topics (export, fine-tuning) can run in parallel. Submit results as a file under `docs/` via PR.
