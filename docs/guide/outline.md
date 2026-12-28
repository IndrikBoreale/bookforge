<!--
readme:
- section: plan
  order: 50
  name: Book outline and length
  text: Claude proposes a chapter outline from the script, and you edit, add and reorder chapters.
    Pin the chapters you like, and a new proposal rewrites only the others. Word and chapter limits
    plus a word target per chapter keep the book at the length you plan.
  links: '[Spec](docs/features/outline.md)'
- section: plan
  order: 60
  name: Plot threads and setups
  text: Tracks open plot threads and foreshadowing with their planned payoff chapter, so nothing is
    forgotten by the end of the book.
  links: '[Spec](docs/features/outline.md)'
- section: write
  order: 70
  name: Expand short chapters
  text: 'A chapter below its word target can be lengthened with one click: Claude deepens its scenes
    without changing the plot.'
  links: '[Spec](docs/features/outline.md)'
- section: check
  order: 70
  name: Story matrix
  text: 'In the book plan, one table shows the whole book: how often each character is named in each
    chapter, how every plot thread runs from opening to resolution, and which setups are paid off;
    setups whose payoff is overdue are marked red. It appears with the book plan, and Claude plans its
    threads and setups again on request.'
  links: '[Spec](docs/features/story-overview.md)'
-->

# Outline, plot threads and story matrix

The outline (book plan) is the chapter-by-chapter plan of the whole book. Plot threads and setups track what the story promises the reader, and the story matrix shows on one screen who appears where and whether every promise is kept.

## What it does

- **Outline**: per chapter a title, point of view, goal, key events, notes and a word target. Claude derives it from the script and only fills gaps from the Story Bible, genre and target length.
- **Length and requirements**: minimum and maximum words for the book and per chapter, and the number of chapters, for example from a publisher. The outline and the drafts follow them.
- **Plot threads** (*Handlungsfäden*): storylines with the chapters where they open and resolve and their status (opened, developed, resolved). After each approved chapter Claude records developments and suggests new threads.
- **Setups and foreshadowing** (*Vorausdeutungen*): hints planted in the text with the chapter where they are planted and paid off. Open setups are flagged in the whole-book review and before export.
- **Story matrix** (*Story-Matrix*): one table with every chapter as a column: how often each character is named, how each plot thread runs, which setups are planted and paid off. Overdue payoffs are red. It appears as soon as there is an outline and shows Claude's proposals pale until you confirm them.
- **Expand chapter**: lengthens a chapter below its word target by deepening its scenes without changing the plot. Claude aims for the target up to 15 % more, but not above your maximum of words per chapter. It cannot count words exactly: if the chapter is still a little short, the button stays and you can expand it again.

## Where to find it

- Project page → tab **Outline** (*Buchplan*) in the area **Plan** (*Planen*): from top to bottom the card **Length and requirements** (*Umfang und Vorgaben*), the outline editor, the **Story matrix** with **Regenerate story matrix** (*Story-Matrix neu generieren*), **Plot threads** and **Setups and foreshadowing**. The cards for requirements, threads and setups start closed once they are filled in; the heading says how many there are. Click it to open them; BookForge remembers that.
- Chapter view → the button **Expand chapter** (*Kapitel erweitern*) below the editor, shown when a chapter is shorter than its target.
- Chapter view → the **Briefing for this chapter** lists the threads and setups that are due; see [Writing chapters](chapters.md).

## How to use it

1. Analyse the script first ([Script and script review](script.md)); the outline needs it.
2. Optionally fill in **Length and requirements**: at least / at most words in the book, words per chapter, number of chapters. Empty fields mean Claude decides.
3. Choose **Number of chapters** (*Anzahl Kapitel*, or *automatisch*) and a **Word target** (*Wortziel*), write **Wishes for the outline** (*Wünsche zum Buchplan*) such as "a twist in the middle, an open ending", and click **Propose outline with Claude** (*Buchplan von Claude vorschlagen lassen*).
4. Edit the chapters: change title, **Point of view** (*Perspektive*), **Goal of the chapter** (*Ziel des Kapitels*), **Key events** (*Schlüsselereignisse*) and **Notes** (*Notizen*); reorder with **Move up** / **Move down**, add with **Insert below** (*Darunter einfügen*) or **Add chapter** (*Kapitel hinzufügen*). Save.
5. Not happy with some chapters? Click **Pin** (*Fixieren*) on those you want to keep, or **Pin all** (*Alle fixieren*) and release single ones, then **Propose outline with Claude** again. Claude writes only the chapters that are not pinned.
6. Look at the **Story matrix**: it is filled from the outline and the plot threads and setups Claude proposed with it. To have them planned again, for example after you changed the outline, write **Wishes for the story matrix** (*Wünsche zur Story-Matrix*) if you have any and click **Regenerate story matrix**.
7. Review **Plot threads** and **Setups and foreshadowing**, which open by themselves while proposals wait: confirm or delete proposals, adjust the chapters for opening, resolving, planting and payoff, or leave them empty (flexible). Add your own with **Add thread** (*Faden hinzufügen*) and **Add setup** (*Vorausdeutung hinzufügen*).
8. While you write, check the **Story matrix**: click a chapter number to jump into it; red marks show setups whose payoff is overdue.
9. If a chapter ends up too short, open it and click **Expand chapter**; the automatic check and your own review are needed again afterwards.

## Example

A publisher asks for 80,000 to 90,000 words in 24 to 30 chapters of at most 4,000 words. You enter these limits, let Claude propose 27 chapters, and the length summary shows "Planned: 86,400 words in 27 chapters". In chapter 4 your heroine finds a broken compass; you add it as a setup "the compass points to the hidden city" with payoff in chapter 22. When you reach chapter 22, its briefing reminds you; if you forget, the story matrix shows the setup red from chapter 23 on and the export preflight lists it.

## Tips and limits

- **Pinned** (*Fixiert*) chapters keep their content, word target and number in a new proposal. You can still edit, move and delete them yourself. Approved chapters always stay, and in a plot variant those shared with the original. Because Claude does not write kept chapters again, a proposal with many pins costs less; Claude still reads them so that the new chapters fit. Changes you have not saved are saved before Claude starts.
- If all chapters are pinned, there is nothing to plan: release one or raise **Number of chapters**.
- **Propose outline** replaces the chapters that are not pinned and the unconfirmed planned threads and setups; confirmed ones are kept, and so are proposals that belong to chapters already written. Claude knows what is kept and does not propose it again. Of what is kept, only unconfirmed proposals get a new planned chapter for their resolution or payoff that fits the new outline; if you want to keep a chapter you chose, confirm the entry first. **Regenerate story matrix** never changes the outline itself.
- **Regenerate story matrix** needs an outline and is locked until there is one, and while the outline has unsaved changes. It replaces unconfirmed planned proposals and keeps confirmed threads and setups. It costs one Claude call; showing the matrix costs nothing.
- In the matrix a dashed box means that the outline names the character in a chapter that has no text yet. A chapter number without a link is planned but not created.
- The resolution of a thread cannot come before it opens, and a payoff cannot come before its setup is planted.
- If you reopen a chapter, change it and approve it again, only the new text counts: a setup the old text paid off is open again unless the new text pays it off too, and the unconfirmed proposals from the old text are replaced. Proposals that a later chapter has already developed, resolved or paid off stay, and so do threads planned from the script.
- If you delete a chapter that was already approved (**Delete chapter**, *Kapitel löschen*), the threads it resolved and the setups it paid off are open again, and its unconfirmed proposals go. Threads and setups you added or confirmed stay. So does a status you set yourself, unless the deleted chapter did the same: if you marked a thread as resolved and the chapter resolved it too, it is open again.
- Each outline entry becomes a chapter with **Create chapters from the outline** in the **Chapters** tab; see [Writing chapters](chapters.md).
- **Unsaved changes** (*Ungespeicherte Änderungen*): if you leave the tab with changes to the outline, the length limits, a thread or a setup that are not saved yet, BookForge asks. **Save and leave** (*Speichern und verlassen*) saves all of them, **Discard** (*Verwerfen*) drops them, **Stay** (*Bleiben*) keeps you on the page. If a part cannot be saved, you stay with that input and see why, e.g. a new thread without a title. Your instructions for **Propose outline** are not saved and do not count.
- While you edit a proposed thread or setup and have not saved it, **Propose outline** and **Regenerate story matrix** say so before they replace it. Both lists take no input until the new proposals are there.
- You can edit several threads and setups at once. **Edit** (*Bearbeiten*) on another entry keeps the open one if you changed something in it.
- Translation projects have no outline of their own.

Technical spec: [Outline](../features/outline.md)
Technical spec: [Story overview](../features/story-overview.md)
