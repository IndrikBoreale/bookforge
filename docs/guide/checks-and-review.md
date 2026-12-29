<!--
readme:
- section: check
  order: 10
  name: Chapter checks
  text: Spelling and grammar via LanguageTool, overly long sentences, forbidden words and misspelled
    names, highlighted directly in the text.
- section: check
  order: 20
  name: Findings in the text
  text: Check findings and logic errors from the whole-book review are marked right in the chapter
    editor, with a strip showing where they are; put the cursor into a mark to see the explanation
    and fix, ignore or dismiss it there.
  links: '[Spec](docs/features/editor-insight.md) [Spec](docs/features/checks.md)'
- section: check
  order: 30
  name: Style deviation per paragraph
  text: 'While you write, every paragraph is measured locally (no Claude, no cost) against your style
    profile: paragraphs that stray are shaded in the editor''s strip, and the paragraph at the cursor
    shows a small radar chart with the two strongest reasons, such as much longer sentences or a word
    repeated too often.'
  links: '[Spec](docs/features/editor-insight.md)'
- section: check
  order: 80
  name: Editorial craft review
  text: Measures dialogue share, pacing, point of view and repetitions per chapter, compares them
    with your style and the rest of the book, and adds an editor's comment from Claude; one
    batch at half the price comments on every chapter whose comment is missing or out of date.
  links: '[Spec](docs/features/craft.md)'
- section: check
  order: 90
  name: Whole-book review
  text: Checks continuity across all chapters (contradictions, open threads, characters knowing too
    much), style drift, repetitions and chapter lengths. The logic review runs as a batch at half the
    price; switch that off when you need the result at once.
  links: '[Spec](docs/features/export.md)'
- section: check
  order: 110
  name: Decision cards
  text: Findings of the whole-book review come with two or three ways to resolve them. Pick one, or
    write your own, and Claude fixes the chapter exactly that way.
  links: '[Spec](docs/features/clarify.md)'
- section: check
  order: 120
  name: Auto-fix
  text: Turns findings from the reviews into located edit proposals, also across several chapters.
    You accept or reject each one as a diff with one click.
  links: '[Spec](docs/features/autofix.md)'
-->

# Checks and review

BookForge checks your text on several levels, from spelling to continuity across the whole book. Free local checks run without Claude; Claude-based reviews show their cost. Findings are marked in the text, and many of them can be fixed with a located edit proposal you accept or reject as a diff.

## What it does

- **Chapter check**: spelling and grammar via LanguageTool, sentences above the maximum length, forbidden words, misspelled Story Bible names, and typography (straight quotes, wrong quotation marks for the language, three dots instead of an ellipsis, double spaces). Runs locally, no Claude cost.
- **Findings in the text**: check findings and logic errors from the whole-book review are marked in the editor, with a strip beside it showing where they are.
- **Style deviation per paragraph**: every paragraph is measured locally against your style profile; paragraphs that stray are shaded, and the paragraph at the cursor shows a small radar chart with the strongest reasons.
- **Editorial review** (*Lektorat*): metrics per chapter (dialogue share, sentence and paragraph length, vocabulary variety, adverbs, filter words, repetitions, point of view) compared with your style profile and the book average, plus an optional editor's comment from Claude on tension, show vs. tell, POV slips, pacing and scene goals.
- **Editorial review of all chapters** (*Lektorat aller Kapitel*): Claude's editor's comment for every chapter whose comment is missing or out of date, in one batch at half the price.
- **Dialogue check** (*Dialoge prüfen*): Claude compares the spoken lines of a chapter with the voice profiles of its characters and lists lines that do not fit their speaker as findings of the chapter.
- **Whole-book review** (*Gesamtprüfung*): Claude reads the full manuscript for contradictions, timeline errors, knowledge errors and open threads; plus the chapter checks, style per chapter and recurring phrases across the book.
- **Decision cards**: whole-book findings come with two or three ways to resolve them; pick one or write your own, and Claude fixes the chapter that way.
- **Auto-fix**: turns findings into located edit proposals, also across several chapters. You see each change as a diff and accept or reject it; after accepting, a check verifies that the problem is gone.

## Where to find it

- Chapter view → tool **Check** (*Prüfung*) in the rail right of the editor, with **Check text** (*Text prüfen*), **Check against state** (*Gegen den Stand prüfen*) and **Check dialogue** (*Dialoge prüfen*).
- Chapter view → the editor **Chapter text** (*Kapiteltext*): marks, the findings strip and the style deviation chart beside the paragraph at the cursor.
- Chapter view → tool **Editorial review** (*Lektorat*) in the rail.
- Chapter view → **Logic errors from the whole-book check** (*Logikfehler aus der Gesamtprüfung*) at the top of the **Check** tool (its tab shows how many are open), with the decision cards and **Fix error** (*Fehler beheben*).
- Project page → tab **Whole book** (*Ganzes Buch*) in the area **Check** (*Prüfen*): **Full book review** (*Gesamtprüfung*), **Editorial review of all chapters** (*Lektorat aller Kapitel*), **Open plot threads and setups** and the fix queue **Fixes** (*Korrekturen*).
- **Chapters** (*Kapitel*) tab: a badge per chapter with the number of open logic errors.

## How to use it

1. **Chapter check.** In the chapter view, open **Check** and click **Check text**. For each finding: click a suggested replacement to apply it, **Show in text** (*Im Text zeigen*), **Add to dictionary** (*Ins Wörterbuch*) for correct words, or **Ignore** (*Ignorieren*).
2. **Marks in the editor.** Put the cursor into a marked passage to see the explanation and fix, ignore or dismiss it there.
3. **Style deviation.** Put the cursor into a paragraph; the chart shows how far it is from your profile and why. A deviation can be intended (a fast action scene); even in your own style, about one paragraph in ten is shaded.
4. **Editorial review.** Open **Editorial review**, click **Measure chapter** (*Kapitel messen*) (free), and if you want Claude's view, **Editorial comment from Claude** (*Lektoratskommentar von Claude*). Click a passage to select it in the text. **Use as feedback** (*Als Feedback übernehmen*) or **Use all findings as feedback** copies findings into the **Revise** field.
5. **Editorial comments for all chapters.** In **Whole book**, click **Review all chapters** (*Alle Kapitel lektorieren*) under **Editorial review of all chapters**. Only chapters without a current comment are sent, as one batch at half the price; it usually arrives within an hour (at most 24 hours) and waits in the background, so you can leave the page. **Stop** cancels the wait; the next run picks up the same batch without paying again. Afterwards each chapter's **Editorial review** tool shows its comment after **Measure chapter**.
6. **Whole-book review.** In **Whole book**, click **Start full review** (*Gesamtprüfung starten*). Keep **Logic review with Claude** (*Logik-Prüfung mit Claude*) on for continuity or switch it off for a free run of the local checks only. **Batch (half price)** (*Batch (halber Preis)*) is ticked by default: the logic review then costs about 0.15 to 0.75 USD depending on book length and usually arrives within an hour (at most 24 hours); it waits in the background, and a cancelled batch review is picked up by the next one of the same text. Untick it when you need the result right away, at twice the price; this browser remembers your choice.
7. **Decide findings.** Open the chapter with the badge. Each logic error shows **How should this be resolved?** (*Wie soll das aufgelöst werden?*): pick an option or write **Or your own decision …**, then **Fix with this decision** (*Mit dieser Entscheidung beheben*). If it is deliberate, click **Intended** (*Ist so gewollt*).
8. **Auto-fix.** Instead of revising the whole chapter, click **Propose fix** (*Korrektur vorschlagen*), optionally with an instruction. Review the diff, edit the text if needed, then **Accept fix** (*Korrektur übernehmen*) or **Reject** (*Verwerfen*). The result shows **Checked: resolved** or that it needs another try.
9. **Many findings at once.** In **Whole book** → **Fixes**, click **Propose all (n)** (*Alle vorschlagen*). From a certain number of findings they run as a batch at half price, usually within an hour. Then click **Review** (*Prüfen*) to open each proposal in its chapter.
10. **Dialogue check.** Give the characters who speak a [voice profile](story-bible.md). Then open **Check** in a chapter and click **Check dialogue** (*Dialoge prüfen*; one Claude call). Lines that do not fit are marked in the text and listed at the top of the **Check** tool with the badge **voice** (*Stimme*); fix them, propose a fix or click **Intended**.

## Example

The whole-book review reports: "Chapter 14: Mara recognises the stranger's voice, but she never heard it before (chapter 6 says she was unconscious)". The decision card offers: "Mara was only half unconscious in chapter 6", "Mara recognises the ring, not the voice", or your own. You choose the second option and click **Fix with this decision**. Claude proposes a two-sentence change in chapter 14; you accept the diff, and the verification confirms the contradiction is resolved. The chapter goes back to review and needs your approval again.

## Tips and limits

- If **Fixes** says that Claude does not find the results of the last batch, for example because an older backup was restored or the API key belongs to another workspace, put the old key back if you changed it and click **Propose all** (*Alle vorschlagen*) again: if Claude still has the results, they are used at no new cost.
- A very long book (more than about 200,000 tokens of text and Bible) is reviewed in parts and then merged into one report; the report looks the same. Contradictions between parts are found through the passages each part flags, so a contradiction in a detail no part flagged can slip through.
- LanguageTool runs in Docker. If it is not reachable, spelling and grammar are skipped with a note; start Docker Desktop and restart BookForge.
- Save changes in the editor before accepting a fix: fixes apply to the saved text. If an accepted chapter still holds text you have not saved, reopen it (**Reopen**, *Wieder öffnen*) and save first; if later chapters rule that out, copy your text and reload the page. BookForge asks about unsaved notes only if the fix changes the open chapter. If the text changed after a proposal, propose again.
- The info icon under **Logic errors from the whole-book check** says what **Fix error** and **Propose fix** do.
- You can leave the page while a full book review starts: when you come back you see its progress, its report or its error.
- Fixing an error reopens an accepted chapter; it has to pass the automatic check and your review again.
- The dialogue check only knows characters with a voice profile that the chapter names. It never changes text by itself, and a line you marked as intended is not reported again.
- Located fixes are not available in translation projects.
- The editorial batch skips chapters whose comment matches the current text. A chapter whose answer failed or whose text you changed while the batch ran keeps no new comment; run the batch again for it.
- Findings from simulated beta readers can be added as issues for the auto-fix; see [Beta readers](beta-readers.md).
- For a fully automatic loop of checks and rewrites on one chapter, see [Autopilot](autopilot.md).

Technical spec: [Per-chapter checks](../features/checks.md)
Technical spec: [Editor insight](../features/editor-insight.md)
Technical spec: [Editorial craft review](../features/craft.md)
Technical spec: [Whole-book check and export](../features/export.md)
Technical spec: [Auto-fix](../features/autofix.md)
