<!--
readme:
- section: plan
  order: 30
  name: Script upload and script review
  text: Upload your (incomplete) script as Markdown, text, EPUB or PDF. Claude analyses it, extracts
    characters, places, plot points and open gaps, and lists contradictions with suggested resolutions;
    writing starts once they are resolved.
  links: '[Spec](docs/features/script-review.md)'
-->

# Script and script review

The script is your plan for the story: plot, characters, world, whatever you have so far. Claude reads it before every chapter. Before the first chapter is written, Claude analyses the script once and lists contradictions you resolve.

## What it does

- **Script upload**: takes one or more files as Markdown, text, EPUB or PDF. EPUB and PDF are converted to text and saved as `.md`. Gaps are fine; they are filled in while writing.
- **Script review**: Claude extracts a summary, names (characters, places, terms), plot points, a timeline, the rules of the world and open gaps, and lists contradictions with suggested resolutions.
- **Writing gate**: chapters can only be written once the script is analysed and no contradiction is open. When the script changes, it must be analysed again.

## Where to find it

- Project page → tab **Script** in the area **Plan** (*Planen*): file list, upload and the section **What was extracted from the script** (*Was aus dem Script erkannt wurde*).
- In the **Chapters** (*Kapitel*) tab and the chapter view, a hint with **Go to script** (*Zum Script*) appears while the script blocks writing.

## How to use it

1. Open **Script** and click **Upload files (.md, .txt, .epub, .pdf)** (*Dateien hochladen*). You can upload several files; they are read together.
2. Click **Analyse script** (*Script analysieren*). Claude reads the whole script; for a long script this can take a few minutes. You can leave the page or start the analysis in another book meanwhile: the tasks run one after the other ([queue](costs-and-jobs.md)).
3. Read the **Summary** (*Zusammenfassung*), **Plot** (*Handlung*), **Timeline** (*Zeitlinie*), **Rules of the world** (*Regeln der Welt*) and **Open gaps** (*Offene Lücken*).
4. Under **Contradictions** (*Widersprüche*), decide each one: pick a suggested option under **What should apply?** (*Wie soll es sein?*) or write **My own resolution** (*Eigene Lösung*), then click **Apply resolution** (*Lösung übernehmen*). If the contradiction is deliberate, click **This is intentional** (*Ist so gewollt*).
5. Under **Names** (*Namen*), select the new names (or **Select all new** (*Alle neuen auswählen*)) and add them to the Story Bible with **Add … entries to the story bible**.
6. When the status says "No open contradictions. The script is ready for writing.", continue with the [outline](outline.md).
7. If you edit or upload script files later, click **Analyse again** (*Erneut analysieren*). Earlier decisions are kept under **Earlier decisions** (*Frühere Entscheidungen*) and still apply; **Withdraw** (*Zurückziehen*) removes one.

## Example

Your script says in chapter notes that Mara is 17, but the character sheet says 19. The analysis lists this as a contradiction with two options. You choose "Mara is 19" and apply it. From now on, every chapter request carries this decision along with the script, so Claude never writes her as 17. A second contradiction, "the king is dead / the king speaks in act 3", is a planned twist: you mark it **This is intentional**.

## Tips and limits

- The analysis is one Claude call over the whole script; a very long script (over about 200,000 characters) is analysed in parts, with one call each. Long scripts cost more. The cost appears on the **Costs** page afterwards.
- Scanned PDFs without a text layer cannot be read.
- Files must be UTF-8 encoded text; Word documents must be saved as text, Markdown or PDF first.
- If you leave the tab with an answer of your own to a contradiction that is not saved yet, BookForge asks: **Save and leave** (*Speichern und verlassen*), **Discard** (*Verwerfen*) or **Stay** (*Bleiben*).
- **Analyse again** (*Erneut analysieren*), an upload and deleting a file replace the contradictions. If you typed an answer of your own and have not saved it, BookForge says so first; **Cancel** (*Abbrechen*) keeps it. Until the new analysis is there you cannot type an answer, also while it still waits in the queue; **Remove** (*Entfernen*) takes it out.
- Translation projects have no script of their own; their tab is hidden.
- Book info found in the script (author, imprint, acknowledgements) appears as suggestions under **Book info** (*Buchangaben*); see [Projects, genres and settings](projects.md).

Technical spec: [Script review](../features/script-review.md)
