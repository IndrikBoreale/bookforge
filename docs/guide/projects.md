<!--
readme:
- section: plan
  order: 10
  name: Genre catalogue
  text: Every project picks one of twelve fiction genres (fantasy, science fiction, crime, thriller,
    horror, romance, feel-good, drama, historical, adventure, humour, children's & YA) with a subgenre,
    optionally mixing in more genres such as fantasy with sci-fi for LitRPG. Each genre and subgenre
    brings a researched default style for tone, worldbuilding and language that you can switch off
    or extend per project; info icons explain every choice.
  links: '[Spec](docs/features/genres.md)'
- section: plan
  order: 20
  name: Genre recipes
  text: 'A style without a genre of its own, such as erotica, mystery, romantasy or space western,
    is one click away: "Your genre is missing?" lists combinations of genre, subgenres, mix-ins and
    spice level and applies them to the project.'
  links: '[Spec](docs/features/genres.md#m92-fiction-genre-catalogue)'
- section: plan
  order: 100
  name: Book info suggestions
  text: After an import or script upload, BookForge suggests author, imprint, acknowledgements and
    similar book info. You accept what fits and dismiss the rest.
  links: '[Spec](docs/features/prefill.md)'
- section: around
  order: 5
  name: Overview with the next step
  text: Every book opens with its next step - upload the script, approve a plan, write, check, export -
    and one button that leads there, next to all chapters with their status and what is waiting for
    your decision. A new book shows the way from the plan to the finished file.
  links: '[Spec](docs/features/guided-ui.md#overview-of-a-book)'
- section: around
  order: 10
  name: Home page and navigation
  text: A home page that continues your last book with its next step and shows all others as covers,
    every book divided into the areas Overview, Plan, Write, Check and Publish, and a `Ctrl+K` command palette that finds pages, chapters and actions such as "Check chapter" or "Export book".
-->

# Projects, genres and settings

Every book is a project. The home page shows your books and creates new ones; the project's settings decide the genre, sentence lengths, naming rules and dictionary that every Claude request follows.

## What it does

- **Home page**: the book you edited last, large and with its next step, then all other books as covers with their state, and your series. At the end, closed at first, key figures across all books (total words, approved chapters, open issues, costs this month) and recent activity.
- **Settings of BookForge**: light or dark theme, language of the interface, context sync and the system status, which tells you whether the API key, LanguageTool and the local style model are reachable. A dot at the entry in the sidebar says that something there needs your attention; a missing API key is also shown on the home page.
- **New**: one button for a new book (title, book language German or English, genre and optionally a style template), a new series, or the import of a project.
- **Genre catalogue**: twelve fiction genres, each with subgenres and researched default guidelines for tone, worldbuilding and language. Genres can be mixed, for example fantasy with science fiction for LitRPG.
- **Genre recipes**: styles without a genre of their own (erotica, mystery, romantasy, space western and more) as ready-made combinations of genre, subgenres, mixed-in genres and spice level. A recipe can also switch off single default rules (erotica needs no happy end, magical realism no price of magic) or add a rule of its own (reverse harem: several love interests).
- **Project settings**: title, short description, target and maximum sentence length, chapter length, naming rules, genre settings and a custom dictionary for the spell check.
- **Context budget**: how much of the earlier book goes into each chapter prompt. The latest chapters go along with their full summary, older ones as one condensed "story so far", so the cost per chapter stays flat as the book grows.
- **Covers**: every book shows its cover, or a placeholder with its title in a colour of its own; how to upload one: [Publishing](publish.md).
- **Overview**: the first page of every book. **Your next step** says what comes next and why, with one button that leads there. Nothing starts or is approved by itself, and every other page stays open to you at any time.
  - Until there is a first chapter, it shows how a book comes together: plan, write, check, publish, with the part you are in.
  - After that, it lists all chapters with their status, and **Waiting for you** with proposed Story Bible entries (for an imported book the link leads to **Review import**), proposed timeline and relationship changes, open findings and suggestions for the book info. Only what is there is listed.
  - It also shows genre, language and the series of the book, and its cover, which you can change right there.
- **Book info suggestions**: after a script upload or a book import, BookForge suggests author name, imprint, acknowledgements and similar details for the book info.

## Where to find it

- Sidebar → **Projects** (*Projekte*): the home page **Your books** (*Deine Bücher*). **New** (*Neu*) at the top opens **New book** (*Neues Buch*) with **Your genre is missing? Combine it** (*Dein Genre fehlt? So kombinierst du es*), **New series** (*Neue Reihe*) and **Import project** (*Projekt importieren*). At the end: **Numbers and activity** (*Zahlen und Aktivität*).
- Sidebar, at the bottom → **Settings** (*Einstellungen*): **Appearance** (*Darstellung*) with **Theme** (*Design*) and **Language** (*Sprache*), **Context sync** (*Kontext-Sync*) and **System status** (*Systemstatus*).
- Project page → area **Overview** (*Übersicht*): opens with the project; the book's title in the header leads back to it. **Change cover** (*Cover ändern*) is below the cover, **Recent activity** (*Letzte Aktivitäten*) at the end of the page.
- Project page → **Settings** (*Einstellungen*) at the right end of the areas: all project settings, the **Genre** section with **Genre blend** (*Genremix*) and **Genre guidelines** (*Genre-Richtlinien*), the card **Context budget** (*Kontextbudget*, both start closed with their state in the heading, e.g. "14 of 14 rules active"), the backup card and, for a volume, **Series settings** (*Einstellungen der Reihe*).
- Project page → tab **Book info** (*Buchangaben*) in the area **Publish** (*Veröffentlichen*): the card **Suggested book info** (*Vorschläge für die Buchangaben*) appears on top when there are suggestions.

## How to use it

1. Open **Projects**, click **New** and choose **New book**; without any book the form is already open. Enter **Title** (*Titel*), **Book language** (*Buchsprache*) and **Genre**. If you saved a style template on another project, pick it under **Style template** (*Stilvorlage*) to copy sources, word lists and style guide.
2. Click **Create project** (*Projekt anlegen*). The project opens with its overview: click **Upload script** (*Script hochladen*), or **Start without a script** (*Ohne Script beginnen*) to plan chapter 1 by hand.
3. Open **Settings** (*Einstellungen*). Choose a **Subgenre**. Every genre and subgenre shows an info icon that explains its default style.
4. Open **Genre guidelines** (*Genre-Richtlinien*), deselect rules that do not fit your book and add your own under **Custom genre rules** (*Eigene Genre-Regeln*), one per line. A review criterion that belongs to a deselected rule is dropped too.
5. To mix genres, add one under **Genre blend** (*Genremix*). Mixed-in genres add their guidelines and review criteria; the main genre still decides the local style model.
6. Set **Target sentence length** (*Ziel-Satzlänge*), **Maximum sentence length** (*Maximale Satzlänge*) and **Chapter length (words)** (*Kapitellänge (Wörter)*). The chapter check flags sentences above the maximum.
7. Add **Naming rules** (*Namensregeln*) and words for the **Custom dictionary** (*Eigenes Wörterbuch*). Story Bible names are in the dictionary automatically.
8. Click **Save** (*Speichern*).
9. Optional, for long books: open the card **Context budget** (*Kontextbudget*), set **Latest chapters with full summary** (*Letzte Kapitel mit voller Zusammenfassung*, default 5) and **Condense the recap every … chapters** (*Zusammenfassung verdichten alle … Kapitel*, default 5), then click **Save**.
10. To use a genre recipe, search for it under **Your genre is missing? Combine it** in the form for a new book or in the genre section of the settings and click **Apply** (*Übernehmen*). It replaces genre, subgenres and mixed-in genres; you can adjust them afterwards. The list says when a recipe switches off or adds rules: you find them deselected under **Genre guidelines** or as text under **Custom genre rules**, and can switch them on again or delete them.
11. After a script upload or book import, open **Book info** and check **Suggested book info**: **Accept** (*Übernehmen*) single suggestions or **Accept all** (*Alle übernehmen*), and **Dismiss** (*Verwerfen*) the rest.

## Example

You write a LitRPG novel: a gamer is trapped in a fantasy world with a game interface. Create the project with genre **Fantasy**, open **Settings**, and add **Science fiction** under **Genre blend**. Claude now follows both the fantasy guidelines (magic system, worldbuilding) and the science fiction ones (consistent technology), and the whole-book review checks both. Under **Custom genre rules** you add "Status screens are always written in square brackets".

For a romantasy, search "romantasy" in the genre recipes and click **Apply**: the project gets the matching genre, subgenre, mix-in and spice level in one step.

## Tips and limits

- The next step is a suggestion. Once all chapters are approved, the overview suggests the open findings first, then a whole-book review, then the export; you can export without them. So you work through all findings before the next review costs money. A review counts only if Claude's part of it was included and succeeded, and if no chapter was approved again after it began.
- In a translation, the overview leads from translating over the approval of each chapter to the export. While all chapters are being translated, it says so, and also if that failed.
- If a file of the book is damaged, the overview still lists all chapters and says what cannot be read. In **Settings** you can restore a backup; see [Backup and sync](backup-and-sync.md). If a translation or plot variant is fine but its original is damaged, the overview names the original and leads to its settings. If those do not open either, it says how to put the damaged file back from a backup. If the last whole-book review cannot be read, the overview suggests a new one and says why.
- If your book has no outline, BookForge cannot know which chapter is the last one: next to the next step the overview then offers to plan the next chapter by hand.
- Changing the genre resets the subgenre and deselected guidelines.
- Applying a recipe keeps your custom rules, and your deselected rules as long as their genre is still part of the book. If you try several recipes before saving, each one takes back the rules of the one before; after saving, remove rules you no longer want yourself.
- A recipe is applied once: a project that already uses one does not change when the recipe does.
- Projects without a genre get no genre guidelines and no local style model; the home page names them and reminds you to assign one.
- In a series, genre and book language are set by the series; see [Series and book import](series.md).
- `Ctrl+K` and "Settings" (*Einstellungen*) opens the settings from anywhere: with a book open, its own come first, those of BookForge follow, marked as page.
- If the file `project.yaml` of a book is damaged or locked, the home page says so and names its folder; you can go on writing in all other books. Reload the page. If that does not help, open a backup, which is a ZIP file, from the folder of the same name in your backup folder (`data/backups` unless you chose another one), and copy `project.yaml` from its folder `project` by hand into the folder the home page names. Never take the file from a backup of another book or of the book this one is a copy of: changes would then land in that book. Until then, what has to look at all books fails: importing, creating a translation, listing plot variants, creating a series from a book, removing a volume, and the costs of a series.
- A form from the **New** menu stays open until you close it with the cross, also if you open another one. If you typed something, BookForge asks before you close it or leave the page. A file chosen for the import is not kept.
- If you leave the settings with changes that are not saved yet, BookForge asks: **Save and leave** (*Speichern und verlassen*), **Discard** (*Verwerfen*) or **Stay** (*Bleiben*). A field changed back to its saved value does not count. The same holds for the backup settings further down, which have their own **Save** button.
- Settings take effect with the next Claude request; chapters already written are not changed.
- Context budget: the recap is condensed on chapter approval by the cheaper review model (cost action "Story so far (condense)" on the costs page). After you change an earlier chapter's summary, the next prompts send all summaries in full until the next approval condenses again. Raise **Latest chapters with full summary** if Claude loses track of recent details; a lower value saves more.
- If the numbers of a project cannot be loaded, the home page marks it with **Numbers not loaded** (*Zahlen nicht geladen*) and the totals say how many projects they cover, for example "in 4 of 5 projects". Click **Load again** (*Neu laden*) to try once more; your texts are not affected.
- The system status in the settings of BookForge is the first place to look when spell check or the style model do not work; see [troubleshooting](../troubleshooting.md). A spell check that is not running marks the settings only if it has run on this computer before.

Technical spec: [Genres](../features/genres.md)
Technical spec: [Book info suggestions](../features/prefill.md)
Technical spec: [Guided interface, covers and costs in view](../features/guided-ui.md)
Background: [Genre guide](../GENRES.md)
