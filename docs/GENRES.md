# Genre guide: fantasy and science fiction (M9)

This document contains the results of the research on classic styles, craft methods and typical pitfalls of both genres. The owner approved it for BookForge (December 2026). The actual texts Claude receives as context live in `backend/app/genres/data/{fantasy,scifi}.{de,en}.yaml`. Per project, they can be switched on and off and extended under **Settings → Genre**.

Items marked **[own]** are editorial recommendations without a separate source: style descriptions of individual subgenres and German language conventions. Everything else is backed by the sources listed below.

## What BookForge uses the genre for

| Building block | Where it applies |
|---|---|
| Subgenre tone | System prompt (writing, scene plan, rewriting), style guide generation, translation |
| Author guidelines | System prompt |
| Language notes and anglicism tolerance | System prompt |
| Review criteria | Rewriting with feedback, whole-book check (continuity) |
| Story Bible notes | Entity suggestions after every draft |
| Style model | Separate QLoRA adapter per language and genre |
| Learned rules | Optionally assigned to a genre, otherwise valid for all genres |

## Mixed genres

Some books blend both genres, for example LitRPG with sci-fi elements (internet, smartphones, spaceships) and fantasy elements (mana, magic, swords, elves, dwarves). Under **Settings → Genre** a project keeps its main genre and can mix in the other genre, with its own subgenre. The guidelines, review criteria and Story Bible notes of both genres then apply; items shared by both genres appear once. Claude is told that rules excluding the other genre's elements (such as "no technology metaphors" in fantasy) only apply where the Story Bible does not establish those elements. The main genre decides the style model.

## Fantasy

### Subgenres
- **Epic/high fantasy:** serious, often elegiac, elevated register, wide arcs, multiple points of view. Authors: Tolkien, Jordan, Sanderson, Williams; in German, Hennen and Heitz.
- **Sword & sorcery:** personal goals, fast pace, episodic, physical prose. Authors: Howard, Leiber, Moorcock.
- **Grimdark:** dark, morally grey, laconic, antiheroes. Authors: Abercrombie, Cook, Lawrence.
- **Urban fantasy:** the supernatural in a present-day city, often first person, quick-witted. Authors: Butcher, Aaronovitch.
- **Low fantasy:** little magic, politically realistic, sober. Authors: Martin (early volumes), Kay.
- **Fairy-tale/mythic [own]:** lyrical, symbolic, soft magic. Authors: Ende, Funke, Hohlbein.

### Craft
- **Inner consistency (Tolkien, "On Fairy-Stories"):** the secondary world is believable as long as it follows its own laws.
- **Sanderson's laws:**
  - Magic may solve conflicts only to the extent that the reader understands it.
  - Limitations and costs are more interesting than powers.
  - Deepen what exists instead of inventing something new.
- **Iceberg principle and incluing (Jo Walton):** spread world knowledge casually, know much more than you show.
- **Le Guin, "From Elfland to Poughkeepsie":** the wrong register exposes the world as a stage set.

### Pitfalls (Turkey City Lexicon and others)
- "Call a rabbit a smeerp": everyday things are merely renamed.
- Info dump.
- "As you know, Bob": characters explain to each other what both already know.
- Anachronisms such as "okay".
- Gingerbread (ornamental prose) and pseudo-archaisms.
- Magic as deus ex machina.
- Fuzz (vague words such as German "irgendwie", "somehow").
- Idiot plot.
- Used furniture, i.e. the Tolkien construction kit without an idea of your own.

## Science fiction

### Subgenres
- **Hard SF:** plausible physics, precise prose. Authors: Clarke, Niven, Egan, Weir; in German, partly Eschbach and Franke.
- **Space opera:** spectacle, pathos, science as a backdrop. Authors: Banks, Bujold, Corey; in German, *Perry Rhodan* and Brandhorst.
- **Cyberpunk:** "high tech, low life", dense, slang-heavy noir prose. Authors: Gibson, Sterling, Cadigan.
- **Military SF:** tactics, hierarchy, terse with jargon. Authors: Heinlein, Haldeman, Weber.
- **Social/soft SF:** society and psychology, literary. Authors: Le Guin, Atwood, Zeh.
- **Climate fiction:** close to the present, adaptation or collapse. Authors: Robinson; in German, Schätzing.

### Craft
- **Novum and cognitive estrangement (Darko Suvin):** one central, rationally justified new element from which the strangeness of the world follows.
- **Extrapolation:** think through the consequences of the novum for everyday life, economy, law and language.
- **Exposition:**
  - Hand out information drop by drop.
  - Use terms unexplained at first and resolve them later.
  - Make meaning inferable from the parts of a word.
  - Only use metaphors from the world of the point-of-view character.
- **Sense of wonder:** awe at scale and the sublime.

### Pitfalls
- "As you know, Bob" and encyclopedia dialogue.
- Info dump.
- Technobabble and fuzz.
- White room syndrome: a scene without a concrete space.
- Used furniture.
- Jar of Tang: everything hinges on a cheap twist about the setting.
- Inconsistent physics.
- Unconsidered novum: technology without social consequences.

## German-language specifics [own, partly backed]

The only backed point is that neologisms are considered genre-defining in SF. The research did not turn up concrete German writing-guide rules, so the following points are editorial recommendations for books written in German.

**General:**
- Build invented terms as self-explanatory German compounds ("Sprungtor" = jump gate, "Nebelweber" = mist weaver).
- Fix the grammatical gender and plural of every invented word.
- Use a hyphen with abbreviations ("KI-Kern" = AI core).

**Science fiction:**
- Anglicisms depend on the subgenre:
  - Cyberpunk and near future: realistic.
  - Far future: rather German coinages.
  - Configurable in BookForge as a tolerance: avoid, sparingly or welcome.
- For acronyms (German "KI" or English "AI"), decide once and stick with it.

**Fantasy:**
- Elevated but readable.
- No modern anglicisms, no bureaucratic language, no technology metaphors.
- No pseudo-archaisms as filler.
- Decide the form of address (Du, Ihr, Sie) per culture.
- "Elben" or "Elfen" (elves): pick one variant and stick with it.
- Keep names pronounceable.

**Units of measurement:**
- Fantasy: pre-modern units.
- SF: SI units, unless the world justifies something else.

## Sources

- Brandon Sanderson: Guide to Sanderson's Laws of Magic, https://www.brandonsanderson.com/blogs/blog/guide-to-sandersons-laws-of-magic-lecture-notes
- Coppermind: Sanderson's Laws of Magic, https://coppermind.net/wiki/Sanderson%27s_Laws_of_Magic
- Wikipedia: On Fairy-Stories, https://en.wikipedia.org/wiki/On_Fairy-Stories
- Wikipedia: Iceberg theory, https://en.wikipedia.org/wiki/Iceberg_theory
- Tomeworks: What is incluing, https://tomeworksedits.squarespace.com/blog/what-is-incluing-and-why-should-you-be-doing-it
- Le Guin: From Elfland to Poughkeepsie (Project MUSE), https://muse.jhu.edu/article/250338
- Turkey City Lexicon, https://www.sfwriter.com/turkey.htm
- Goodreads: Anachronisms and the 'Okay' problem, https://www.goodreads.com/author_blog_posts/3530869-anachronisms-and-the-okay-problem
- World Anvil: Picking the right fantasy technology era, https://www.worldanvil.com/academy/picking-the-right-fantasy-technology-era
- MasterClass, Book Riot, Reedsy: overviews of fantasy subgenres
- Pan Macmillan, Book Riot, TAMU (Marvels and Wonders): overviews of SF subgenres
- Wikipedia: German science fiction literature, https://en.wikipedia.org/wiki/German_science_fiction_literature
- Wikipedia: Novum, https://en.wikipedia.org/wiki/Novum
- Strange Horizons: Estrangement and Cognition, https://strangehorizons.com/wordpress/non-fiction/articles/estrangement-and-cognition/
- Writer's Digest: Exposition in Sci-Fi Novels, https://writersdigest.com/there-are-no-rules/writing-science-fiction-novels-exposition-sci-fi-novels
- National Centre for Writing: World building in science fiction, https://nationalcentreforwriting.org.uk/writing-hub/world-building-in-science-fiction/
- SF Encyclopedia: Sense of Wonder, https://sf-encyclopedia.com/entry/sense_of_wonder
- Schüler: Neologismen in der Science Fiction (Peter Lang), https://www.peterlang.com/view/product/25615
- Elsen: Phantastische Namen (Uni Augsburg), https://opus.bibliothek.uni-augsburg.de/opus4/frontdoor/deliver/index/docId/47279/file/Elsen_Phantastische_Namen.pdf
