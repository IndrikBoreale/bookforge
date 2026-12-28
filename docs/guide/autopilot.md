<!--
readme:
- section: write
  order: 80
  name: Autopilot
  text: Runs the revision loop for one chapter (draft, checks, review, targeted rewrites) until the
    quality gates pass or a round or cost limit stops it. It never approves; you review the result
    and the diff.
  links: '[Spec](docs/features/autopilot.md)'
-->

# Autopilot

The autopilot runs your revision loop for one chapter on its own: it writes the draft if there is none, runs the checks, lets Claude review the chapter, rewrites only the passages that fail, and checks again, until your quality thresholds are met or a round or cost limit stops it. It never approves the chapter; you review the result.

## What it does

- Checks the chapter against quality thresholds: spelling and grammar per 1000 words, typography and forbidden words, sentences too long, editorial findings, continuity with the recorded character state and timeline, fit with the outline, threads and setups, and optionally the style score of the local style model.
- Fixes typography by rule, and rewrites only the failing passages with Claude (or paragraphs that only fail the style score with the local style model).
- Saves every round as its own version, keeps the best round if later rounds get worse, and lists findings it cannot fix automatically as notes for you.
- Stops when all thresholds pass, the maximum number of rounds is reached, the run's cost limit or the project budget is used up, there is no further progress, you cancel, or you change the text meanwhile.

## Where to find it

- Chapter view → **More tools** (*Weitere Werkzeuge*) in the rail right of the editor → **Autopilot** (in the **Chapters** (*Kapitel*) tab, open a chapter).
- A running autopilot also appears in the background jobs tray in the sidebar.

## How to use it

1. Open the chapter. It needs an approved scene plan, and for a first draft all earlier chapters must be accepted.
2. Open the **Autopilot** tool. Click the gear button **Settings** (*Einstellungen*) and adjust the thresholds, **Max. rounds** (*Max. Runden*), **Max. passages per round** (*Max. Passagen pro Runde*) and **Cost limit per run (USD)** (*Kostenlimit pro Lauf (USD)*), then **Save settings** (*Einstellungen speichern*). The defaults are a good start.
3. Click **Write with autopilot** (*Mit Autopilot schreiben*) for a chapter without text, or **Start autopilot** (*Autopilot starten*) for an existing draft. Confirm the estimated cost.
4. Watch the progress (step, round, cost so far). You can leave the page; **Cancel autopilot** (*Autopilot abbrechen*) stops the run.
5. When it finishes, read the summary and the round timeline: which checks passed per round, the findings, and **Not fixable automatically (for you)** (*Nicht automatisch behebbar (für dich)*).
6. Click **Show changes (version … → …)** (*Änderungen anzeigen*) to see the diff from the starting text to the result.
7. Edit what you want, run the check if needed, and approve the chapter as usual.

## Example

You have planned twelve chapters and want a solid first draft of chapter 3 before you sit down to edit. You start **Write with autopilot** with a cost limit of 2 USD. The autopilot drafts the chapter, finds two continuity issues (a character uses a sword that was lost in chapter 2) and five overly long sentences, rewrites four passages in round 1 and passes all thresholds in round 2 at 1.10 USD. Its note says "the chapter's goal from the outline is only implied, not shown", which you fix by hand before approving.

## Tips and limits

- Typical and maximum costs are shown before the start; the run starts no further step once its cost limit or the project budget is used up. The call that reaches the limit is still finished, and an invalid answer of it is asked once more, so a run can end slightly above it.
- While the autopilot runs, the chapter is locked: drafting, passage rewrites, the editor and approval are disabled.
- Checks that are not reachable (LanguageTool, local style model) are skipped, not failed.
- Findings that concern the whole chapter rather than a passage cannot be fixed by a passage rewrite; they appear as notes.
- Not available in translation projects.

Technical spec: [Autopilot](../features/autopilot.md)
