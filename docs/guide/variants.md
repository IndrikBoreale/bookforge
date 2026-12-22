---
readme:
- section: write
  order: 95
  name: Plot variants
  text: Branches the book from a chapter on, so you can write another turn of the story with all the
    usual tools while the original stays as it is, and
    compare both versions chapter by chapter. Creating and comparing run locally, without Claude.
  links: '[Spec](docs/features/variants.md)'
---

# Plot variants

Try another turn of the story without risking the one you have: a plot variant is a second version of your book from a chapter of your choice on.

## What it does

- Copies the book from the chapter you choose. The chapters before it are the same in both versions and locked in the variant.
- From that chapter on, the variant keeps the outline, chapter titles and notes. Scene plans, texts, summaries, timeline and relationships start empty, plot threads and setups go back to where they stood before.
- Copies the Story Bible whole. Entries that do not fit the new turn stay until you remove them.
- Gives you every tool of BookForge in the variant: outline, scene plans, drafts, checks, reviews, export and backups.
- Compares a variant with the original, chapter by chapter from the branch on: the plan side by side, and on request the texts and the beta reader reports both versions already have.
- Never touches the original. In a series, the variant reads the shared settings, the recap and the series Bible, and never changes them.

Creating and comparing run locally and cost nothing. Writing in it costs as much as in any other project and counts towards the original's budget.

## Where to find it

- Project page → tab **Variants** (*Varianten*): card **Plot variants** (*Handlungsvarianten*) with all versions of the book, and below it **New variant** (*Neue Variante*).
- An open variant shows a banner above its tabs with links to the original and to **All versions** (*Alle Fassungen*).
- **Compare with the original** (*Mit dem Original vergleichen*): in the row of each variant in the **Variants** tab, and in the banner of an open variant. The comparison opens below the list of versions.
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

## Example

Chapter 12 of your novel ends with Mara betraying Jonas. You wonder whether she should flee instead. In **Variants** you enter "Mara flees", choose chapter 12 and click **Create variant**. Chapters 1 to 11 are there and locked, chapter 12 has its title and notes but no text. You rewrite its notes, plan the scenes and write chapters 12 to 14. The original still has its own chapters 12 to 20. **Compare with the original** then shows chapter 12 with both notes, and **Show texts** puts Mara's betrayal next to her flight.

## Tips and limits

- In a variant, book-wide search and replace and renaming a Bible entry change only the chapters from the branch on.
- The comparison pairs chapters by their number. If you insert or move a chapter in one version, the chapters after it stand next to different ones.
- The comparison only reads: it makes no new beta reader report and does not judge which version is better. Reports are not copied into a variant, so a variant has one only after its own reading run in **Beta readers** (*Testleser*).
- The mark **plan differs** is about the outline entry, title and notes. Whether a text exists is shown by its word count.
- To change a shared chapter, change it in the original. The variant keeps the state it was created with.
- There are no variants of variants and none of translations, and a variant cannot be translated.
- Nothing is learned from a variant: its chapters create no style rules, no style examples and no training pairs.
- While a book has variants, it cannot join or leave a series, and its series cannot be deleted.
- A variant has its own backups. A backup restored as a copy becomes another variant of the same book. A variant never replaces a book that has variants. On another computer, import the original as well; the order does not matter. If the series Bible there lacks an entry the variant has timeline states, relationships or appendix texts for, the entry is added to the variant's own Story Bible and listed after the import.
- The original's **Costs** (*Kosten*) list its variants; the total already contains them.

Technical spec: [Plot variants](../features/variants.md)
