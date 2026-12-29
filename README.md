# BookForge

BookForge is a tool that runs on your own computer and writes books chapter by chapter, using your writing style, your script and your rules. You approve every chapter before the next one is written. Characters, places and terms that BookForge invents go into a knowledge base (the Story Bible) and stay valid for all later chapters. The export is optimized for Kindle Create and KDP.

The workflow: plan the book, write it chapter by chapter, check and revise it, then publish it.

- **Interface:** German and English (switch in the settings), light and dark theme.
- **Book output:** primarily German, with a built-in translation to English.
- **License:** free for non-commercial use (private persons, pupils, students, schools). Commercial use, including selling books written with BookForge, is not allowed without a separate license. See [License](#license).

## Features

Claude (Anthropic's language model) writes and reviews; you decide. Nothing is approved, overwritten or published without your click. How to use each feature, where to find it and examples: [User guide](docs/guide/index.md). Status per milestone: [roadmap](docs/roadmap/index.md).

<!-- features:start (generated from the readme: comments of docs/guide/*.md by backend/scripts/readme_features.py; do not edit by hand) -->

### Plan the book

Everything that Claude needs to know before the first chapter is written.

- **Genre catalogue** – Every project picks one of twelve fiction genres (fantasy, science fiction, crime, thriller, horror, romance, feel-good, drama, historical, adventure, humour, children's & YA) with a subgenre, optionally mixing in more genres such as fantasy with sci-fi for LitRPG. Each genre and subgenre brings a researched default style for tone, worldbuilding and language that you can switch off or extend per project; info icons explain every choice. [Spec](docs/features/genres.md) [Guide](docs/guide/projects.md)
- **Genre recipes** – A style without a genre of its own, such as erotica, mystery, romantasy or space western, is one click away: "Your genre is missing?" lists combinations of genre, subgenres, mix-ins and spice level and applies them to the project. [Spec](docs/features/genres.md#m92-fiction-genre-catalogue) [Guide](docs/guide/projects.md)
- **Script upload and script review** – Upload your (incomplete) script as Markdown, text, EPUB or PDF. Claude analyses it, extracts characters, places, plot points and open gaps, and lists contradictions with suggested resolutions; writing starts once they are resolved. [Spec](docs/features/script-review.md) [Guide](docs/guide/script.md)
- **Story Bible** – One knowledge base for characters, places and terms. New names from approved chapters are suggested for it, so later chapters stay consistent. [Guide](docs/guide/story-bible.md)
- **Voice profiles** – Describe how a character speaks, or let Claude suggest it from the approved chapters. Claude writes dialogue with the profile, and a dialogue check marks lines that do not fit their speaker. [Spec](docs/features/voices.md) [Guide](docs/guide/story-bible.md)
- **Book outline and length** – Claude proposes a chapter outline from the script, and you edit, add and reorder chapters. Pin the chapters you like, and a new proposal rewrites only the others. Word and chapter limits plus a word target per chapter keep the book at the length you plan. [Spec](docs/features/outline.md) [Guide](docs/guide/outline.md)
- **Plot threads and setups** – Tracks open plot threads and foreshadowing with their planned payoff chapter, so nothing is forgotten by the end of the book. [Spec](docs/features/outline.md) [Guide](docs/guide/outline.md)
- **Timeline and character state** – Every chapter gets an in-story time and records where characters are, what they know, carry and suffered. Claude proposes the changes after each approval; you confirm them. [Spec](docs/features/timeline.md) [Guide](docs/guide/timeline.md)
- **Relationship graph and places** – Shows how the characters stand to each other at the end of any chapter and lists the places of the book with the chapters that name them. Claude proposes new and changed relationships after each approval; you confirm them. [Spec](docs/features/relations.md) [Guide](docs/guide/timeline.md)
- **Series** – Groups books as volumes with shared genre, style and a series Bible. Later volumes get a recap of earlier ones and the same translation glossary. The series page shows how much of the series is done and what each volume has cost; a book marked as finished counts fully. [Spec](docs/features/series.md) [Guide](docs/guide/series.md)
- **Import finished books** – Imports an existing book (e.g. an already published volume) into a series, split into chapters and marked as finished. One page lists what Claude found in it, duplicates merged; one click accepts it, so the next volume can build on it. [Spec](docs/features/series.md), [Review](docs/features/import-review.md) [Guide](docs/guide/series.md)
- **Book info suggestions** – After an import or script upload, BookForge suggests author, imprint, acknowledgements and similar book info. You accept what fits and dismiss the rest. [Spec](docs/features/prefill.md) [Guide](docs/guide/projects.md)

### Write chapter by chapter

- **Chapter pipeline** – For each chapter: notes, a scene plan that Claude suggests and you edit, a draft streamed live that goes on when you leave the chapter, revisions with your feedback, and your approval. The context includes the script, Story Bible, style rules and summaries of all previous chapters. [Spec](docs/features/chapters.md) [Guide](docs/guide/chapters.md)
- **Chapter workspace** – The chapter text stays in the centre: a step bar on top shows Plan → Draft → Check → Approval with the words so far and the one button for the current step. The scene plan and the tools you use all the time (check, revise, editorial review, versions) are listed on the right, the others (autopilot, beta readers, style model, proposals) under "More tools". [Spec](docs/features/ui-workspace.md) [Guide](docs/guide/chapters.md)
- **Planning ahead and review workflow** – Create all chapters from the outline and approve their scene plans in advance. Each chapter then moves through planned, plan approved, written, checked and approved, so you always see what is still open. [Spec](docs/features/chapters.md#m31-chapter-planning-ahead-and-review-workflow) [Guide](docs/guide/chapters.md)
- **Clarifying questions** – Before a draft, Claude checks the chapter plan against the script, Story Bible and earlier chapters and asks you a few multiple-choice questions about open points. Your answers go into the draft and, if you like, into the Story Bible. [Spec](docs/features/clarify.md) [Guide](docs/guide/chapters.md)
- **What Claude sees** – Before a draft, the chapter view shows every part of the context Claude receives (script, Story Bible, earlier chapters, scene plan, style examples) with its share of tokens and the estimated cost. You can leave out per-chapter parts you don't need for this draft. While the draft is written, a step bar shows what Claude is doing, the scene being written is highlighted in the scene plan, and the real token use and cost are shown at the end. [Spec](docs/features/writing-insight.md) [Guide](docs/guide/chapters.md)
- **Passage rewrite and version diff** – Select a passage and let Claude rewrite only that part, optionally in up to three variants side by side to pick from. Every version of a chapter is kept and can be compared side by side. [Spec](docs/features/chapters.md#m16-version-diff-and-passage-rewrite) [Guide](docs/guide/chapters.md)
- **Expand short chapters** – A chapter below its word target can be lengthened with one click: Claude deepens its scenes without changing the plot. [Spec](docs/features/outline.md) [Guide](docs/guide/outline.md)
- **Autopilot** – Runs the revision loop for one chapter (draft, checks, review, targeted rewrites) until the quality gates pass or a round or cost limit stops it. It never approves; you review the result and the diff. [Spec](docs/features/autopilot.md) [Guide](docs/guide/autopilot.md)
- **Search, replace and rename** – Finds a word or phrase in every chapter and replaces it throughout the book. Renaming a Story Bible entry changes the name in all chapters, summaries, plans and the timeline at once. [Spec](docs/features/search.md) [Guide](docs/guide/search.md)
- **Plot variants** – Branches the book from a chapter on, so you can write another turn of the story with all the usual tools while the original stays as it is, and compare both versions chapter by chapter. Changes of the original before that chapter are taken over on a click. In the end you adopt a variant into the original, with a preview and backups of both versions, or discard it after a backup. All of this runs locally, without Claude. [Spec](docs/features/variants.md) [Guide](docs/guide/variants.md)

### Check and revise

Several independent checks, each with its own focus, from spelling to the reader's experience.

- **Chapter checks** – Spelling and grammar via LanguageTool, overly long sentences, forbidden words and misspelled names, highlighted directly in the text. [Guide](docs/guide/checks-and-review.md)
- **Findings in the text** – Check findings and logic errors from the whole-book review are marked right in the chapter editor, with a strip showing where they are; put the cursor into a mark to see the explanation and fix, ignore or dismiss it there. [Spec](docs/features/editor-insight.md) [Spec](docs/features/checks.md) [Guide](docs/guide/checks-and-review.md)
- **Style deviation per paragraph** – While you write, every paragraph is measured locally (no Claude, no cost) against your style profile: paragraphs that stray are shaded in the editor's strip, and the paragraph at the cursor shows a small radar chart with the two strongest reasons, such as much longer sentences or a word repeated too often. [Spec](docs/features/editor-insight.md) [Guide](docs/guide/checks-and-review.md)
- **Focus mode** – One click turns the chapter text into a full-screen writing column without sidebars or panels; the line you are writing stays in the middle of the screen, and a faded bar shows the progress to the chapter's word target. Escape takes you back. [Spec](docs/features/editor-insight.md) [Guide](docs/guide/chapters.md)
- **Scene board** – A chapter's scene plan appears as cards with point of view, place, time, characters and what happens; drag them into a new order, add, edit or remove scenes, and switch to the plain text whenever you like. [Spec](docs/features/story-overview.md) [Guide](docs/guide/chapters.md)
- **Chapter briefing** – On top of every chapter, one card tells you how the previous chapter ended, which plot threads and setups are due or overdue here, where the chapter's characters stand according to the timeline, and what happened to the chapter lately. [Spec](docs/features/story-overview.md) [Guide](docs/guide/chapters.md)
- **Story matrix** – In the book plan, one table shows the whole book: how often each character is named in each chapter, how every plot thread runs from opening to resolution, and which setups are paid off; setups whose payoff is overdue are marked red. It appears with the book plan, and Claude plans its threads and setups again on request. [Spec](docs/features/story-overview.md) [Guide](docs/guide/outline.md)
- **Editorial craft review** – Measures dialogue share, pacing, point of view and repetitions per chapter, compares them with your style and the rest of the book, and adds an editor's comment from Claude; one batch at half the price comments on every chapter whose comment is missing or out of date. [Spec](docs/features/craft.md) [Guide](docs/guide/checks-and-review.md)
- **Whole-book review** – Checks continuity across all chapters (contradictions, open threads, characters knowing too much), style drift, repetitions and chapter lengths. The logic review runs as a batch at half the price; switch that off when you need the result at once. [Spec](docs/features/export.md) [Guide](docs/guide/checks-and-review.md)
- **Background jobs** – A tray at the bottom of the sidebar shows what runs in the background across all books (autopilot, beta readers, translation, fix proposals, style model training, book import, scene plans, whole-book review) with progress, time left and a cancel button where possible; one click opens the job's page. [Spec](docs/features/jobs.md) [Guide](docs/guide/costs-and-jobs.md)
- **Queue for Claude tasks** – Start tasks in several books one after the other, for example reading their scripts, and go on working. BookForge works through them in order, also when you change the page, and you can move or remove what still waits. [Spec](docs/features/job-queue.md) [Guide](docs/guide/costs-and-jobs.md)
- **Decision cards** – Findings of the whole-book review come with two or three ways to resolve them. Pick one, or write your own, and Claude fixes the chapter exactly that way. [Spec](docs/features/clarify.md) [Guide](docs/guide/checks-and-review.md)
- **Auto-fix** – Turns findings from the reviews into located edit proposals, also across several chapters. You accept or reject each one as a diff with one click. [Spec](docs/features/autofix.md) [Guide](docs/guide/checks-and-review.md)
- **Editor round trip** – Send the Word export to your editor, upload the file they return with tracked changes and comments, and accept each change per chapter; comments become findings in the chapter text. Runs locally, without Claude. [Spec](docs/features/editor-import.md) [Guide](docs/guide/editor.md)
- **Simulated beta readers** – Reader personas from your target audience read the book and report where it gets boring or confusing, which characters don't work and whether the twists and the ending land, with an engagement curve per reader. [Spec](docs/features/beta-readers.md) [Guide](docs/guide/beta-readers.md)

### Your style

BookForge learns how you write and keeps getting closer to it.

- **Library and style profile** – Upload your own texts and reference books (PDF, EPUB, TXT, MD). BookForge measures their style, builds a style guide and picks matching example passages for every chapter. Your own texts count three times as much as reference books. [Guide](docs/guide/style.md)
- **Learning from feedback** – Your corrections to drafts are condensed into style rules that apply to all projects. You confirm or delete each rule. [Spec](docs/features/learning.md) [Guide](docs/guide/style.md)
- **Local style model** – An optional model trained on your texts on your own GPU revises and rates passages in your style. Related genres share one model (six families such as fantasy, suspense or romance & feel-good), so you only train the ones you write. It can retrain automatically when enough new approved text exists and only replaces the active version if it performs better; older versions can be restored. Guide: [docs/style-model.md](docs/style-model.md) [Guide](docs/guide/style.md)

### Publish

- **Export** – DOCX ready for Kindle Create (chapter headings, page breaks, front matter, correct quotation marks), plus EPUB and Markdown. A preflight warns about empty chapters, missing titles and open errors. [Spec](docs/features/export.md) [Guide](docs/guide/publish.md)
- **Book cover** – Upload your cover as JPEG or PNG. It is shown wherever the book appears, is part of the project backup and becomes the first page of the EPUB; a book without one gets a placeholder with its title in a colour of its own. [Spec](docs/features/export.md#cover-m33) [Guide](docs/guide/publish.md)
- **Paperback PDF for KDP Print** – Typesets the book locally as a print-ready PDF for the paperback in a KDP trim size, with mirrored margins that follow KDP's page-count rules, page numbers, running heads and hyphenation, and shows the page count and spine width for the cover. [Spec](docs/features/export.md#paperback-pdf-for-kdp-print-feature-1) [Guide](docs/guide/publish.md)
- **Audiobook preparation** – Records how the names in your book are spoken, on request suggested by Claude, and exports the approved chapters as a recording script, as SSML for speech synthesis or as text for a narrator. [Spec](docs/features/audiobook.md) [Guide](docs/guide/publish.md)
- **Appendices** – Adds a list of characters, a list of places, a glossary and, in a series, "Previously" to the exported book, built from the Story Bible. Claude can rewrite the entries spoiler-free on request. [Spec](docs/features/appendix.md) [Guide](docs/guide/publish.md)
- **Translation German to English** – Creates an English project from a finished German book, with a glossary deciding which names stay. Chapters are translated, checked and approved one by one. [Spec](docs/features/translation.md) [Guide](docs/guide/translation.md)
- **Content notes and age recommendation** – On request, Claude rates every chapter for violence, sexual content, language and six more categories; BookForge suggests a minimum reader age, warns when a children's or YA book is above its target group and can add a content notes page to the export. [Spec](docs/features/content-notes.md) [Guide](docs/guide/publish.md)
- **KDP listing texts** – Drafts the book description, tagline, keywords, categories, author bio and a reading excerpt following Amazon's rules; every field is editable. [Spec](docs/features/marketing.md) [Guide](docs/guide/publish.md)
- **Cover briefing and A+ content** – On request, Claude drafts a briefing for your cover designer or an image AI (mood, motifs, colours, lettering, genre conventions, an image prompt) and image-and-text modules for Amazon A+ content; both are editable. [Spec](docs/features/marketing.md#cover-briefing-and-a-content-extends-m15) [Guide](docs/guide/publish.md)

### Around the work

- **Overview with the next step** – Every book opens with its next step - upload the script, approve a plan, write, check, export - and one button that leads there, next to all chapters with their status and what is waiting for your decision. A new book shows the way from the plan to the finished file. [Spec](docs/features/guided-ui.md#overview-of-a-book) [Guide](docs/guide/projects.md)
- **Home page and navigation** – A home page that continues your last book with its next step and shows all others as covers, every book divided into the areas Overview, Plan, Write, Check and Publish, and a `Ctrl+K` command palette that finds pages, chapters and actions such as "Check chapter" or "Export book". [Guide](docs/guide/projects.md)
- **Activity feed** – Shows what happened recently on the home page and beside the chapter list: drafts, approvals, checks, contradictions found, beta reader reports and autopilot runs. [Spec](docs/features/activity.md) [Guide](docs/guide/costs-and-jobs.md)
- **Costs and budget** – Every Claude call is recorded with its cost, and the sidebar always shows what the open book, the open series or all books have cost so far. Expensive actions show an estimate first, and a project budget stops new calls when it is used up. The book context (script, style) stays in Claude's prompt cache for an hour, so working through several drafts in one sitting is cheaper; the cost tables show how much of each action was read from the cache. An outlook to the end of the book, three presets for model and effort and a choice per function are included. [Spec](docs/features/costs.md) [Guide](docs/guide/costs-and-jobs.md)
- **Backup and restore** – Exports a project as a single file and backs it up automatically after every chapter approval. Archives can be restored or moved to another computer. [Spec](docs/features/backup.md) [Guide](docs/guide/backup-and-sync.md)
- **Context sync** – Shares learned rules, your own texts and style templates between your computers through a private Git repository. Guide: [docs/sync.md](docs/sync.md) [Guide](docs/guide/backup-and-sync.md)

<!-- features:end -->

## Which guide is for you?

| You are … | Read this |
|---|---|
| New to GitHub, the terminal or developer tools | **[Step-by-step setup guide](docs/setup.md)** for Windows and macOS. It explains every click. |
| Comfortable with Git, a terminal and installing developer tools | The [Quick start](#quick-start) below. |

## Requirements

| What | Used for | Where to get it |
|---|---|---|
| **uv** (Python package manager) | Backend. uv downloads the right Python (3.12) by itself. | https://docs.astral.sh/uv/ |
| **Node.js 22 LTS** or newer | User interface | https://nodejs.org |
| **Docker Desktop** (optional) | Spell and grammar check (LanguageTool) | https://www.docker.com/products/docker-desktop/ |
| **Anthropic API key** | Writing and checking text with Claude | https://console.anthropic.com → "API Keys" |
| **Git** (optional) | Cloning and updating, [context sync](docs/sync.md) | https://git-scm.com |

Pandoc (EPUB export) and Typst (paperback PDF) are installed automatically as Python packages.

The first time you upload a text to the library, BookForge downloads an embedding model once (about 220 MB, from HuggingFace) to `data/models/`. It is used to find matching example passages from your texts. Without internet access everything else keeps working; only the example search is disabled.

## Quick start

```bash
git clone -b stable https://github.com/IndrikBoreale/bookforge.git
cd bookforge
./start.sh             # macOS / Linux
```

On Windows, double-click `start.cmd` in the `bookforge` folder (or run `.\start.ps1` in PowerShell). Double-clicking `start.ps1` only opens it in an editor.

The start script:

1. creates `.env` on the first run,
2. starts LanguageTool via `docker compose` (skipped with a warning if Docker is not available),
3. starts the backend (FastAPI, port 8000) with `uv`,
4. installs the frontend dependencies if needed and starts Vite at http://localhost:5173 (opens in your browser).

After the first run, put your API key into `.env` (`ANTHROPIC_API_KEY=sk-ant-...`) and start again. Press `Ctrl+C` in the terminal to stop BookForge.

### Configuration (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | (empty) | Required. Your Anthropic API key. |
| `BOOKFORGE_MODEL_WRITER` | `claude-opus-5-5` | Model that writes chapters. |
| `BOOKFORGE_MODEL_ANALYSIS` | `claude-opus-5-5` | Model for checks and analysis. |
| `BOOKFORGE_MODEL_CHECK` | `claude-sonnet-5-6` | Model for the editorial review and the timeline check of a chapter. |
| `BOOKFORGE_MODEL_REVIEW` | `claude-sonnet-5-5` | Cheaper model for review steps (e.g. the autopilot's chapter review) and routine steps after a draft or approval: chapter summaries, outline tracking and timeline proposals. |
| `BOOKFORGE_MODEL_FAST` | `claude-haiku-5-5` | Fast model for small jobs, e.g. the Story Bible suggestions from a chapter, locating the passage of a review finding or the autopilot's check of a rewritten passage. |
| `BOOKFORGE_PLAN_SHARES_CACHE` | `true` | Saves costs: clarifying questions and scene plans read the book context that a draft keeps in Claude's prompt cache. Claude's answer format is then described in the prompt instead of enforced by the API; an unusable answer is asked for once more. `false` goes back to the enforced format. |
| `DEFAULT_BOOK_LANGUAGE` | `de` | Book language reported to the interface as the default. |
| `BOOKFORGE_DATA` | `./data` | Where books, texts and databases are stored. |
| `LANGUAGETOOL_URL` | `http://localhost:8010` | LanguageTool server. |
| `STYLE_MODEL_URL_FANTASY` | `http://localhost:8020` | Optional local style model for fantasy projects, see [docs/style-model.md](docs/style-model.md). |
| `STYLE_MODEL_URL_SCIFI` | `http://localhost:8021` | Optional local style model for science fiction projects. |
| `STYLE_MODEL_URL_SUSPENSE` | `http://localhost:8022` | Optional local style model for crime, thriller and horror projects. |
| `STYLE_MODEL_URL_ROMANCE` | `http://localhost:8023` | Optional local style model for romance and feel-good projects. |
| `STYLE_MODEL_URL_LITERARY` | `http://localhost:8024` | Optional local style model for drama and historical projects. |
| `STYLE_MODEL_URL_LIGHT` | `http://localhost:8025` | Optional local style model for adventure, humour and children's & YA projects. |
| `STYLE_MODEL_URL` | (empty) | If set, overrides all style model URLs. |
| `FINETUNE_WSL_DISTRO` | (empty = default) | WSL2 distribution used for style-model retraining. |
| `FINETUNE_MIN_FREE_VRAM_GB` | `10.0` | Free GPU memory (GB) required before a retraining run starts. |
| `BOOKFORGE_SYNC_REPO` | (empty = off) | Private Git repo for the context sync, see [docs/sync.md](docs/sync.md). |
| `BOOKFORGE_SYNC_BRANCH` | `main` | Branch for the context sync. |
| `BOOKFORGE_DEVICE_NAME` | computer name | Device name shown in the sync. |
| `BOOKFORGE_FAKE_LLM` | `false` | Development only: replaces Claude with an offline fake that returns placeholder text, so every flow runs without an API key and without costs. See [Development](#development). |

Changes to `.env` take effect after a restart.

### Error messages

What an error message in the app means and how to fix it (for example credits used up or context sync not set up): [docs/troubleshooting.md](docs/troubleshooting.md).

### Updating

```bash
git pull
```

Then start BookForge again. Your `data/` folder and `.env` are not touched by Git.

`git pull` gets the latest release: branch `stable` only moves when a new version is released, while `main` holds unreleased work. If `git branch --show-current` prints `main` (older clones), switch once with `git switch stable`. Without Git, download **Source code (zip)** from the [latest release](https://github.com/IndrikBoreale/bookforge/releases/latest). What changed in each version: [Releases](https://github.com/IndrikBoreale/bookforge/releases) and [CHANGELOG.md](CHANGELOG.md). To stay on an older release, check out its tag instead (`git checkout v<version>`).

## Your data

All books, reference texts and databases live in the `data/` folder (configurable via `BOOKFORGE_DATA`). This folder is excluded from Git, so copyrighted reference books and your manuscripts never end up in the repository. Back this folder up regularly. Each project can also be exported as a single file and is backed up automatically after every chapter approval (project **Settings** tab, backup folder configurable).

Learned rules, your own texts and style templates can be shared with your other computers through a private GitHub repository of your own. Guide: [docs/sync.md](docs/sync.md).

**Sent to Anthropic:** to write and check text, BookForge sends parts of your script, chapters and Story Bible to the Anthropic API with your own API key. Anthropic bills you directly for this usage; BookForge itself costs nothing.

## Documentation

- [User guide: every feature, where to find it and how to use it](docs/guide/index.md)
- [Step-by-step setup on Windows and macOS](docs/setup.md)
- [Error messages and how to fix them](docs/troubleshooting.md)
- [Context sync and moving projects between devices](docs/sync.md)
- [Local style model (fine-tuning)](docs/style-model.md)
- [Genre guide: research behind the default styles](docs/GENRES.md)
- [KDP listing rules](docs/kdp-marketing.md)
- [KDP paperback rules](docs/kdp-print.md)
- [Roadmap and design decisions](docs/roadmap/index.md), feature specs in [docs/features/](docs/features/)

## Development

```bash
scripts/check.sh          # macOS/Linux; Windows: scripts\check.ps1
scripts/check.sh --all    # every check, not only the changed parts
scripts/check.sh --e2e 09-navigation  # only these end-to-end specs
```

Offline demo without an API key: `cd backend && uv run python scripts/seed_demo.py <empty folder>` creates a demo series, project, outline, chapters and translation in that folder. Start BookForge with `BOOKFORGE_DATA=<that folder>` and `BOOKFORGE_FAKE_LLM=true`; every Claude call then returns German placeholder text and costs nothing. Never set `BOOKFORGE_FAKE_LLM` for real writing.

End-to-end tests: `cd frontend && npx playwright install chromium` once, then `npm run e2e` clicks through the Claude-backed flows (script analysis, outline, scene plans, drafting, checks, book review, translation, series, beta readers) in Chromium. It seeds a fresh temporary folder with the demo and uses the offline fake, so it never touches `data/` or calls Claude; it runs two workers at the same time on ports 8100/5180 and 8101/5181, so a running BookForge can stay open. `npm run e2e:ui` opens Playwright's test runner. CI runs the suite whenever a change touches the frontend or the backend code it depends on; `scripts/check` runs only the specs a branch changes (`--no-e2e` skips them), and `scripts/check --e2e <spec>` runs single ones.

Live Claude tests (opt-in, costs real money): `npm run e2e:live` in `frontend/` runs a few flows against the real Claude to judge output quality the fake cannot show: script analysis finds the named characters, a drafted chapter reaches most of its word target with scene breaks, the whole-book review finds a planted contradiction and its fix locates the passage and is verified, the KDP texts, and an English translation through the Batch API. It runs only with `BOOKFORGE_LIVE_CLAUDE=1` and your `ANTHROPIC_API_KEY` (from the environment or `.env`); without the flag every test is skipped. Each test project gets a budget of `BOOKFORGE_LIVE_BUDGET_USD` (default 3), and the run stops calling Claude once the run has spent it. A full run costs about 1.5 to 2.5 USD and takes 20 to 40 minutes, longer if the translation batch is slow; one spec runs with `npm run e2e:live -- 03-book`. It uses a fresh temporary data folder and ports 8200 and 5190, and is never part of CI or `scripts/check`. Details: [docs/setup.md](docs/setup.md#live-claude-tests-optional).

All changes go through pull requests that only the repository owner merges. Working rules, conventions and where code lives: [CLAUDE.md](CLAUDE.md). Versions and releases: [docs/releasing.md](docs/releasing.md).

## Contributing

BookForge is a spare-time project without support or guarantees. Bug reports and ideas are welcome as [issues](https://github.com/IndrikBoreale/bookforge/issues); pull requests are not accepted, only the owner can open them. Details: [CONTRIBUTING.md](CONTRIBUTING.md). Security problems: [SECURITY.md](SECURITY.md).

## License

BookForge is free to use for non-commercial purposes under the [PolyForm Noncommercial License 1.0.0](LICENSE.md). It is source-available software, not open source in the OSI sense.

| Allowed without asking | Needs a separate commercial license |
|---|---|
| Writing books for yourself, family and friends | Selling a book written or revised with BookForge (e.g. on Amazon KDP or through a publisher) |
| School, university and study work | Writing, editing or translating for paying clients |
| Hobby novels and fan fiction you don't sell | Offering BookForge or a modified version as a paid product or service |
| Use by schools, universities and charitable organizations | Any other use meant to earn money |

For a commercial license, open an [issue](https://github.com/IndrikBoreale/bookforge/issues) titled "Commercial license" or contact [IndrikBoreale](https://github.com/IndrikBoreale) on GitHub. There is no promise that one will be granted.

BookForge comes without warranty; see the "No Liability" section of the license.
