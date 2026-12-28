<!--
readme:
- section: write
  order: 95
  name: Plot variants
  text: Branches the book from a chapter on, so you can write another turn of the story with all the
    usual tools while the original stays as it is, and
    compare both versions chapter by chapter. Changes of the original before that chapter are taken over
    on a click. In the end you adopt a variant into the original, with a preview and backups of both
    versions, or discard it after a backup. All of this runs locally,
    without Claude.
  links: '[Spec](docs/features/variants.md)'
-->

# Plot variants

Try another turn of the story without risking the one you have: a plot variant is a second version of your book from a chapter of your choice on.

## What it does

- Copies the book from the chapter you choose. The chapters before it are the same in both versions and locked in the variant.
- From that chapter on, the variant keeps the outline, chapter titles and notes. Scene plans, texts, summaries, timeline and relationships start empty, plot threads and setups go back to where they stood before. A thread status you set yourself stays.
- Copies the cover. You can change it in the variant; adopting the variant keeps the original's.
- Copies the Story Bible whole. Entries that do not fit the new turn stay until you remove them.
- Gives you every tool of BookForge in the variant: outline, scene plans, drafts, checks, reviews, export and backups.
- Compares a variant with the original, chapter by chapter from the branch on: the plan side by side, and on request the texts and the beta reader reports both versions already have.
- Shows when the original has changed a shared chapter, and takes it over on a click.
- Adopts a variant: its chapters replace the original's from the branch on. A preview shows what that means, and both versions are backed up first.
- Discards a variant you no longer need, after a backup.
- Never touches the original until you adopt a variant. In a series, the variant reads the shared settings, the recap and the series Bible, and never changes them.

Creating, comparing, updating, adopting and discarding run locally and cost nothing. Writing in a variant costs as much as in any other project and counts towards the original's budget.

## Where to find it

- Project page → tab **Variants** (*Varianten*) in the area **Write** (*Schreiben*): card **Plot variants** (*Handlungsvarianten*) with all versions of the book, and below it **New variant** (*Neue Variante*).
- An open variant shows a banner above its tabs with links to the original and to **All versions** (*Alle Fassungen*).
- **Compare with the original** (*Mit dem Original vergleichen*): in the row of each variant in the **Variants** tab, and in the banner of an open variant. The comparison opens below the list of versions.
- **Adopt** (*Übernehmen*): in the row of each variant, next to the comparison. The preview opens below the list of versions.
- **Discard** (*Verwerfen*): in the row of each variant, next to the comparison.
- **Take over from the original** (*Vom Original übernehmen*): in the card **Plot variants**, only when the original has changed a shared chapter. The banner of an open variant names these chapters too.
- Variants do not appear in the project list on **Projects** (*Projekte*).

## How to use it

1. Approve every chapter that both versions share. The variant can start at any of them, or at the chapter after the last approved one.
2. Open **Variants**, enter a **Name of the variant** (*Name der Variante*) and choose the chapter under **Branches at** (*Zweigt ab bei*).
3. Click **Create variant** (*Variante anlegen*). The variant opens in its **Chapters** (*Kapitel*) tab.
4. Adjust the **Outline** (*Buchplan*) from the branch on, or let Claude propose it again; the shared entries stay as they are. Chapter titles and notes are copies of the original's: change them in the chapter.
5. Go through the **Story Bible** and remove or change what the new turn no longer needs.
6. Write the chapters as usual. Switch between the versions in the **Variants** tab.
7. Click **Compare with the original** to see both versions side by side. Chapters whose plan differs are open and marked **plan differs** (*Plan abweichend*); chapters with the same plan are folded. A chapter that only one version has says so.
8. **Show texts** (*Texte zeigen*) loads both texts of a chapter; **Mark differences** (*Unterschiede markieren*) highlights what is not the same. **Show reports** (*Berichte zeigen*) at the end loads the beta reader reports.
9. If you change a shared chapter in the original and approve it again, the **Variants** tab names it. Click **Take over from the original** to copy it into the variant with all versions, its summary, timeline, states, relationships and outline entry. Then check whether your own chapters still fit.
10. Click **Adopt** when the variant is the better book. The preview lists the chapters of the original that are replaced, what the original changed since the branch, and Story Bible entries that go. Nothing has happened yet: **Adopt now** (*Jetzt übernehmen*) backs up both versions, takes the chapters over and deletes the variant. You land on the original, where a notice names both backups.
11. Click **Discard** when you no longer need a variant, and confirm. It is backed up first; the tab then shows where the backup is. If the variant was open, you land on the original.

## Example

Chapter 12 of your novel ends with Mara betraying Jonas. You wonder whether she should flee instead. In **Variants** you enter "Mara flees", choose chapter 12 and click **Create variant**. Chapters 1 to 11 are there and locked, chapter 12 has its title and notes but no text. You rewrite its notes, plan the scenes and write chapters 12 to 14. The original still has its own chapters 12 to 20. **Compare with the original** then shows chapter 12 with both notes, and **Show texts** puts Mara's betrayal next to her flight. Later you correct a date in chapter 5 of the original: the variant says that chapter 5 has changed, and **Take over from the original** brings the correction in. In the end you like the flight better: **Adopt** shows that chapters 12 to 20 of the original will be replaced, and **Adopt now** makes "Mara flees" the book. Had you preferred the betrayal, you would **Discard** the variant instead.

## Tips and limits

- In a variant, book-wide search and replace and renaming a Bible entry change only the chapters from the branch on.
- The comparison pairs chapters by their number. If you insert or move a chapter in one version, the chapters after it stand next to different ones.
- The comparison only reads: it makes no new beta reader report and does not judge which version is better. Reports are not copied into a variant, so a variant has one only after its own reading run in **Beta readers** (*Testleser*).
- The mark **plan differs** is about the outline entry, title and notes. Whether a text exists is shown by its word count.
- To change a shared chapter, change it in the original. The variant keeps its state until you take the change over; nothing happens by itself.
- Taking over needs every changed chapter approved in the original. A chapter deleted there stays in the variant and holds the update back until the original has it again.
- Only a changed text, title, note, scene plan or outline entry is reported. A change of the summary or timeline alone is not; it comes along with the chapter's next change.
- Your own chapters, plot threads, setups and Story Bible stay as they are when you take chapters over. New Bible entries of the original come along only if the timeline or relationships of those chapters need them; entries you removed stay removed.
- Taking over and adopting wait until no job runs in either version, discarding until none runs in the variant. Right after an approval BookForge still works for a moment (backup, summary, plot threads, timeline, relationships, learning). If you are told so, wait briefly and click again; you need not change anything.
- Adopting needs every chapter before the branch approved in the original, and no editor's file waiting for your decision in either version.
- After adopting, these stay the original's: the chapters before the branch, project settings, dictionary, marketing texts, script and files in the `export` folder. Plot threads, setups, book review and beta reader report come from the variant; if it has no review or report, the original's go, because they describe the replaced chapters.
- A Story Bible entry changed in only one version keeps that change; changed in both, the variant's counts. New entries the original got for replaced chapters go and are listed.
- In a series, confirmed entries of the adopted, approved chapters join the series Bible. Series entries from replaced chapters stay and are listed; remove them on the series page if nothing uses them.
- A translation is not changed. It still has the replaced chapters, so translate the new ones again.
- Other variants of the book stay. If they branch later, they show the adopted chapters as changes of the original.
- To undo an adoption, import both backups on the **Projects** page: first the original, replacing the book, then the variant. Entries that joined the series Bible stay there.
- To get a discarded variant back, import its backup on the **Projects** page. Its costs still count towards the original's budget.
- There are no variants of variants and none of translations, and a variant cannot be translated.
- Nothing is learned from a variant: its chapters create no style rules, no style examples and no training pairs.
- While a book has variants, it cannot join or leave a series, and its series cannot be deleted.
- A variant has its own backups. A backup restored as a copy becomes another variant of the same book. A variant never replaces a book that has variants. On another computer, import the original as well; the order does not matter. If the series Bible there lacks an entry the variant has timeline states, relationships or appendix texts for, the entry is added to the variant's own Story Bible and listed after the import.
- The original's **Costs** (*Kosten*) list its variants; the total already contains them.

Technical spec: [Plot variants](../features/variants.md)
