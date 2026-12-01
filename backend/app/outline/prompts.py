"""Prompt texts for outline, plot threads and setups per book language."""

T = {
    "de": {
        "outline": "Platz im Buchplan",
        "position": "Kapitel {number} von {total} (geplant).",
        "not_planned": (
            "Kapitel {number} ist im Buchplan (bisher {total} Kapitel) noch nicht vorgesehen."
        ),
        "goal": "Ziel des Kapitels",
        "events": "Schlüsselereignisse",
        "pov": "Perspektive",
        "notes": "Notizen",
        "next": "Danach im Buchplan",
        "follow": (
            "Halte dich an den Buchplan: Das Kapitel erreicht sein Ziel und enthält seine "
            "Schlüsselereignisse. Nimm Ereignisse späterer Kapitel nicht vorweg."
        ),
        "threads": "Offene Handlungsfäden",
        "thread_line": "{title} ({status}, seit Kapitel {since})",
        "proposal": "Vorschlag",
        "last": "zuletzt",
        "setups": "Offene Vorausdeutungen (Setups)",
        "setup_payoff": "erwartete Auflösung",
        "planted": "gesetzt in Kapitel {number}",
        "payoff_planned": "Auflösung geplant in Kapitel {number}",
        "due": "JETZT FÄLLIG",
        "overdue": "ÜBERFÄLLIG",
        "to_plant": "In diesem Kapitel anzulegen (Vorausdeutung)",
        "threads_hint": (
            "Führe offene Fäden weiter, wo es passt, und löse fällige Vorausdeutungen ein. "
            "Löse nichts vorzeitig auf, was der Buchplan für später vorsieht."
        ),
        "status": {"opened": "eröffnet", "developed": "entwickelt", "resolved": "aufgelöst"},
        "outline_system": (
            "Du bist ein erfahrener Romanautor und Plot-Architekt. Du entwirfst den "
            "Kapitelplan eines ganzen Romans: klarer Spannungsbogen, keine ziellose Mitte, "
            "jeder eröffnete Faden wird aufgelöst, jede Vorausdeutung eingelöst."
        ),
        "written": "Bereits geschriebene Kapitel (Zusammenfassungen, verbindlich)",
        "current_outline": "Bisheriger Buchplan des Autors (als Ausgangspunkt verwenden)",
        "author_wishes": "Wünsche des Autors zum Buchplan",
        "outline_task": (
            "Entwirf den vollständigen Kapitelplan für das ganze Buch auf Deutsch. "
            "{count} Jedes Kapitel hat etwa {words} Wörter. Die bereits geschriebenen Kapitel "
            "übernimmst du unverändert als erste Einträge. Pro Kapitel: Titel, Ziel (was "
            "sich für Handlung und Figuren ändert, ein bis zwei Sätze), Schlüsselereignisse "
            "(Markdown-Liste) und Perspektivfigur. Das Script ist die Grundlage: Übernimm "
            "seine Handlung, Plotpunkte und Reihenfolge so vollständig wie möglich und verteile "
            "sie auf die Kapitel. Erfinde nur dort, wo das Script Lücken lässt, und dann im Sinne "
            "des Genres. Liste außerdem die Handlungsfäden des Scripts (opened_chapter und "
            "resolved_chapter: Kapitel, in dem sie eröffnet und aufgelöst werden) und die "
            "Vorausdeutungen (Kapitel, in dem sie gesetzt werden, erwartete Auflösung und deren "
            "Kapitel). Ist ein Kapitel nicht sinnvoll festzulegen, gib 0 an (flexibel)."
        ),
        "script_basis": "Ergebnis der Script-Analyse",
        "plot_points": "Plotpunkte",
        "timeline": "Zeitleiste",
        "open_questions": "Offene Fragen und Lücken",
        "known_plan": "Bereits erfasste Handlungsfäden und Vorausdeutungen (nicht wiederholen)",
        "derive_system": (
            "Du bist ein erfahrener Lektor und Plot-Architekt. Du liest ein Script und hältst "
            "die Handlungsfäden und Vorausdeutungen fest, die es anlegt."
        ),
        "derive_task": (
            "Leite aus dem Script die Handlungsfäden (Erzählstränge, Konflikte, Geheimnisse, "
            "Beziehungen, die über mehrere Kapitel laufen) und die Vorausdeutungen (Hinweise, "
            "Andeutungen, Tschechows Gewehre mit späterer Auflösung) ab. Halte dich an das, "
            "was das Script anlegt; ergänze nur Vorausdeutungen, die eine im Script vorhandene "
            "Wendung oder Enthüllung vorbereiten. Ordne sie den Kapiteln des Buchplans zu "
            "(opened_chapter, resolved_chapter, planted_chapter, payoff_chapter). Wo das nicht "
            "eindeutig ist oder es keinen Buchplan gibt, gib 0 an (flexibel). Bereits erfasste "
            "Fäden und Vorausdeutungen nicht wiederholen. Alle Texte kurz und auf Deutsch."
        ),
        "to_open": "In diesem Kapitel zu eröffnen (Handlungsfaden)",
        "open_planned": "Eröffnung geplant in Kapitel {number}",
        "resolve_planned": "Auflösung geplant in Kapitel {number}",
        "count_fixed": "Das Buch hat genau {n} Kapitel.",
        "count_free": "Wähle eine passende Kapitelanzahl für einen Roman dieses Genres.",
        "track_system": (
            "Du bist Lektorin und führst Buch über die Handlungsfäden und Vorausdeutungen "
            "eines Romans. Du meldest nur, was im Kapiteltext tatsächlich passiert."
        ),
        "known_threads": "Bekannte Handlungsfäden (mit ID)",
        "known_setups": "Offene Vorausdeutungen (mit ID)",
        "none": "(keine)",
        "track_task": (
            "Analysiere Kapitel {number}. thread_events: bekannte Fäden, die in diesem Kapitel "
            "weiterentwickelt (developed) oder aufgelöst (resolved) werden, mit kurzer Notiz. "
            "new_threads: neue Handlungsfäden, die dieses Kapitel eröffnet und die über das "
            "Kapitel hinaus offen bleiben. new_setups: neue Vorausdeutungen, Andeutungen oder "
            "Tschechows Gewehre, die eine spätere Auflösung erwarten lassen, mit erwarteter "
            "Auflösung und, falls der Buchplan es nahelegt, dem Kapitel der Auflösung (sonst "
            "0). payoffs: bekannte Vorausdeutungen, die in diesem Kapitel eingelöst werden. "
            "Alle Texte kurz und auf Deutsch. Leere Listen, wenn nichts zutrifft."
        ),
        "review_plan": (
            "Vom Autor verfolgte Handlungsfäden und Vorausdeutungen (prüfe, ob sie im "
            "Manuskript aufgelöst werden)"
        ),
    },
    "en": {
        "outline": "Place in the book outline",
        "position": "Chapter {number} of {total} (planned).",
        "not_planned": (
            "Chapter {number} is not part of the book outline yet (so far {total} chapters)."
        ),
        "goal": "Chapter goal",
        "events": "Key events",
        "pov": "Point of view",
        "notes": "Notes",
        "next": "Next in the outline",
        "follow": (
            "Follow the outline: the chapter reaches its goal and contains its key events. "
            "Do not anticipate events planned for later chapters."
        ),
        "threads": "Open plot threads",
        "thread_line": "{title} ({status}, since chapter {since})",
        "proposal": "proposal",
        "last": "latest",
        "setups": "Open setups (foreshadowing)",
        "setup_payoff": "expected payoff",
        "planted": "planted in chapter {number}",
        "payoff_planned": "payoff planned in chapter {number}",
        "due": "DUE NOW",
        "overdue": "OVERDUE",
        "to_plant": "To plant in this chapter (foreshadowing)",
        "threads_hint": (
            "Develop open threads where it fits and pay off setups that are due. Do not "
            "resolve anything early that the outline plans for later."
        ),
        "status": {"opened": "opened", "developed": "developed", "resolved": "resolved"},
        "outline_system": (
            "You are an experienced novelist and plot architect. You design the chapter "
            "outline of a whole novel: a clear arc, no aimless middle, every opened thread is "
            "resolved and every setup paid off."
        ),
        "written": "Chapters already written (summaries, binding)",
        "current_outline": "The author's current outline (use as a starting point)",
        "author_wishes": "The author's wishes for the outline",
        "outline_task": (
            "Design the complete chapter outline for the whole book in English. {count} "
            "Each chapter has about {words} words. Keep the chapters already written unchanged "
            "as the first entries. Per chapter: title, goal (what changes for plot and "
            "characters, one or two sentences), key events (Markdown list) and point-of-view "
            "character. The script is the basis: take over its plot, plot points and order as "
            "completely as possible and distribute them over the chapters. Only invent where "
            "the script leaves gaps, and then true to the genre. Also list the script's plot "
            "threads (opened_chapter and resolved_chapter: the chapters where each opens and is "
            "resolved) and the setups (chapter where planted, expected payoff and its chapter). "
            "If a chapter cannot sensibly be fixed, give 0 (flexible)."
        ),
        "script_basis": "Result of the script analysis",
        "plot_points": "Plot points",
        "timeline": "Timeline",
        "open_questions": "Open questions and gaps",
        "known_plan": "Plot threads and setups already tracked (do not repeat)",
        "derive_system": (
            "You are an experienced editor and plot architect. You read a script and record "
            "the plot threads and setups it establishes."
        ),
        "derive_task": (
            "Derive the plot threads (storylines, conflicts, secrets, relationships running "
            "across several chapters) and the setups (hints, foreshadowing, Chekhov's guns "
            "with a later payoff) from the script. Stick to what the script establishes; only "
            "add setups that prepare a twist or reveal present in the script. Assign them to "
            "the chapters of the outline (opened_chapter, resolved_chapter, planted_chapter, "
            "payoff_chapter). Where that is not clear or there is no outline, give 0 "
            "(flexible). Do not repeat threads and setups already tracked. All texts short and "
            "in English."
        ),
        "to_open": "To open in this chapter (plot thread)",
        "open_planned": "opening planned in chapter {number}",
        "resolve_planned": "resolution planned in chapter {number}",
        "count_fixed": "The book has exactly {n} chapters.",
        "count_free": "Choose a suitable number of chapters for a novel of this genre.",
        "track_system": (
            "You are an editor keeping track of a novel's plot threads and setups. You only "
            "report what actually happens in the chapter text."
        ),
        "known_threads": "Known plot threads (with ID)",
        "known_setups": "Open setups (with ID)",
        "none": "(none)",
        "track_task": (
            "Analyse chapter {number}. thread_events: known threads that are developed "
            "(developed) or resolved (resolved) in this chapter, with a short note. "
            "new_threads: new plot threads this chapter opens that stay open beyond it. "
            "new_setups: new foreshadowing, hints or Chekhov's guns that promise a later "
            "payoff, with the expected payoff and, if the outline suggests it, the chapter of "
            "the payoff (otherwise 0). payoffs: known setups paid off in this chapter. All "
            "texts short and in English. Empty lists if nothing applies."
        ),
        "review_plan": (
            "Plot threads and setups tracked by the author (check whether the manuscript "
            "resolves them)"
        ),
    },
}
