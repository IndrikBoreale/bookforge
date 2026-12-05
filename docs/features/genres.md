# Genres and mixed genres

Specs for M9, M9.1 and M9.2. Status and decisions: [ROADMAP](../ROADMAP.md). Research behind the default guidelines: [GENRES.md](../GENRES.md).

## M9 Genre
- When creating a project, the genre is required (fantasy or science fiction at M9; the twelve genres of M9.2 today). Older projects without a genre keep working but get a notice and no genre guidelines.
- Genre knowledge from research (docs/GENRES.md) is stored as approved default guidelines in `backend/app/genres/data/*.yaml`: subgenre tone, author guidelines, review criteria, Story Bible notes, language notes.
- Per project: subgenre, anglicism tolerance, info-dump threshold, deselect individual guidelines, add your own.
- Used in: guidelines in the system prompt, review criteria when rewriting and in the whole-book check, Bible notes during entity extraction, genre in style guide generation and translation.
- Style model: one adapter per language and style family, separate server port per family (8020–8025, see M9.2). Learned rules optionally per genre.

## M9.1 Mixed genres
- Some books cannot be assigned to one genre, e.g. LitRPG mixes sci-fi (internet, smartphones, spaceships) with fantasy (mana, magic, swords, elves, dwarves). Like style templates, which can combine several sources, a project can now combine genres.
- A project keeps one required main genre and can additionally mix in other genres (`extra_genres`), each with its own optional subgenre (`genre_settings.extra_subgenres`).
- Guidelines, review criteria, Story Bible notes and language notes of all genres are combined; shared items (same ID) appear only once. The system prompt gets a "genre blend" note: rules that would exclude the other genre's elements only apply where the Story Bible does not establish them.
- Deselected guidelines of mixed-in genres are stored as `<genre>:<id>`. Removing a mixed-in genre drops its subgenre and deselections.
- The main genre alone decides the style model adapter and which corrections count for its training. Learned rules of all genres in the mix apply.

## M9.2 Fiction genre catalogue
- Twelve genres cover nearly all fiction (no non-fiction or biography): fantasy, science fiction, crime, thriller, horror, romance, feel-good / women's fiction, drama / contemporary fiction, historical fiction, adventure & action, humour & satire, children's & young adult. One `Genre` literal in `projects/models.py` is used by projects, series, library and learned rules. Research per genre: [GENRES.md](../GENRES.md).
- Every genre YAML has a short `description` and a `style_family`. The local style model exists per family of related genres (`StyleFamily`), not per genre: `fantasy`, `scifi`, `suspense` (crime, thriller, horror), `romance` (romance, feel-good), `literary` (drama, historical), `light` (adventure, humour, children's & YA). `genres.style_family(project)` decides it from the main genre; only projects without a genre have no style model. Each family has its own server URL (`STYLE_MODEL_URL_<FAMILY>`, ports 8020–8025).
- Subgenres can bring their own `guidelines`, `review_criteria`, `bible_hints` and `language_notes` (e.g. LitRPG: system message format, stats in the Bible, quests driving chapter goals). They follow the genre's items when the subgenre is selected, as `<subgenre>.<id>`, so deselection works as before. The settings form shows them under their own sub-heading.
- Romance spice level (`clean`, `sensual`, `explicit`) in `genre_settings.spice`, filled into guidelines with `{spice}` like `{info_dump_words}`. The form shows it only when an active guideline uses it (romance, romantasy).
- Genre select with groups (speculative, suspense, romance & feel-good, literary & general); mixed-in genres as a checkbox grid.
- Combination recipes: styles without a genre of their own (erotica, mystery, romantasy, mafia romance, space western, magical realism, ...) live in `genres/data/recipes.{de,en}.yaml` with `id`, `label`, `description`, `genre`, optional `subgenre`, `extras` (`{genre: subgenre | null}`) and optional `settings` (`spice`). `GET /api/genres/recipes` serves them with a `summary` such as "Crime (Classic Whodunit) + Horror (Supernatural Horror)". The settings form and the new-project form show them under "Your genre is missing? Combine it" with a search field; **Apply** sets main genre, subgenres, mix-ins and spice, after a confirmation when a genre is already chosen. In the new-project form the recipe's subgenres and spice are sent as `genre_settings` as long as its main genre is kept. A test checks that every recipe references existing genres and subgenres and that de and en match.
- Info icons (`components/ui/InfoTip.tsx`, with `TipField` for labelled fields): a button with a popover on hover, focus and click, Esc closes, text linked via `aria-describedby`. They explain the main genre (`description`), the subgenre (`tone` and how many own rules it adds), mix-ins, anglicisms, info-dump threshold, spice level, each guideline's origin (genre, subgenre or custom) and each recipe; they replace the tone paragraphs under the selects. On the style model page an icon lists which genres use the selected family and which have no local style model (`GET /api/genres` now returns `description` and `style_family`).

### Slices
| # | Content | Status |
|---|---|---|
| [1/2] | Genre catalogue: `StyleFamily`, one `Genre` literal, subgenre rules, spice level, grouped select and mix grid, all genre data de+en, `docs/GENRES.md` | done (PR #198) |
| [2/2] | Combination recipes ("your genre is missing? combine X + Y") with apply button, `InfoTip` info icons across the genre form and the style model page; README features, this spec and ROADMAP set to done | done |
