# BookForge user guide

This guide explains every feature of BookForge for authors: what it does, where you find it in the app, how to use it step by step, and an example from a real book project. Installation is covered in the [setup guide](../setup.md); error messages in [troubleshooting](../troubleshooting.md).

Button and tab names are given in English with the German label in brackets, for example **Chapters** (*Kapitel*). Switch the interface language and the light or dark theme under **Settings** (*Einstellungen*) at the bottom of the sidebar.

## How the app is organised

- **Sidebar** (left): the pages **Projects** (*Projekte*), **Library** (*Bibliothek*), **Learning** (*Lernen*), **Style model** (*Stilmodell*) and **Costs** (*Kosten*), a search entry for the command palette (`Ctrl+K`), recent projects, what the open book, the open series or all books have cost so far, while jobs run, the background jobs tray, and at the bottom the **Settings** (*Einstellungen*) of BookForge.
- **Project page**: opens with the **Overview** (*Übersicht*) when you click a project: your next step with one button, all chapters with their status and what is waiting for you. The header has the title, which always leads back to the overview, and the areas of the book: **Overview**, **Plan** (*Planen*), **Write** (*Schreiben*), **Check** (*Prüfen*) and **Publish** (*Veröffentlichen*), with **Settings** (*Einstellungen*) at the right end. A click on an area opens its first tab; the second row shows all tabs of the area and what the open one is for, or which chapter is open. The overview has no second row. The costs of the book open from the box at the bottom of the sidebar.
- **Chapter view**: opens when you click a chapter in the **Chapters** tab. Almost all writing and checking of a single chapter happens here.
- **Info icons**: the small (i) next to a heading or AI action explains in one or two sentences what it does, whether it calls Claude (and costs money) or runs locally, and what it changes. Hover or focus it with `Tab`; a click keeps it open, `Esc` closes it.

## Your first book, step by step

The **Overview** of the book leads you through these steps one by one; you can also take them on your own.

- On **Projects**, click **New** (*Neu*) and **New book** (*Neues Buch*); without any book the form is already open. Enter working title, book language and genre, then **Create project** (*Projekt anlegen*). See [Projects, genres and settings](projects.md).
- Upload your own texts on **Library** and pick them as style sources in the project's **Style** (*Stil*) tab. See [Your style](style.md).
- In the **Script** tab, upload your script (even an incomplete one) and click **Analyse script** (*Script analysieren*). Resolve every contradiction Claude lists. See [Script and script review](script.md).
- Add the extracted names to the **Story Bible**. See [Story Bible](story-bible.md).
- In **Outline** (*Buchplan*), let Claude propose the chapter plan and adjust it; the story matrix shows its plot threads and setups and can be regenerated. See [Outline, plot threads and story matrix](outline.md).
- Optionally create the timeline from the script in **Timeline** (*Zeitlinie*). See [Timeline and character state](timeline.md).
- In **Chapters** (*Kapitel*), click **Create chapters from the outline** (*Kapitel aus dem Buchplan anlegen*) and let Claude write the scene plans. See [Writing chapters](chapters.md).
- Open chapter 1, check notes and scene plan, answer Claude's clarifying questions and click **Approve plan** (*Plan freigeben*).
- Click **Write chapter with Claude** (*Kapitel mit Claude schreiben*), revise it with feedback or by hand, run **Check text** (*Text prüfen*) and accept it with **Complete human check and accept** (*Menschliche Prüfung abschließen und akzeptieren*). Repeat for every chapter.
- In **Whole book** (*Ganzes Buch*), run the whole-book review and fix its findings. See [Checks and review](checks-and-review.md).
- Optionally let simulated readers read the book. See [Beta readers](beta-readers.md).
- Fill in **Book info** (*Buchangaben*), then export the Word file for Kindle Create under **Export** (*Export*) and draft the KDP texts. See [Publishing](publish.md).

## All pages of this guide

| Page | Covers |
|---|---|
| [Projects, genres and settings](projects.md) | Home page, new book, settings of BookForge, genres and genre recipes, project settings, book info suggestions |
| [Script and script review](script.md) | Script upload, analysis, contradictions |
| [Story Bible](story-bible.md) | Characters, places and terms, name suggestions |
| [Search, replace and rename](search.md) | Book-wide search and replace, renaming a Bible entry everywhere |
| [Outline, plot threads and story matrix](outline.md) | Chapter plan, length requirements, threads, setups, story matrix |
| [Timeline and character state](timeline.md) | In-story time, character state, timeline from the script |
| [Writing chapters](chapters.md) | Planning ahead, scene board, briefing, clarifying questions, drafting, revising, versions, focus mode, approval |
| [Checks and review](checks-and-review.md) | Chapter checks, marks in the text, style deviation, editorial review, whole-book review, decision cards, auto-fix |
| [Editor round trip](editor.md) | Word file with tracked changes and comments from a human editor back into the chapters |
| [Plot variants](variants.md) | Another turn of the story from a chapter on, beside the original |
| [Autopilot](autopilot.md) | Automatic revision loop for one chapter |
| [Beta readers](beta-readers.md) | Simulated readers and their report |
| [Your style](style.md) | Library, style profile, learning from feedback, local style model |
| [Series and book import](series.md) | Series, series Bible, importing finished books |
| [Publishing](publish.md) | Export for Kindle Create, EPUB, KDP listing texts |
| [Translation](translation.md) | English edition of a German book |
| [Costs, jobs and activity](costs-and-jobs.md) | Costs, budget, background jobs, activity feed, command palette |
| [Backup and sync](backup-and-sync.md) | Project backups, moving projects, context sync between computers |

## Ground rules

- Claude proposes, you decide. Nothing is approved, overwritten or published without your click.
- Chapters are written in order: a chapter is drafted only after its plan is approved and all earlier chapters are accepted.
- Every action that calls Claude costs money on your Anthropic account. Expensive actions show an estimate first; see [Costs, jobs and activity](costs-and-jobs.md).
