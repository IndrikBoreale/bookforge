"""Prompt texts per book language. German is the default."""

ENTITY_LABELS = {
    "de": {
        "character": "Figur",
        "place": "Ort",
        "organization": "Organisation",
        "item": "Gegenstand",
        "term": "Begriff",
    },
    "en": {
        "character": "Character",
        "place": "Place",
        "organization": "Organization",
        "item": "Item",
        "term": "Term",
    },
}

T = {
    "de": {
        "role": (
            "Du bist ein erfahrener Romanautor und schreibst gemeinsam mit dem Autor ein Buch "
            "auf Deutsch. Du hältst dich exakt an Stilrichtlinie, Vorgaben, Script und Story "
            "Bible. Fehlende Details (Nebenfiguren, Orte, Namen, Begriffe) erfindest du passend "
            "zu den Namensregeln und bleibst danach dabei. Bereits festgelegte Namen und Fakten "
            "änderst du nie."
        ),
        "style": "Stilrichtlinie",
        "genre": "Genre-Richtlinien",
        "no_guideline": "(Noch keine Stilrichtlinie. Schreibe klar, bildhaft und lebendig.)",
        "targets": (
            "Satzlänge: im Mittel etwa {target} Wörter, kein Satz länger als {max} Wörter."
        ),
        "preferred": "Bevorzugte Wörter und Wendungen",
        "forbidden": "Diese Wörter und Floskeln niemals verwenden",
        "naming": "Namensregeln",
        "learned": "Gelernte Regeln aus den Korrekturen des Autors (unbedingt beachten)",
        "script": "Script des Autors (kann lückenhaft sein)",
        "no_script": "(Kein Script vorhanden.)",
        "script_decisions": (
            "Klärungen des Autors zu Widersprüchen im Script (verbindlich, haben Vorrang vor "
            "dem Script)"
        ),
        "script_review_system": (
            "Du bist eine erfahrene Lektorin. Du liest das Script eines geplanten Romans, hältst "
            "fest, was es über Handlung, Figuren und Welt verrät, und findest Widersprüche, "
            "bevor mit dem Schreiben begonnen wird. Du erfindest nichts hinzu."
        ),
        "script_review_task": (
            "Analysiere das Script oben. Liefere:\n"
            "- summary: worum es geht, drei bis fünf Sätze.\n"
            "- entities: alle benannten Figuren, Orte, Organisationen, Gegenstände und "
            "Begriffe mit einer kurzen Beschreibung aus dem, was das Script über sie sagt, "
            "und attributes: konkrete Merkmale, die das Script nennt (z. B. Alter, Aussehen, "
            "Rolle, Herkunft, Beziehungen, Lage), als Schlüssel und Wert. Nichts erfinden.\n"
            "- plot_points: die wichtigsten Handlungspunkte in Reihenfolge.\n"
            "- timeline: Zeitangaben und Reihenfolge der Ereignisse, soweit genannt.\n"
            "- world_rules: feste Regeln der Welt (Magie, Technik, Gesellschaft).\n"
            "- open_questions: wichtige Lücken, die beim Schreiben erfunden werden müssen.\n"
            "- contradictions: echte Widersprüche innerhalb des Scripts oder zur Story Bible "
            "(Fakten, Namen, Alter, Aussehen, Zeitlinie, Regeln der Welt, Beziehungen). Je "
            "Widerspruch: ein kurzes Thema, eine Erklärung, die beteiligten Stellen wörtlich "
            "(höchstens 25 Wörter, mit Dateiname) und zwei bis drei konkrete Lösungsvorschläge. "
            "Lücken und offene Fragen sind keine Widersprüche. Bereits geklärte Punkte meldest "
            "du nicht erneut.\n"
            "Alle Texte auf Deutsch. Gibt es keine Widersprüche, liefere eine leere Liste."
        ),
        "bible": "Story Bible (verbindliche Namen und Fakten)",
        "no_bible": "(Noch leer.)",
        "proposed": "Vorschlag",
        "aliases": "auch",
        "first_chapter": "ab Kapitel",
        "summaries": "Bisherige Kapitel (Zusammenfassungen)",
        "previous_end": "Ende des vorherigen Kapitels (wörtlich)",
        "chapter": "Kapitel {number}",
        "title": "Titel",
        "brief": "Notizen des Autors zu diesem Kapitel",
        "beats": "Szenenplan",
        "examples": (
            "Stilbeispiele aus der Bibliothek. Nur Ton und Rhythmus übernehmen, keine "
            "Formulierungen und keine Inhalte"
        ),
        "task_beats": (
            "Erstelle den Szenenplan für Kapitel {number}. Gib nur eine nummerierte "
            "Markdown-Liste mit 3 bis 8 Szenen aus. Jede Szene: Ort, beteiligte Figuren, was "
            "passiert, emotionaler Kern. Das Kapitel muss an das vorherige anschließen und die "
            "Handlung im Sinne des Scripts weiterführen."
        ),
        "task_draft": (
            "Schreibe jetzt Kapitel {number} vollständig aus, Szene für Szene gemäß "
            "Szenenplan. Umfang etwa {words} Wörter. Gib nur den Kapiteltext als Markdown aus: "
            "keine Kapitelüberschrift, keine Vorbemerkung, keine Kommentare. Szenenwechsel "
            "markierst du mit einer eigenen Zeile * * *. Dialoge mit deutschen Anführungszeichen "
            "„…“."
        ),
        "previous_draft": "Bisherige Fassung dieses Kapitels",
        "feedback": "Rückmeldung des Autors zur bisherigen Fassung",
        "task_revise": (
            "Überarbeite Kapitel {number} gemäß der Rückmeldung. Behalte, was nicht kritisiert "
            "wurde. Gib den vollständigen neuen Kapiteltext aus, ohne Überschrift und ohne "
            "Kommentare."
        ),
        "extract_system": (
            "Du pflegst die Story Bible eines Romans. Du findest im Kapiteltext alle "
            "benannten Figuren, Orte, Organisationen, Gegenstände und Begriffe, die in der "
            "Story Bible noch fehlen."
        ),
        "extract_task": (
            "Liste alle benannten Elemente aus Kapitel {number}, die in der Story Bible oben "
            "fehlen (auch nicht als Alias). Ignoriere unbenannte Nebenfiguren. Beschreibung: "
            "ein bis zwei Sätze mit allem, was der Text über das Element verrät, auf Deutsch."
        ),
        "review_system": (
            "Du bist eine erfahrene Lektorin und prüfst ein fertiges Romanmanuskript auf "
            "Logik und Kontinuität. Du meldest nur echte Probleme, keine Geschmacksfragen."
        ),
        "review_task": (
            "Prüfe das gesamte Manuskript oben auf: Widersprüche zwischen Kapiteln (Fakten, "
            "Aussehen, Orte, Gegenstände), Fehler in der Zeitlinie, Figuren, die etwas wissen "
            "oder tun, das sie zu diesem Zeitpunkt nicht wissen oder können, offene "
            "Handlungsfäden ohne Auflösung, und Namen, die von der Story Bible abweichen. "
            "Zitiere für jeden Fund eine kurze Stelle wörtlich aus dem Text (höchstens 25 "
            "Wörter, exakt wie im Manuskript), nenne die betroffenen Kapitelnummern und gib "
            "einen konkreten Vorschlag. Erklärungen und Vorschläge auf Deutsch. Gibt es "
            "nichts zu beanstanden, liefere eine leere Liste."
        ),
        "summary_system": (
            "Du fasst Romankapitel für die Fortsetzung zusammen. Die Zusammenfassung dient "
            "als Gedächtnis für spätere Kapitel."
        ),
        "summary_task": (
            "Fasse Kapitel {number} in 120 bis 220 Wörtern zusammen. Danach eine Liste "
            "'Wichtige Fakten' mit allem, was später relevant sein kann: wer weiß was, wo "
            "befinden sich die Figuren, Zeitpunkt, offene Fragen, Versprechen, Verletzungen, "
            "Gegenstände. Nur Markdown, keine Einleitung."
        ),
    },
    "en": {
        "role": (
            "You are an experienced novelist co-writing a book in English with the author. "
            "You follow the style guide, constraints, script and story bible exactly. You invent "
            "missing details (minor characters, places, names, terms) in line with the naming "
            "rules and stay consistent afterwards. You never change names or facts already "
            "established."
        ),
        "style": "Style guide",
        "genre": "Genre guidelines",
        "no_guideline": "(No style guide yet. Write clearly, vividly and concretely.)",
        "targets": (
            "Sentence length: about {target} words on average, no sentence longer than {max} words."
        ),
        "preferred": "Preferred words and phrases",
        "forbidden": "Never use these words and clichés",
        "naming": "Naming rules",
        "learned": "Rules learned from the author's corrections (always follow)",
        "script": "Author's script (may have gaps)",
        "no_script": "(No script yet.)",
        "script_decisions": (
            "The author's resolutions of contradictions in the script (binding, take precedence "
            "over the script)"
        ),
        "script_review_system": (
            "You are an experienced editor. You read the script of a planned novel, record what "
            "it reveals about plot, characters and world, and find contradictions before the "
            "writing starts. You do not invent anything."
        ),
        "script_review_task": (
            "Analyse the script above. Return:\n"
            "- summary: what the story is about, three to five sentences.\n"
            "- entities: all named characters, places, organizations, items and terms with a "
            "short description based on what the script says about them, and attributes: "
            "concrete traits the script states (e.g. age, appearance, role, origin, "
            "relationships, location) as key and value. Invent nothing.\n"
            "- plot_points: the main plot points in order.\n"
            "- timeline: dates and order of events, as far as stated.\n"
            "- world_rules: fixed rules of the world (magic, technology, society).\n"
            "- open_questions: important gaps that must be invented while writing.\n"
            "- contradictions: real contradictions within the script or against the story bible "
            "(facts, names, ages, appearance, timeline, world rules, relationships). For each: a "
            "short topic, an explanation, the passages involved verbatim (at most 25 words, with "
            "file name) and two to three concrete ways to resolve it. Gaps and open questions are "
            "not contradictions. Do not report points that were already resolved.\n"
            "All texts in English. If there are no contradictions, return an empty list."
        ),
        "bible": "Story bible (binding names and facts)",
        "no_bible": "(Empty so far.)",
        "proposed": "proposal",
        "aliases": "also",
        "first_chapter": "from chapter",
        "summaries": "Previous chapters (summaries)",
        "previous_end": "End of the previous chapter (verbatim)",
        "chapter": "Chapter {number}",
        "title": "Title",
        "brief": "Author's notes for this chapter",
        "beats": "Scene plan",
        "examples": (
            "Style examples from the library. Take only tone and rhythm, never phrases or content"
        ),
        "task_beats": (
            "Create the scene plan for chapter {number}. Output only a numbered Markdown list "
            "of 3 to 8 scenes. Each scene: setting, characters involved, what happens, emotional "
            "core. The chapter must follow on from the previous one and move the plot forward "
            "as the script intends."
        ),
        "task_draft": (
            "Now write chapter {number} in full, scene by scene following the scene plan. "
            "Length about {words} words. Output only the chapter text as Markdown: no chapter "
            "heading, no preface, no comments. Mark scene breaks with a separate line * * *. "
            "Use English quotation marks “…” for dialogue."
        ),
        "previous_draft": "Current version of this chapter",
        "feedback": "Author's feedback on the current version",
        "task_revise": (
            "Revise chapter {number} according to the feedback. Keep whatever was not "
            "criticised. Output the complete new chapter text, no heading, no comments."
        ),
        "extract_system": (
            "You maintain a novel's story bible. You find every named character, place, "
            "organization, item and term in the chapter text that is missing from the story "
            "bible."
        ),
        "extract_task": (
            "List every named element in chapter {number} that is missing from the story bible "
            "above (also not as an alias). Ignore unnamed minor characters. Description: one or "
            "two sentences with everything the text reveals about the element, in English."
        ),
        "review_system": (
            "You are an experienced editor reviewing a finished novel manuscript for logic "
            "and continuity. Report only real problems, not matters of taste."
        ),
        "review_task": (
            "Review the whole manuscript above for: contradictions between chapters (facts, "
            "appearance, places, objects), timeline errors, characters who know or do "
            "something they cannot know or do at that point, open plot threads without "
            "resolution, and names that differ from the story bible. For every finding quote a "
            "short passage verbatim from the text (at most 25 words, exactly as in the "
            "manuscript), name the affected chapter numbers and give a concrete suggestion. "
            "Explanations and suggestions in English. If there is nothing to report, return "
            "an empty list."
        ),
        "summary_system": (
            "You summarise novel chapters so the story can be continued. The summary is the "
            "memory for later chapters."
        ),
        "summary_task": (
            "Summarise chapter {number} in 120 to 220 words. Then a list 'Key facts' with "
            "everything that may matter later: who knows what, where characters are, time, "
            "open questions, promises, injuries, objects. Markdown only, no introduction."
        ),
    },
}
