<!--
readme:
- section: plan
  order: 40
  name: Story Bible
  text: One knowledge base for characters, places and terms. New names from approved chapters are
    suggested for it, so later chapters stay consistent.
- section: plan
  order: 45
  name: Voice profiles
  text: Describe how a character speaks, or let Claude suggest it from the approved chapters. Claude
    writes dialogue with the profile, and a dialogue check marks lines that do not fit their speaker.
  links: '[Spec](docs/features/voices.md)'
-->

# Story Bible

The Story Bible is the project's knowledge base: characters, places, organizations, items and terms with description and attributes. Claude receives it with every chapter, so names, ages and details stay consistent across the whole book. In a long Bible, a chapter prompt carries only the entries the chapter needs.

## What it does

- Stores entries of five types: **Character** (*Figur*), **Place** (*Ort*), **Organization** (*Organisation*), **Item** (*Gegenstand*) and **Term** (*Begriff*), each with name, aliases, description, attributes and the chapter where it first appears.
- Keeps every name and alias unique within the project, so the check can flag misspelled names.
- Collects proposals: names Claude invents while drafting, and names found in the script, appear as proposals until you confirm them. Rejected proposals are not suggested again.
- Feeds the spell check: every confirmed name is in the project dictionary.
- Keeps chapter prompts short: once the Bible is longer than about 8,000 characters, a chapter prompt carries only the entries named in the chapter's title, notes, scene plan, outline, clarification answers or the end of the previous chapter, the entries new in that chapter, and the entries marked **Always include** (*Immer mitsenden*). The whole-book review and the name extraction still see the whole Bible.

- Holds a **voice profile** (*Stimmprofil*) per character: **Word choice and tone** (*Wortwahl und Ton*), **Address** (*Anrede*), **Typical expressions** (*Typische Ausdrücke*), **Never says** (*Sagt nie*) and **Sample lines** (*Beispielzeilen*). Claude uses it when writing, and the [dialogue check](checks-and-review.md) compares lines with it.

## Where to find it

- Project page → tab **Story Bible** in the area **Plan** (*Planen*).
- **Story Bible** tab → **Add voice profile** (*Stimmprofil anlegen*) below a confirmed character, also in the series entries of a volume.
- Chapter view → **More tools** (*Weitere Werkzeuge*) in the rail right of the editor → **Story bible proposals** (*Vorschläge für die Story Bible*), after a draft; the list opens by itself when you open a chapter with waiting names or further ones arrive, and the tool shows how many.
- **Script** tab → **Names** (*Namen*) in the script review, to add names from the script.
- In a series, the **Series Bible** (*Reihen-Bible*) on the series page; its entries have the same **Always include** checkbox. See [Series and book import](series.md).

## How to use it

1. Open **Story Bible**. Click **Create from script** (*Aus dem Script erstellen*) to let Claude add every missing character, place, organization, item and term from the script as a proposal.
2. Review the proposals. Edit name, **Aliases** (*Aliase*, comma separated), **Description** (*Beschreibung*) and **Attributes** (*Merkmale*, one per line, e.g. "Age: 34"), then confirm them one by one or with **Confirm all … proposals** (*Alle … Vorschläge bestätigen*). Tick **Always include** (*Immer mitsenden*) for main characters and world rules that every chapter must know; such entries show the badge **always in prompt** (*immer im Prompt*).
3. Add entries yourself with **Add entry** (*Eintrag hinzufügen*). Use **Filter by type** (*Typ filtern*) in large books.
4. After each draft, check **Story bible proposals** in the chapter view: confirm or **Reject** (*Verwerfen*) each new name. When you approve the chapter, all remaining proposals are confirmed.
5. If a name was missed, click **Search again** (*Erneut suchen*) in the proposals section.
6. To change a name in the whole book, click **Rename** (*Umbenennen*) on the entry; see [Search, replace and rename](search.md).
7. For characters who speak a lot, click **Add voice profile** (*Stimmprofil anlegen*). Fill it in yourself, or click **Suggest from approved chapters** (*Aus freigegebenen Kapiteln vorschlagen*, one Claude call), correct the result and **Save** (*Speichern*).

## Example

Your protagonist "Jonas Brandt" is also called "the captain" and "JB". Enter both as aliases. When Claude writes "Jonass" in chapter 7, the chapter check flags it with "Did you mean 'Jonas'?". When a new tavern "Zum Grauen Hund" appears in chapter 3, it shows up as a proposal; you add the attribute "Owner: Hella" and confirm it, so every later chapter knows who runs the tavern.

Jonas is dry and brief: under **Word choice and tone** you enter "short sentences, dry humour", under **Never says** "foreign words". When a later draft has him say "Ich würde das präferieren", the dialogue check marks the line.

## Tips and limits

- A voice suggestion needs approved chapters with dialogue near the character. It replaces what is in the form, but nothing is saved until you click **Save**.
- A voice profile applies to the whole series; the override for one volume covers only the description.
- If you leave the tab with an unsaved entry or voice profile, BookForge asks: **Save and leave** (*Speichern und verlassen*), **Discard** (*Verwerfen*) or **Stay** (*Bleiben*). A voice suggestion you have not saved counts as well.
- You can edit several entries at once: **Edit** (*Bearbeiten*) or **Add entry** (*Eintrag hinzufügen*) keeps an open one if you changed something in it, and the one opened last is at the top. Only one new entry can be open. The type filter hides a voice profile you are editing, but keeps what you typed.
- A chapter only gets entries its plan names: mention a returning character in the chapter notes or scene plan, or mark the entry **Always include**.
- Write descriptions as facts Claude must respect ("blind in the left eye since childhood"), not as prose.
- Changing an entry affects only chapters written afterwards; use the whole-book review to find older contradictions. Only **Rename** (*Umbenennen*) also changes the name in chapters already written.
- A name that is already used as a name or alias of another entry is refused; rename one of them first.
- Answers to clarifying questions can be saved straight into the Story Bible; see [Writing chapters](chapters.md).
- Before export, open proposals are listed as a note in the preflight.

Technical spec: [Voice profiles and dialogue check](../features/voices.md)
