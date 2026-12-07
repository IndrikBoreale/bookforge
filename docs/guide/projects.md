# Projects, genres and settings

Every book is a project. The dashboard lists your projects and creates new ones; the project's settings decide the genre, sentence lengths, naming rules and dictionary that every Claude request follows.

## What it does

- **Dashboard**: key figures across all projects (total words, approved chapters, open issues, costs this month), your projects with their progress, recent activity, and a system status that tells you whether the API key, LanguageTool and the local style model are reachable.
- **New project**: creates a book with title, book language (German or English), genre and optionally a style template.
- **Genre catalogue**: twelve fiction genres, each with subgenres and researched default guidelines for tone, worldbuilding and language. Genres can be mixed, for example fantasy with science fiction for LitRPG.
- **Genre recipes**: styles without a genre of their own (erotica, mystery, romantasy, space western and more) as ready-made combinations of genre, subgenres, mixed-in genres and spice level.
- **Project settings**: title, short description, target and maximum sentence length, chapter length, naming rules, genre settings and a custom dictionary for the spell check.
- **Breadcrumbs**: a path above the project title (series › project › tab › chapter) shows where you are; click a part to go up.
- **Book info suggestions**: after a script upload or a book import, BookForge suggests author name, imprint, acknowledgements and similar details for the book info.

## Where to find it

- Sidebar → **Projects** (*Projekte*): the dashboard with the **New project** (*Neues Projekt*) form, **Your genre is missing? Combine it** (*Dein Genre fehlt? So kombinierst du es*), the series, import and sync cards and the **System status** (*Systemstatus*).
- Project page → button **Settings** (*Einstellungen*) in the project header, next to **Continue writing** (*Weiterschreiben*): all project settings, the **Genre** section with **Genre blend** (*Genremix*) and **Genre guidelines** (*Genre-Richtlinien*), and the backup card.
- Project page → tab **Book** (*Buch*): the card **Suggested book info** (*Vorschläge für die Buchangaben*) appears on top when there are suggestions.

## How to use it

1. Open **Projects** and fill in **New project**: **Title** (*Titel*), **Book language** (*Buchsprache*) and **Genre**. If you saved a style template on another project, pick it under **Style template** (*Stilvorlage*) to copy sources, word lists and style guide.
2. Click **Create project** (*Projekt anlegen*). The project opens.
3. Open **Settings** (*Einstellungen*). Choose a **Subgenre**. Every genre and subgenre shows an info icon that explains its default style.
4. Under **Genre guidelines** (*Genre-Richtlinien*), deselect rules that do not fit your book and add your own under **Custom genre rules** (*Eigene Genre-Regeln*), one per line.
5. To mix genres, add one under **Genre blend** (*Genremix*). Mixed-in genres add their guidelines and review criteria; the main genre still decides the local style model.
6. Set **Target sentence length** (*Ziel-Satzlänge*), **Maximum sentence length** (*Maximale Satzlänge*) and **Chapter length (words)** (*Kapitellänge (Wörter)*). The chapter check flags sentences above the maximum.
7. Add **Naming rules** (*Namensregeln*) and words for the **Custom dictionary** (*Eigenes Wörterbuch*). Story Bible names are in the dictionary automatically.
8. Click **Save** (*Speichern*).
9. To use a genre recipe, search for it under **Your genre is missing? Combine it** on the dashboard or in the genre section of the settings and click **Apply** (*Übernehmen*). It replaces genre, subgenres and mixed-in genres; you can adjust them afterwards.
10. After a script upload or book import, open **Book** and check **Suggested book info**: **Accept** (*Übernehmen*) single suggestions or **Accept all** (*Alle übernehmen*), and **Dismiss** (*Verwerfen*) the rest.

## Example

You write a LitRPG novel: a gamer is trapped in a fantasy world with a game interface. Create the project with genre **Fantasy**, open **Settings**, and add **Science fiction** under **Genre blend**. Claude now follows both the fantasy guidelines (magic system, worldbuilding) and the science fiction ones (consistent technology), and the whole-book review checks both. Under **Custom genre rules** you add "Status screens are always written in square brackets".

For a romantasy, search "romantasy" in the genre recipes and click **Apply**: the project gets the matching genre, subgenre, mix-in and spice level in one step.

## Tips and limits

- Changing the genre resets the subgenre and deselected guidelines.
- Projects without a genre get no genre guidelines and no local style model; the dashboard reminds you to assign one.
- In a series, genre and book language are set by the series; see [Series and book import](series.md).
- `Ctrl+K` and "Settings" opens the settings from anywhere in the project.
- Settings take effect with the next Claude request; chapters already written are not changed.
- The system status on the dashboard is the first place to look when spell check or the style model do not work; see [troubleshooting](../troubleshooting.md).

Technical spec: [Genres](../features/genres.md)
Technical spec: [Book info suggestions](../features/prefill.md)
Background: [Genre guide](../GENRES.md)
