# Genre guide (M9, M9.2)

This document contains the results of the research on classic styles, craft methods and typical pitfalls of both genres. The owner approved it for BookForge (December 2026). The actual texts Claude receives as context live in `backend/app/genres/data/<genre>.{de,en}.yaml`; a genre with many subgenres continues its list in `<genre>.subgenres.{de,en}.yaml`. Per project, they can be switched on and off and extended under **Settings → Genre**.

Items marked **[own]** are editorial recommendations without a separate source: style descriptions of individual subgenres and German language conventions. Everything else is backed by the sources listed below.

## What BookForge uses the genre for

| Building block | Where it applies |
|---|---|
| Subgenre tone | System prompt (writing, scene plan, rewriting), style guide generation, translation |
| Author guidelines | System prompt |
| Language notes and anglicism tolerance | System prompt |
| Review criteria | Rewriting with feedback, whole-book check (continuity); a criterion linked to a guideline only while that guideline is on |
| Story Bible notes | Entity suggestions after every draft |
| Style model | Separate QLoRA adapter per language and style family (fantasy, sci-fi); other genres have none |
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
- **Fairy-tale/mythic [own]:** lyrical, symbolic, soft magic. Its version of the rule on the price of magic is softer: only a wonder that changes the course of the story has a consequence or a price. Authors: Ende, Funke, Hohlbein.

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

## Catalogue extension (M9.2)

M9.2 extends the catalogue to twelve fiction genres. The notes below summarise the craft conventions behind each genre's default rules. As above, **[own]** marks editorial recommendations without a separate source; the review of the German texts is an open owner check.

### Fantasy: new subgenres
- **LitRPG:** the game system is part of the world. Community conventions (Royal Road, LitRPG reader groups): system messages in one recognisable format, stats kept consistent across chapters, numbers dosed so they do not bury the story, quests as chapter drivers. Authors: Dakota Krout, Matt Dinniman, Shirtaloon.
- **Progression fantasy:** the promise is visible growth in power; readers expect clear tiers, earned breakthroughs and opposition that scales. Several paths with costs keep choices meaningful. Authors: Will Wight, Andrew Rowe.
- **Cultivation (xianxia/wuxia):** realms and stages, sects, pills and treasures, face and honour. Authors: Er Gen, I Eat Tomatoes, and Western authors in the tradition.
- **Romantasy:** romance and world conflict carry equal weight; the romance promise (HEA/HFN) still applies. Authors: Sarah J. Maas, Rebecca Yarros.
- **Cozy fantasy [own]:** low stakes, found family, comfort scenes. Authors: Travis Baldree, T. J. Klune.
- **Portal fantasy / isekai:** the outsider's eye as the reader's way in; knowledge transfer with limits. Authors: C. S. Lewis, Seanan McGuire.
- **Dark fantasy:** horror in a fantasy world, magic as corruption. Authors: Glen Cook, Mark Lawrence.

### Science fiction: new subgenres
- **Dystopia:** control shown in everyday life, the protagonist's realisation arc. Authors: Orwell, Huxley, Atwood, Zeh.
- **Post-apocalypse:** scarcity, survival, moral cost. Authors: McCarthy, St. John Mandel.
- **First contact:** the alien stays alien (Lem's *Solaris* as the classic argument against humans in masks). Authors: Lem, Chiang, Tchaikovsky.
- **Time travel / alternate history:** fixed paradox rules, consistent derivation from the point of divergence. Authors: Willis, Dick, Harris.
- **SF-LitRPG / GameLit:** the LitRPG rules plus the link between game and reality. Authors: Ernest Cline, Matt Dinniman.
- **Solarpunk / hopepunk [own]:** constructive futures, conflict without cynicism. Authors: Becky Chambers.

### Crime
- **Fair play:** S. S. Van Dine's twenty rules and Ronald Knox's decalogue (Detection Club): all clues visible before the solution, the culprit introduced early, no solution by coincidence or the supernatural.
- Red herrings must be resolvable; each scene changes the state of the investigation.
- Subgenres: classic whodunit (Christie, Sayers), cosy crime (M. C. Beaton, Richard Osman), regional crime (German *Regionalkrimi*: Klüpfel & Kobr, Rita Falk), police procedural (Ed McBain, Nele Neuhaus), hardboiled/noir (Chandler, Hammett), historical crime (Ellis Peters, Volker Kutscher).
- German specifics [own]: police and legal terms (Kommissar, Staatsanwaltschaft) by country; dialect dosed.

### Thriller
- **Suspense versus surprise:** Hitchcock's bomb under the table; knowledge gap between reader and character as a tool.
- Concrete deadlines, an active and competent antagonist, escalation per act, chapter-end hooks (Lee Child, James Patterson's short chapters).
- Subgenres: psychological (Highsmith, Gillian Flynn, Sebastian Fitzek), political/spy (le Carré), action (Lee Child), techno/science (Crichton, Marc Elsberg), legal/medical (Grisham, Tess Gerritsen), domestic (Paula Hawkins).

### Horror
- **Terror before horror:** Stephen King's *Danse Macabre* (terror, horror, revulsion) and Ann Radcliffe's distinction between terror and horror; anticipation creates fear.
- Lovecraft's *Supernatural Horror in Literature*: fear of the unknown; cosmic horror shows traces, never the whole.
- Fixed rules of the threat, isolation, pauses before escalation.
- Subgenres: supernatural (Shirley Jackson), psychological, cosmic (Lovecraft, Ligotti), gothic (du Maurier), folk horror, body horror (Cronenberg's influence on fiction), slasher.

### Romance
- **Genre definition (Romance Writers of America):** a central love story and an emotionally satisfying, optimistic ending (HEA or HFN).
- **Romance beats:** Gwen Hayes, *Romancing the Beat* (meet, attraction, deepening, crisis, grand gesture, reunion).
- The inner obstacle (wound, belief) carries the conflict, not only a misunderstanding [own, common craft advice].
- **Spice level:** reader expectations range from closed door to explicit; BookForge makes it a project setting. Consent clear in every intimate scene, also in dark romance [own].
- Subgenres: contemporary (Emily Henry), romcom, dark romance (H. D. Carlton), romantic suspense (Nora Roberts), historical (Julia Quinn), paranormal (Nalini Singh), new adult (Colleen Hoover), sports/small-town.

### Feel-good / women's fiction
- The protagonist's development is the centre; community and warm humour; positive ending without kitsch [own, based on publisher genre descriptions].
- Subgenres: feel-good novel (café, small town, island; Jenny Colgan, Manuela Inusa), fresh start, chick lit (Sophie Kinsella), family secret in two timelines (Kate Morton, Lucinda Riley).

### Drama / contemporary fiction
- Subtext over statement (Hemingway's iceberg), scenes over summary, no moralising narrator, open endings allowed.
- Motifs and precise everyday observation as the literary tools [own].
- Subgenres: family drama (Jonathan Franzen), social novel (Juli Zeh), coming of age, psychological novel, novel of fate, literary novel.

### Historical fiction
- Researched everyday detail, period mindset instead of modern values, historical persons at the margins or as documented, anachronism checks for words and ideas (Hilary Mantel's Reith lectures on historical fiction).
- Deliberate deviations from history noted in the Story Bible.
- Subgenres by era (antiquity, Middle Ages, early modern, 19th and 20th century) and the family saga (Ken Follett, Rebecca Gablé, Carmen Korn).

### Adventure & action
- Journey in stages, nature as opponent, competence shown in action; the hero's journey (Joseph Campbell) as a common structure.
- Subgenres: treasure hunt (Stevenson, Clive Cussler), survival (Jack London, Andy Weir), seafaring (Patrick O'Brian), western (Karl May, Larry McMurtry), war novel (Remarque).

### Humour & satire
- Comedy from character and situation, timing with the punchline at the end, escalation, running gags (John Vorhaus, *The Comic Toolbox*).
- Satire needs a recognisable target and punches up [own].
- Subgenres: comedy (P. G. Wodehouse), satire (Swift, Timur Vermes), picaresque, absurd (Douglas Adams, Terry Pratchett).

### Children's & young adult
- Audience-defined, so it mixes with other genres (e.g. youth + fantasy). Protagonist the readers' age or slightly older, solves problems themselves; sentence length, vocabulary and themes by age band (6-9, 9-12, 13-17) following common publisher guidelines.
- YA: often first person present, serious themes treated honestly with hope.
- Authors: Cornelia Funke, Kirsten Boie, J. K. Rowling, Suzanne Collins, John Green.

### Not separate genres
Erotica (romance with spice level explicit and without the rule of the happy ending, because open endings are common there [own]), magical realism (literary drama mixed with mythic fantasy, without the price of magic, because the miraculous is told as normal [own]), reverse harem (contemporary romance with a rule for several love interests, because the romance rules speak of two leads [own]), mystery/paranormal mystery (crime mixed with horror or fantasy), dystopia (a science fiction subgenre), biographical novel (borderline biography). Combination recipes cover these.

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
- Detection Club: Ronald Knox, A Detective Story Decalogue (1929); S. S. Van Dine, Twenty Rules for Writing Detective Stories (1928)
- Alfred Hitchcock on suspense versus surprise (interviews with François Truffaut, *Hitchcock/Truffaut*)
- Stephen King: Danse Macabre (1981); H. P. Lovecraft: Supernatural Horror in Literature (1927)
- Romance Writers of America: definition of the romance genre; Gwen Hayes: Romancing the Beat (2016)
- Hilary Mantel: BBC Reith Lectures 2017 on historical fiction
- Joseph Campbell: The Hero with a Thousand Faces (1949)
- John Vorhaus: The Comic Toolbox (1994)
- Royal Road and LitRPG community guides on system messages and stat tracking
