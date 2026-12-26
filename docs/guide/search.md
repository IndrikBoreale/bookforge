<!--
readme:
- section: write
  order: 90
  name: Search, replace and rename
  text: Finds a word or phrase in every chapter and replaces it throughout the book. Renaming a
    Story Bible entry changes the name in all chapters, summaries, plans and the timeline at once.
  links: '[Spec](docs/features/search.md)'
-->

# Search, replace and rename

Find every place a word or name appears in your book, replace it in the chapters you choose, or rename a character, place or term everywhere at once.

## What it does

- **Search** (*Suchen*): lists every occurrence in the current text of all chapters, with a little context and the chapter's status. A click on a hit opens the chapter at that place.
- **Replace** (*Ersetzen*): replaces the found text in the chapters you tick. Every changed chapter gets a new version, so you can compare or go back in the chapter's versions.
- **Rename** (*Umbenennen*): changes the name of a Story Bible entry in the entry itself, in every chapter text (including the genitive, such as "Maras"), and in summaries, notes, scene plans, the outline, plot threads, setups, the timeline, the other Bible entries, the project description, the KDP texts, and your own texts for the appendices and the content notes page.
- Everything runs on your computer: no Claude call, no cost.

## Where to find it

- Project page → tab **Search** (*Suche*) in the group **Write** (*Schreiben*), or `Ctrl+K` → **Search the book** (*Im Buch suchen*).
- Project page → tab **Story Bible** → **Rename** (*Umbenennen*) on an entry.

## How to use it

1. Open **Search**, type the word or phrase and click **Search** (*Suchen*). Untick **Whole words only** (*Nur ganze Wörter*) to find parts of words, tick **Match case** (*Groß-/Kleinschreibung beachten*) to tell "Rose" from "rose".
2. Check the hits. Untick the chapters you want to leave unchanged.
3. Type the new text into **Replace with** (*Ersetzen durch*) and click **Replace in N chapters** (*In N Kapiteln ersetzen*). Confirm the question.
4. To rename a character, open **Story Bible**, click **Rename** (*Umbenennen*) on the entry, type the **New name** (*Neuer Name*), optionally tick **Keep the old name as an alias** (*Alten Namen als Alias behalten*), and click **Rename everywhere** (*Überall umbenennen*).

## Example

Your heroine "Mara" should be called "Lena". In the Story Bible you click **Rename** on Mara and type "Lena". "Mara stieg hinauf. Maras Lampe brannte." becomes "Lena stieg hinauf. Lenas Lampe brannte." in every chapter, and the chapter summaries, the timeline ("Mara wird verwundet") and Jonas's description ("Maras Bruder") change too. A word like "Maraton" stays as it is.

## Tips and limits

- Approved chapters are changed as well, but **lose their approval**: run the check again and approve them. The confirmation lists which chapters are affected.
- The search text is taken literally; wildcards and regular expressions are not supported.
- Rename replaces only the exact name, case-sensitive. Aliases (for example a nickname) stay; rename them with **Search** and **Replace** if needed. The German genitive follows the new name: renaming "Hans" to "Peter" turns "Hans'" into "Peters", and "Peter" to "Klaus" turns "Peters" into "Klaus'"; an apostrophe-s ("Mara's") stays.
- Acknowledgements, **About the author** and the author bio are never changed, because they name real people.
- The script, the library, the series Bible and translations are not changed.
- At most 500 hits are listed; replace still changes every hit in the ticked chapters.

Technical spec: [Search, replace and rename](../features/search.md)
