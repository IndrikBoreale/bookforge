---
readme:
- section: plan
  order: 70
  name: Timeline and character state
  text: Every chapter gets an in-story time and records where characters are, what they know, carry
    and suffered. Claude proposes the changes after each approval; you confirm them.
  links: '[Spec](docs/features/timeline.md)'
---

# Timeline and character state

The timeline records when each chapter takes place in the story world and how characters, places and items change: where they are, what they know, what they carry and what happened to them. Claude uses the state at the end of the previous chapter when writing the next one.

## What it does

- **Time per chapter**: an in-story time ("Day 3, evening"), a duration and the events of the chapter.
- **Changes per chapter**: for each character or element the new **Location** (*Ort*), **Condition** (*Zustand*), **Knowledge and secrets** (*Wissen und Geheimnisse*), **Possessions** (*Besitz*), **Relationships** (*Beziehungen*) and **Magic/tech** (*Magie/Technik*).
- **Proposals after approval**: after each approved chapter Claude proposes the time and the changes; you confirm or correct them.
- **Timeline from the script**: Claude orders the events of the script chronologically; events with a chapter number become a proposed time for that chapter.
- **Check against state**: compares a chapter with the state at the end of the previous chapter and reports conflicts in knowledge, location, travel time, injuries and possessions.

## Where to find it

- Project page → tab **Timeline** (*Zeitlinie*) in the group **Write** (*Schreiben*). Switch the **View** (*Ansicht*) between **By chapter** (*Nach Kapitel*) and **By character or element** (*Nach Figur oder Element*). The panel **Timeline from the script** (*Zeitlinie aus dem Script*) is on the same tab.
- Chapter view → tool **Check** (*Prüfung*) in the rail right of the editor contains **Check against state** (*Gegen den Stand prüfen*).
- Chapter view → the **Briefing for this chapter** shows where the chapter's characters stand at its start.

## How to use it

1. Open **Timeline**. In **Timeline from the script**, click **Create from script** (*Aus dem Script erstellen*). Edit, reorder (**Move up** / **Move down**) and add events (**Add event** (*Ereignis hinzufügen*)), then confirm them. Confirmed events are kept when you create it again.
2. After you approve a chapter, open the chapter in **By chapter** view. Claude's proposal shows the time and the changes; use **Create proposal** (*Vorschlag erstellen*) if none is there yet.
3. Correct what is wrong and click **Confirm all** (*Alle bestätigen*). Only fill in what changes in this chapter; empty fields keep the earlier state.
4. Add a missing change with **Add change** (*Änderung hinzufügen*), choosing the character or element.
5. Use **Show state** (*Stand anzeigen*) to see the full state at the end of a chapter.
6. Before you approve a new chapter, run **Check against state** in the chapter's **Check** tool. Fix real conflicts, for example with **Propose fix** (*Korrektur vorschlagen*); see [Checks and review](checks-and-review.md).

## Example

In chapter 5 Lena is stabbed in the left arm, and she learns that her brother is the traitor. You confirm the proposed changes: condition "wound on the left arm, bandaged", knowledge "knows that Tom betrayed the guild". In chapter 6 Claude writes the arm as still hurting, and Lena does not trust Tom. If a draft has her climbing a wall with both arms on the next morning, or travelling 300 km in one hour, **Check against state** reports it.

## Tips and limits

- The state only knows what you confirmed; unconfirmed proposals do not reach later chapters.
- **Check against state** needs a confirmed state or time in an earlier chapter.
- If the script does not contain enough time references, the timeline from the script stays empty or partial; set the times yourself.
- In a volume of a series, a character keeps its states when it moves to the series Bible. If earlier chapters lost them in an older version of BookForge, click **Create proposal** in each of these chapters and confirm the result.
- Translation projects have no timeline of their own.

Technical spec: [Timeline](../features/timeline.md)
