<!--
readme:
- section: check
  order: 130
  name: Simulated beta readers
  text: Reader personas from your target audience read the book and report where it gets boring or
    confusing, which characters don't work and whether the twists and the ending land, with an engagement
    curve per reader.
  links: '[Spec](docs/features/beta-readers.md)'
-->

# Beta readers

Simulated beta readers are reader personas from your target audience. They read the approved chapters in order, without spoilers, and report how reading feels: where it drags, where they are confused, which characters work, whether the twists and the ending land, and where they would stop reading.

## What it does

- **Personas**: up to a fixed number of readers with name, age group, portrait, reading habits, genre expectations, focus (plot, characters, worldbuilding, romance, action), pet peeves and patience. Claude can suggest them from the genre and your KDP texts.
- **Reading run**: every active persona reads the approved chapters and reacts per chapter with an engagement score, findings and whether they read on.
- **Report**: an engagement curve per reader, verdicts (would recommend, would buy the next book), a twist check, character verdicts, the ending and the top findings.
- **Per chapter**: the reactions of all readers to this chapter, with the option to turn findings into issues for the auto-fix.

## Where to find it

- Project page → tab **Beta readers** (*Testleser*) in the area **Check** (*Prüfen*): **Reader personas** (*Leser-Personas*), **Reading run** (*Leserunde*) and **Report** (*Bericht*).
- Chapter view → **More tools** (*Weitere Werkzeuge*) in the rail right of the editor → **Beta readers** (*Testleser*), with **Reader findings** (*Befunde der Leser*) for this chapter.

## How to use it

1. Approve at least the first chapters; readers only read approved chapters.
2. Open **Beta readers** and click **Suggest readers** (*Leser vorschlagen*), or **Add persona** (*Persona hinzufügen*) to describe one yourself. Edit, **Deactivate** (*Deaktivieren*) or delete personas as you like.
3. Under **Reading run**, choose the **Model** (*Modell*) and the **Scope** (*Umfang*): **Whole book** (*Ganzes Buch*), **Sample (first chapters)** (*Leseprobe (erste Kapitel)*) like Amazon's "Look Inside", or **Only changed chapters** (*Nur geänderte Kapitel*).
4. Click **Start reading** (*Lesen starten*). The run works in the background in three phases: reader recaps, reading the chapters, overall report.
5. Read the **Report**: the **Engagement curve** (*Spannungskurve*) shows where readers lose interest; **stops in chapter …** marks where a reader would put the book down.
6. Open a chapter with a dip, look at the **Beta readers** panel and click **Add as issue** (*Als Problem übernehmen*) for findings you agree with. They appear in the fix queue; see [Checks and review](checks-and-review.md).
7. After revising, run again with **Only changed chapters** to save cost.

## Example

Your fantasy novel targets young adult readers. Claude suggests four personas, among them "Jule, 16, reads fast, hates long descriptions, patience: low". The report shows that Jule's engagement drops from 8 to 4 in chapters 5 and 6 and that she stops in chapter 6; two other readers mark the same chapters as "boring". The findings quote a three-page description of the city's history. You add them as issues, shorten the passage, and rerun the changed chapters: Jule now reads on.

## Tips and limits

- The results are a hypothesis about readers, not a replacement for real beta readers.
- Scores are only comparable within one run.
- If you leave the tab while a persona you add or edit is not saved, BookForge asks: **Save and leave** (*Speichern und verlassen*), **Discard** (*Verwerfen*) or **Stay** (*Bleiben*).
- **Suggest new readers** (*Neue Leser vorschlagen*) replaces the one you are editing as well; the question says so if your changes are not saved.
- A whole-book run with several personas is one of the more expensive actions; the estimate is shown before the start. Unchanged chapters reuse earlier recaps.
- Findings whose passage is no longer in the text cannot be added as issues.
- If a run fails because the overall report could not be written, the panel says why. Start the run again; chapters already read are reused with the scope **Only changed chapters** (*Nur geänderte Kapitel*).
- If the panel says that Claude does not find the job, for example because an older backup was restored or the API key belongs to another workspace, put the old key back if you changed it and start the same run again: if Claude still has the results, they are used at no new cost. Otherwise the run is made anew, which costs money again.

Technical spec: [Beta readers](../features/beta-readers.md)
