# Genre-Leitfaden: Fantasy und Science Fiction (M9)

Dieses Dokument enthält das Ergebnis der Recherche zu klassischen Stilen, Handwerksmethoden und typischen Fallstricken beider Genres. Der Owner hat sie für BookForge freigegeben (Dezember 2026). Die konkreten Texte, die Claude im Kontext erhält, liegen in `backend/app/genres/data/{fantasy,scifi}.{de,en}.yaml`. Pro Projekt lassen sie sich unter **Einstellungen → Genre** an- und abwählen und ergänzen.

Punkte mit **[eigen]** sind redaktionelle Empfehlungen ohne eigene Quelle: Stilbeschreibungen einzelner Subgenres und deutsche Sprachkonventionen. Alles andere ist mit den unten genannten Quellen belegt.

## Wofür BookForge das Genre nutzt

| Baustein | Wo er wirkt |
|---|---|
| Subgenre-Ton | System-Prompt (Schreiben, Szenenplan, Neu schreiben), Stilrichtlinien-Erzeugung, Übersetzung |
| Autor-Richtlinien | System-Prompt |
| Sprachhinweise und Anglizismen-Toleranz | System-Prompt |
| Prüfkriterien | Neu schreiben mit Rückmeldung, Gesamtprüfung (Kontinuität) |
| Story-Bible-Hinweise | Entitäten-Vorschläge nach jedem Entwurf |
| Stilmodell | eigener QLoRA-Adapter je Sprache und Genre |
| Lernregeln | optional einem Genre zugeordnet, sonst für alle Genres |

## Fantasy

### Subgenres
- **Epic/High Fantasy:** ernst, oft elegisch, gehobenes Register, breite Bögen, mehrere Perspektiven. Autoren: Tolkien, Jordan, Sanderson, Williams; deutschsprachig Hennen und Heitz.
- **Sword & Sorcery:** persönliche Ziele, hohes Tempo, episodisch, körperliche Prosa. Autoren: Howard, Leiber, Moorcock.
- **Grimdark:** düster, moralisch grau, lakonisch, Antihelden. Autoren: Abercrombie, Cook, Lawrence.
- **Urban Fantasy:** Übernatürliches in der Gegenwartsstadt, oft Ich-Form, schlagfertig. Autoren: Butcher, Aaronovitch.
- **Low Fantasy:** wenig Magie, politisch-realistisch, nüchtern. Autoren: Martin (frühe Bände), Kay.
- **Märchenhaft/Mythisch [eigen]:** lyrisch, symbolisch, weiche Magie. Autoren: Ende, Funke, Hohlbein.

### Handwerk
- **Innere Konsistenz (Tolkien, „On Fairy-Stories“):** Die Sekundärwelt ist glaubhaft, solange sie ihren eigenen Gesetzen folgt.
- **Sandersons Gesetze:**
  - Magie darf Konflikte nur in dem Maß lösen, in dem der Leser sie versteht.
  - Grenzen und Kosten sind interessanter als Kräfte.
  - Bestehendes vertiefen statt Neues erfinden.
- **Eisberg-Prinzip und Incluing (Jo Walton):** Weltwissen beiläufig verteilen, viel mehr wissen als zeigen.
- **Le Guin, „From Elfland to Poughkeepsie“:** Ein falsches Register entlarvt die Welt als Kulisse.

### Fallstricke (Turkey City Lexicon u. a.)
- „Call a rabbit a smeerp“: Alltagsdinge werden nur umbenannt.
- Info-Dump.
- „As you know, Bob“: Figuren erklären einander, was beide wissen.
- Anachronismen wie „okay“.
- Gingerbread (Zierprosa) und Pseudo-Archaismen.
- Magie als Deus ex Machina.
- Fuzz („irgendwie“).
- Idiot Plot.
- Used Furniture, also der Tolkien-Baukasten ohne eigene Idee.

## Science Fiction

### Subgenres
- **Hard SF:** plausible Physik, präzise Prosa. Autoren: Clarke, Niven, Egan, Weir; deutschsprachig teilweise Eschbach und Franke.
- **Space Opera:** Spektakel, Pathos, Wissenschaft als Kulisse. Autoren: Banks, Bujold, Corey; deutschsprachig *Perry Rhodan* und Brandhorst.
- **Cyberpunk:** „High tech, low life“, dichte, slanglastige Noir-Prosa. Autoren: Gibson, Sterling, Cadigan.
- **Military SF:** Taktik, Hierarchie, knapp mit Jargon. Autoren: Heinlein, Haldeman, Weber.
- **Social/Soft SF:** Gesellschaft und Psychologie, literarisch. Autoren: Le Guin, Atwood, Zeh.
- **Climate Fiction:** gegenwartsnah, Anpassung oder Kollaps. Autoren: Robinson; deutschsprachig Schätzing.

### Handwerk
- **Novum und kognitive Verfremdung (Darko Suvin):** Ein zentrales, rational begründetes Neues, aus dem die Fremdheit der Welt folgt.
- **Extrapolation:** Folgen des Novums für Alltag, Wirtschaft, Recht und Sprache durchdenken.
- **Exposition:**
  - Informationen tröpfchenweise vergeben.
  - Begriffe zunächst unerklärt verwenden und später auflösen.
  - Bedeutung aus Wortbestandteilen erschließbar machen.
  - Nur Metaphern aus der Welt der Perspektivfigur verwenden.
- **Sense of Wonder:** Staunen über Maßstab und Erhabenes.

### Fallstricke
- „As you know, Bob“ und Lexikondialog.
- Info-Dump.
- Technobabble und Fuzz.
- White Room Syndrome: eine Szene ohne konkreten Raum.
- Used Furniture.
- Jar of Tang: alles hängt an einer billigen Pointe über das Setting.
- Inkonsistente Physik.
- Unbedachtes Novum: Technik ohne gesellschaftliche Folgen.

## Deutsche Besonderheiten [eigen, teilweise belegt]

Belegt ist nur, dass Neologismen in der SF als gattungsbildend gelten. Konkrete deutsche Ratgeber-Regeln gab die Recherche nicht her. Die folgenden Punkte sind deshalb redaktionelle Empfehlungen.

**Allgemein:**
- Erfundene Begriffe als deutsche Komposita bilden, die sich selbst erklären („Sprungtor“, „Nebelweber“).
- Genus und Plural jedes Kunstworts festlegen.
- Bindestrich bei Abkürzungen („KI-Kern“).

**Science Fiction:**
- Anglizismen hängen vom Subgenre ab:
  - Cyberpunk und Near Future: realistisch.
  - Ferne Zukunft: eher deutsche Neubildungen.
  - In BookForge als Toleranz einstellbar: vermeiden, sparsam oder erwünscht.
- Bei Akronymen (KI oder AI) einmal festlegen und dabei bleiben.

**Fantasy:**
- Gehoben, aber lesbar.
- Keine modernen Anglizismen, keine Behördensprache, keine Technik-Metaphern.
- Keine Pseudo-Archaismen als Füllsel.
- Die Anrede (Du, Ihr, Sie) pro Kultur festlegen.
- Elben oder Elfen: eine Variante wählen und durchhalten.
- Namen aussprechbar halten.

**Maßeinheiten:**
- Fantasy: vormoderne Einheiten.
- SF: SI-Einheiten, solange die Welt nichts anderes begründet.

## Quellen

- Brandon Sanderson: Guide to Sanderson's Laws of Magic, https://www.brandonsanderson.com/blogs/blog/guide-to-sandersons-laws-of-magic-lecture-notes
- Coppermind: Sanderson's Laws of Magic, https://coppermind.net/wiki/Sanderson%27s_Laws_of_Magic
- Wikipedia: On Fairy-Stories, https://en.wikipedia.org/wiki/On_Fairy-Stories
- Wikipedia: Iceberg theory, https://en.wikipedia.org/wiki/Iceberg_theory
- Tomeworks: What is incluing, https://tomeworksedits.squarespace.com/blog/what-is-incluing-and-why-should-you-be-doing-it
- Le Guin: From Elfland to Poughkeepsie (Project MUSE), https://muse.jhu.edu/article/250338
- Turkey City Lexicon, https://www.sfwriter.com/turkey.htm
- Goodreads: Anachronisms and the 'Okay' problem, https://www.goodreads.com/author_blog_posts/3530869-anachronisms-and-the-okay-problem
- World Anvil: Picking the right fantasy technology era, https://www.worldanvil.com/academy/picking-the-right-fantasy-technology-era
- MasterClass, Book Riot, Reedsy: Übersichten zu Fantasy-Subgenres
- Pan Macmillan, Book Riot, TAMU (Marvels and Wonders): Übersichten zu SF-Subgenres
- Wikipedia: German science fiction literature, https://en.wikipedia.org/wiki/German_science_fiction_literature
- Wikipedia: Novum, https://en.wikipedia.org/wiki/Novum
- Strange Horizons: Estrangement and Cognition, https://strangehorizons.com/wordpress/non-fiction/articles/estrangement-and-cognition/
- Writer's Digest: Exposition in Sci-Fi Novels, https://writersdigest.com/there-are-no-rules/writing-science-fiction-novels-exposition-sci-fi-novels
- National Centre for Writing: World building in science fiction, https://nationalcentreforwriting.org.uk/writing-hub/world-building-in-science-fiction/
- SF Encyclopedia: Sense of Wonder, https://sf-encyclopedia.com/entry/sense_of_wonder
- Schüler: Neologismen in der Science Fiction (Peter Lang), https://www.peterlang.com/view/product/25615
- Elsen: Phantastische Namen (Uni Augsburg), https://opus.bibliothek.uni-augsburg.de/opus4/frontdoor/deliver/index/docId/47279/file/Elsen_Phantastische_Namen.pdf
