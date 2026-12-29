<!--
readme:
- section: check
  order: 100
  name: Background jobs
  text: A tray at the bottom of the sidebar shows what runs in the background across all books (autopilot,
    beta readers, translation, fix proposals, style model training, book import, scene plans, whole-book
    review) with progress, time left and a cancel button where possible; one click opens the job's
    page.
  links: '[Spec](docs/features/jobs.md)'
- section: check
  order: 101
  name: Queue for Claude tasks
  text: Start tasks in several books one after the other, for example reading their scripts, and go
    on working. BookForge works through them in order, also when you change the page, and you can
    move or remove what still waits.
  links: '[Spec](docs/features/job-queue.md)'
- section: around
  order: 20
  name: Activity feed
  text: 'Shows what happened recently on the home page and beside the chapter list: drafts, approvals,
    checks, contradictions found, beta reader reports and autopilot runs.'
  links: '[Spec](docs/features/activity.md)'
- section: around
  order: 30
  name: Costs and budget
  text: Every Claude call is recorded with its cost, and the sidebar always shows what the open book,
    the open series or all books have cost so far. Expensive actions show an estimate first, and
    a project budget stops new calls when it is used up. The book context (script, style) stays in
    Claude's prompt cache for an hour, so working through several drafts in one sitting is cheaper;
    the cost tables show how much of each action was read from the cache. An outlook to the end of
    the book, three presets for model and effort and a choice per function are included.
  links: '[Spec](docs/features/costs.md)'
-->

# Costs, jobs and activity

Every Claude call costs money on your own Anthropic account. BookForge records each call with its tokens and cost, warns before expensive actions and stops at a project budget. Long-running work runs in the background and is listed in one place, and an activity feed shows what happened recently.

## What it does

- **Costs**: every Claude call is recorded with tokens and cost, by action, model, project and chapter. Costs are calculated from a price table you can update; the Anthropic invoice is authoritative.
- **Costs always in view**: a small box at the bottom of the sidebar shows what the book you have open has cost so far, on a series page the whole series, everywhere else all books. With a budget it also shows the limit and a bar. It updates by itself when Claude has answered or a background job goes on.
- **Estimates**: expensive actions (whole-book review, translation, beta readers, auto-fix batches, autopilot, clarifying questions) show an estimated cost first.
- **By function**: the same numbers per function (chapter draft, approval analysis, editorial review, ...) with the usual duration of one call.
- **Outlook to the end of the book**: a range for the chapters still to write, from what your written chapters cost.
- **Unusually expensive calls**: a note when a call cost far more than usual for its function. Nothing is blocked.
- **Prompt cache without effect**: a note when a function keeps writing to Claude's prompt cache and never reads from it, with what that cost extra.
- **Presets for model and effort**: **Balanced** (the default), **Best quality** and **Economical** set all functions at once.
- **Model and effort per function**: an advanced setting to try another Claude model or less thinking for single functions.
- **Project budget**: an optional limit in USD. From 80 % you see a warning; once it is used up, every further Claude call needs a confirmation.
- **Prompt cache**: the book context (script, style) stays in Claude's cache for an hour, so several drafts in one sitting are cheaper.
- **Background jobs**: a tray in the sidebar lists running jobs across all books (autopilot, beta readers, translation, fix proposals, style model training, book import, chapter texts, scene plans, whole-book review, editorial review and content notes of all chapters) with progress, time left and a cancel button where possible.
- **Queue**: reading a script, creating the Story Bible from it and building its timeline wait in one queue across all books and run one after the other. If nothing is before a task, it starts at once. You can leave the page meanwhile.
- **Activity feed**: drafts, revisions, approvals, checks, contradictions found, beta reader reports and autopilot runs, newest first.
- **Command palette**: jump to any page, project, tab or chapter by typing; pages and tabs show a one-line description under their name. Inside a project it also lists **actions** (*Aktion*) such as **New chapter** (*Neues Kapitel*) and **Export book** (*Buch exportieren*), and inside a chapter **Open scene plan** (*Szenenplan öffnen*), **Check chapter** (*Kapitel prüfen*) and **Start autopilot** (*Autopilot starten*); an action opens the place where you start it.

## Where to find it

- Sidebar → **Costs** (*Kosten*): **Claude costs across all projects** with the **Price table** (*Preistabelle*).
- In a project: the box **This book so far** (*Dieses Buch bisher*) at the bottom of the sidebar, or `Ctrl+K` → **Costs** (*Kosten*): the project's costs by action, **By function** (*Nach Funktion*), model and chapter, the **Outlook to the end of the book** (*Ausblick bis zum Buchende*) with **Unusually expensive calls** (*Ungewöhnlich teure Aufrufe*) and **Prompt cache without effect** (*Prompt-Cache ohne Wirkung*) when there is something to note, and the **Budget**.
- Sidebar → **Costs**, at the bottom: **Advanced: model and effort per function** (*Erweitert: Modell und Aufwand je Funktion*), with the **Preset** (*Voreinstellung*) buttons **Balanced** (*Ausgewogen*), **Best quality** (*Beste Qualität*) and **Economical** (*Sparsam*) at its top.
- Sidebar, at the bottom: the cost box. In a book it reads **This book so far** and opens the costs of the book; on a series page **This series so far** (*Diese Reihe bisher*), with the cost per volume on that page; everywhere else **All books so far** (*Alle Bücher bisher*), which opens **Costs**. In a narrow window it shows only the amount; point at it to read the rest.
- Sidebar: the **Background jobs** (*Hintergrund-Abläufe*) tray at the bottom; the tray only appears while there are jobs to show. Waiting tasks stand under **Up next** (*Als Nächstes*).
- Sidebar → **Projects** (*Projekte*) → **Numbers and activity** (*Zahlen und Aktivität*) at the end of the page: the activity feed of all projects; project tab **Chapters** (*Kapitel*): the activity of this book beside the chapter list.
- `Ctrl+K` (*Strg K*) anywhere, or the search entry in the sidebar: the **Command palette** (*Befehlspalette*).

## How to use it

1. In the project, click the box **This book so far** in the sidebar and enter a **Limit in USD** (*Grenze in USD*) under **Budget**, for example 30 for a novel. Save.
2. Before an expensive action, read the estimate ("Estimated cost: about …"). If it would exceed the budget, BookForge asks for confirmation.
3. Check the **Costs** page from time to time: **By action** (*Nach Aktion*) shows where the money goes, **By chapter** (*Nach Kapitel*) which chapters needed many rewrites. The **Cache hits** (*Cache-Treffer*) column shows how much of the prompt was read from Claude's cache; reads cost a tenth of normal input or less.
4. When Anthropic changes prices or you use a new model, click **Fetch current prices** (*Aktuelle Preise abrufen*) or edit the price table by hand.
5. Read the outlook as a range, not a price: it needs an outline (a translation uses the original's chapters) and at least three written chapters whose costs were recorded, and leaves out one-off work such as the outline or the whole-book review.
6. To set everything at once, open **Advanced: model and effort per function** and click a preset. **Balanced** is how BookForge ships: the editorial review and the timeline check use a cheaper model, the Story Bible suggestions the fastest one. **Best quality** puts these three back on the stronger models and costs more. **Economical** also lets chapter drafts and passage rewrites think less; the quality of that text has not been compared. A preset replaces your own settings (then shown as **Own settings**, *Eigene Einstellungen*); BookForge asks first.
7. To try another model, open **Advanced: model and effort per function**, type a model ID into **Model** (*Modell*) or pick an **Effort** (*Aufwand*), and click **Save** (*Speichern*). If a choice is refused, the message stands below the button and the function is marked: an effort can be too high for functions with short answers. **Reset** (*Zurücksetzen*) returns one function to the default, **Reset all** (*Alle zurücksetzen*) all of them.
8. Click the jobs tray to see what runs; click a job to open its page, or **Cancel** (*Abbrechen*) to stop it.
9. To line up several tasks, start them in one book after the other. The page of each task shows its place, for example **In the queue, place 2** (*In der Warteschlange, Platz 2*).
10. To change the order, open the tray and drag a task under **Up next**, or use its arrows **Start earlier** (*Früher starten*) and **Start later** (*Später starten*). The cross takes it out of the queue. A task that already runs cannot be moved.
11. If the tray says **The queue is on hold** (*Die Warteschlange ist angehalten*), read the reason and click **Continue** (*Fortsetzen*).
12. Press `Ctrl+K`, type "ch 12" or a tab name, and press Enter to jump there.
13. In a chapter, press `Ctrl+K` and type "check" (*prüfen*): **Check chapter** opens the chapter's **Check** (*Prüfung*) panel on the right. Actions come first in the list while nothing is typed.

## Example

You set a 40 USD budget for your novel. After chapter 20, the box in the sidebar shows 33 of 40 USD and its bar turns to the warning colour. **By action** shows that "Rewrite" (*Überarbeitung*) is the biggest item: you have rewritten some chapters five times. For the remaining chapters you rewrite single passages instead of whole chapters, and use the free local checks before Claude's review.

## Tips and limits

- BookForge itself costs nothing; Anthropic bills your API key directly.
- A dash instead of an amount means that BookForge could not load the costs, not that nothing was spent. If it fails later, the last amount stays.
- A book's costs include its plot variants, but not its translations, which are books of their own. A series includes both.
- The recap of a volume counts towards the budget of that volume. Recaps written before this was introduced are only in the total of all books.
- Estimates turn characters into tokens. At first it assumes a value on the high side; after about ten drafts BookForge measures it from your own calls; the line under the outlook says which value is in use.
- A lower model or effort saves money and may lower quality. Be careful with functions marked "Mistakes here carry into later chapters" (*Fehler hier wirken in spätere Kapitel hinein*), such as summaries and learning. A model ID that does not exist gives an error at the next call: reset the function.
- If you edited `data/ai-profiles.json` by hand and BookForge ignores a part of it, for example because of a typing mistake, the card says so. Saving, resetting or choosing a preset would drop that part, so BookForge asks first.
- If Claude declines a request and another model answers instead, the declined attempt appears as a call of its own, if Anthropic bills it.
- **Prompt cache without effect** often means that the start of the prompt changed between the calls, for example the script or the style. It appears after at least eight calls shortly after each other.
- The Batch API (translation, "Propose all" fixes, neutral versions for the style model, the whole-book review with **Batch (half price)**, on by default) costs about half.
- If Claude declines one part of a batch (a chapter, a finding, a part of a long book), BookForge asks for that part once more directly, at the normal price, where another model can answer for some kinds of refusal. The page tells you while this runs; it can take a few minutes. It does not ask if the text has changed since, or the project budget is used up. If Claude declines again, start the review again to ask once more, or change the passage; the finished parts are not paid for again. A chapter that was not translated can be translated on its own in its chapter view.
- A low **Cache hits** rate for drafts usually means long pauses between calls: the book context stays cached for an hour, the chapter context for five minutes.
- If you leave with an unsaved project budget or unsaved prices, BookForge asks: **Save and leave** (*Speichern und verlassen*), **Discard** (*Verwerfen*) or **Stay** (*Bleiben*). Updating the prices from the internet keeps what you typed; resetting them drops it.
- Approving a chapter makes one Claude call for the summary, the timeline proposal and plot tracking together.
- After a restart of BookForge the queue is on hold until you click **Continue**. It also stops when an error would hit every task, such as an invalid key, used up credits or no connection.
- A failed task stays in the tray with its reason until you dismiss it or start it again; the next task runs anyway.
- While a task waits or runs, its page locks what the result will replace, such as the contradictions of the script. Take the task out of the queue to edit them.
- Jobs that were interrupted by a restart do not continue on their own, so no costs arise unasked; start them again when you want.
- Palette actions open a tab, a section or a chapter panel; they never start a paid Claude call by themselves.
- Credits used up or an invalid key show an error message; see [troubleshooting](../troubleshooting.md).

Technical spec: [Costs](../features/costs.md)
Technical spec: [Background jobs](../features/jobs.md)
Technical spec: [Queue for Claude tasks](../features/job-queue.md)
Technical spec: [Activity feed](../features/activity.md)
