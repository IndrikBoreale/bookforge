<!--
readme:
- section: plan
  order: 70
  name: Timeline and character state
  text: Every chapter gets an in-story time and records where characters are, what they know, carry
    and suffered. Claude proposes the changes after each approval; you confirm them.
  links: '[Spec](docs/features/timeline.md)'
- section: plan
  order: 75
  name: Relationship graph and places
  text: Shows how the characters stand to each other at the end of any chapter and lists the places
    of the book with the chapters that name them. Claude proposes new and changed relationships
    after each approval; you confirm them.
  links: '[Spec](docs/features/relations.md)'
-->

# Timeline and character state

The timeline records when each chapter takes place in the story world and how characters, places and items change: where they are, what they know, what they carry and what happened to them. Claude uses the state at the end of the previous chapter when writing the next one.

## What it does

- **Time per chapter**: an in-story time ("Day 3, evening"), a duration and the events of the chapter.
- **Changes per chapter**: for each character or element the new **Location** (*Ort*), **Condition** (*Zustand*), **Knowledge and secrets** (*Wissen und Geheimnisse*), **Possessions** (*Besitz*), **Relationships** (*Beziehungen*) and **Magic/tech** (*Magie/Technik*).
- **Proposals after approval**: after each approved chapter Claude proposes the time and the changes; you confirm or correct them.
- **Timeline from the script**: Claude orders the events of the script chronologically; events with a chapter number become a proposed time for that chapter.
- **Check against state**: compares a chapter with the state at the end of the previous chapter and reports conflicts in knowledge, location, travel time, injuries and possessions.

- **Relationships** (*Beziehungen*): a graph of the characters that you step through chapter by chapter. Blue lines join characters who are close or allied, dashed orange lines those in conflict, grey lines work and other ties. The list below holds every relationship with its kind, a short description and the chapter it applies from.
- **Places** (*Orte*): every confirmed place of the Story Bible with the chapters whose text names it.

## Where to find it

- Project page → tab **Timeline** (*Zeitlinie*) in the area **Plan** (*Planen*). Switch the **View** (*Ansicht*) between **By chapter** (*Nach Kapitel*) and **By character or element** (*Nach Figur oder Element*). The panel **Timeline from the script** (*Zeitlinie aus dem Script*) is on the same tab.
- The cards **Relationships** (*Beziehungen*) and **Places** (*Orte*) are at the top of the same tab.
- Chapter view → tool **Check** (*Prüfung*) in the rail right of the editor contains **Check against state** (*Gegen den Stand prüfen*).
- Chapter view → the **Briefing for this chapter** shows where the chapter's characters stand at its start.

## How to use it

1. Open **Timeline**. In **Timeline from the script**, click **Create from script** (*Aus dem Script erstellen*). Edit, reorder (**Move up** / **Move down**) and add events (**Add event** (*Ereignis hinzufügen*)), then confirm them. Confirmed events are kept when you create it again. If your script says nothing about time, one confirmed event with a time is enough to create the chapters from the outline.
2. After you approve a chapter, open the chapter in **By chapter** view. Claude's proposal shows the time and the changes; use **Create proposal** (*Vorschlag erstellen*) if none is there yet.
3. Correct what is wrong and click **Confirm all** (*Alle bestätigen*). Only fill in what changes in this chapter; empty fields keep the earlier state.
4. Add a missing change with **Add change** (*Änderung hinzufügen*), choosing the character or element.
5. Use **Show state** (*Stand anzeigen*) to see the full state at the end of a chapter.
6. Before you approve a new chapter, run **Check against state** in the chapter's **Check** tool. Fix real conflicts, for example with **Propose fix** (*Korrektur vorschlagen*); see [Checks and review](checks-and-review.md).
7. In **Relationships**, confirm Claude's proposals after an approval, one by one or with **Confirm all … proposals** (*Alle … Vorschläge bestätigen*). For a book that is already written, click **Suggest from the chapter summaries** (*Aus den Zusammenfassungen vorschlagen*, one Claude call).
8. Add your own with **Add relationship** (*Beziehung hinzufügen*). When a relationship changes, add another entry for the same two with the chapter of the change; choose the kind **ended** (*beendet*) when it is over.
9. Move the slider to see any chapter. Click a character to see only their relationships, with the kind written at each line.
10. Open **Places** and click a chapter number to go to that chapter.

## Example

In chapter 5 Lena is stabbed in the left arm, and she learns that her brother is the traitor. You confirm the proposed changes: condition "wound on the left arm, bandaged", knowledge "knows that Tom betrayed the guild". In chapter 6 Claude writes the arm as still hurting, and Lena does not trust Tom. If a draft has her climbing a wall with both arms on the next morning, or travelling 300 km in one hour, **Check against state** reports it.

In **Relationships**, Lena and Tom are "friendship" from chapter 1 and "enmity, betrayed the guild" from chapter 5. Move the slider from 4 to 5 and the blue line between them turns into a dashed orange one.

## Tips and limits

- The graph shows confirmed relationships only, at most one per pair and chapter. Claude does not read it when writing; for that, use the **Relationships** field of a character's state.
- **Suggest from the chapter summaries** replaces open proposals, never confirmed relationships. A chapter you delete or rewrite while Claude is still reading is left out.
- If you leave the tab with an unsaved relationship, time, change or script event, BookForge asks: **Save and leave** (*Speichern und verlassen*), **Discard** (*Verwerfen*) or **Stay** (*Bleiben*).
- While you edit a proposed relationship and have not saved it, **Suggest from the chapter summaries** asks before your text is replaced.
- **Create proposal** (*Vorschlag erstellen*) for a chapter and the timeline from the script ask in the same way before they replace a proposed change or event you are editing. Confirmed ones and the time of a chapter stay, so nothing is asked about them. The list takes no input until the new proposals are there.
- You can edit several entries at once: **Edit** (*Bearbeiten*) on another one, or a look at the view **By character or element** (*Nach Figur oder Element*), keeps what you typed.
- In a series, each volume has its own relationships.
- The state only knows what you confirmed; unconfirmed proposals do not reach later chapters.
- **Check against state** needs a confirmed state or time in an earlier chapter.
- If the script does not contain enough time references, the timeline from the script stays empty or partial; set the times yourself.
- In a volume of a series, a character keeps its states when it moves to the series Bible. If earlier chapters lost them in an older version of BookForge, click **Create proposal** in each of these chapters and confirm the result.
- Translation projects have no timeline of their own.

Technical spec: [Timeline](../features/timeline.md)
Technical spec: [Relationships and places](../features/relations.md)
