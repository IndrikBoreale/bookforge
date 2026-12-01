# Genres and mixed genres

Specs for M9 and M9.1. Status and decisions: [ROADMAP](../ROADMAP.md). Research behind the default guidelines: [GENRES.md](../GENRES.md).

## M9 Genre
- When creating a project, the genre is required: fantasy or science fiction. Older projects without a genre keep working but get a notice and no genre guidelines.
- Genre knowledge from research (docs/GENRES.md) is stored as approved default guidelines in `backend/app/genres/data/*.yaml`: subgenre tone, author guidelines, review criteria, Story Bible notes, language notes.
- Per project: subgenre, anglicism tolerance, info-dump threshold, deselect individual guidelines, add your own.
- Used in: guidelines in the system prompt, review criteria when rewriting and in the whole-book check, Bible notes during entity extraction, genre in style guide generation and translation.
- Style model: one adapter per language and genre, separate server port per genre (8020/8021). Learned rules optionally per genre.

## M9.1 Mixed genres
- Some books cannot be assigned to one genre, e.g. LitRPG mixes sci-fi (internet, smartphones, spaceships) with fantasy (mana, magic, swords, elves, dwarves). Like style templates, which can combine several sources, a project can now combine genres.
- A project keeps one required main genre and can additionally mix in other genres (`extra_genres`), each with its own optional subgenre (`genre_settings.extra_subgenres`).
- Guidelines, review criteria, Story Bible notes and language notes of all genres are combined; shared items (same ID) appear only once. The system prompt gets a "genre blend" note: rules that would exclude the other genre's elements only apply where the Story Bible does not establish them.
- Deselected guidelines of mixed-in genres are stored as `<genre>:<id>`. Removing a mixed-in genre drops its subgenre and deselections.
- The main genre alone decides the style model adapter and which corrections count for its training. Learned rules of all genres in the mix apply.
