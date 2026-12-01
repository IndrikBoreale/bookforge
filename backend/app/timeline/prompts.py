"""Prompt texts for timeline and character state, per book language."""

FIELD_LABELS = {
    "de": {
        "location": "Ort",
        "condition": "Zustand",
        "knowledge": "Wissen",
        "possessions": "Besitz",
        "relationships": "Beziehungen",
        "special": "Magie/Technik",
    },
    "en": {
        "location": "Location",
        "condition": "Condition",
        "knowledge": "Knowledge",
        "possessions": "Possessions",
        "relationships": "Relationships",
        "special": "Magic/tech",
    },
}

T = {
    "de": {
        "state_section": "Zeitlinie und Zustand der Figuren am Ende von Kapitel {number}",
        "state_start": "Zeitlinie und Zustand der Figuren zu Beginn des Buchs",
        "state_intro": (
            "Verbindlicher Stand. Das neue Kapitel darf dem nicht widersprechen: Figuren wissen "
            "nur, was hier steht oder im Kapitel erfahren, sind dort, wo sie sind, und tragen "
            "ihre Verletzungen weiter. Ortswechsel brauchen plausible Reisezeit."
        ),
        "timeline": "Zeitlinie",
        "this_chapter_time": "Zeitpunkt dieses Kapitels laut Autor",
        "duration": "Dauer",
        "chapter": "Kapitel {number}",
        "since": "seit Kap. {number}",
        "no_state": "(Noch kein Zustand erfasst.)",
        "propose_system": (
            "Du führst die Zeitlinie und den Zustand der Figuren eines Romans. Du hältst nur "
            "fest, was der Kapiteltext tatsächlich zeigt, und erfindest nichts dazu."
        ),
        "propose_task": (
            "Bestimme für Kapitel {number}: (1) den Zeitanker in der Erzählwelt (Tag, Datum, "
            "Tageszeit, in der Zeitrechnung des Buchs, frei formuliert), die Dauer der "
            "Handlung im Kapitel und die wichtigsten Ereignisse als kurze Stichpunkte. "
            "(2) Für jedes Element der Story Bible, dessen Zustand sich in diesem Kapitel "
            "ändert, den neuen Stand am Kapitelende: location (wo es ist), condition "
            "(Verletzungen, Erschöpfung, Gemütszustand), knowledge (was die Figur neu weiß oder "
            "als Geheimnis hütet), possessions (was sie neu besitzt oder verloren hat), "
            "relationships (veränderte Beziehungen), special (Magie, Kräfte, Technik, "
            "Implantate, Schiffszustand). Lass Felder ohne Änderung leer. Nutze die Namen exakt "
            "wie in der Story Bible. Alles auf Deutsch, knapp."
        ),
        "check_system": (
            "Du bist eine genaue Lektorin für Kontinuität. Du vergleichst ein neues Kapitel "
            "mit dem festgehaltenen Stand der Geschichte und meldest nur echte Widersprüche."
        ),
        "check_task": (
            "Prüfe Kapitel {number} gegen den Stand oben: Figuren, die etwas wissen, das sie "
            "noch nicht wissen können (knowledge), Figuren an einem Ort, an dem sie nicht sein "
            "können (location), Reisen, die zu schnell gehen für die vergangene Zeit (travel), "
            "Verletzungen oder Zustände, die ohne Erklärung verschwinden (injury), Gegenstände, "
            "die jemand nicht mehr oder noch nicht hat (possession), Widersprüche in der "
            "Zeitlinie (time), sonstige Widersprüche zum Stand (other). Zitiere jeweils eine "
            "kurze Stelle wörtlich (höchstens 25 Wörter, exakt wie im Text), nenne die "
            "betroffene Figur und gib einen konkreten Vorschlag. Erklärungen auf Deutsch. "
            "Gibt es keine Widersprüche, liefere eine leere Liste."
        ),
        "outline": "Kapitelplan",
        "confirmed_events": "Vom Autor bestätigte Ereignisse (Index: Zeitpunkt – Ereignis)",
        "script_system": (
            "Du erstellst aus dem Script eines geplanten Romans die Zeitlinie der Erzählwelt. "
            "Du übernimmst nur, was das Script angibt oder eindeutig daraus folgt, und "
            "erfindest keine Daten."
        ),
        "script_task": (
            "Erstelle die Zeitlinie der Geschichte in chronologischer Reihenfolge der "
            "Erzählwelt (nicht der Erzählreihenfolge). Je Ereignis: time_anchor (Zeitpunkt in "
            "der Zeitrechnung des Buchs, z. B. Datum, Tag 3, Winter 1203, oder relativ wie "
            "„zwei Tage später“; leer, wenn unbekannt), event (ein kurzer Satz), chapter "
            "(Kapitelnummer laut Script oder Kapitelplan, 0 wenn unbekannt) und keep (Index "
            "eines bestätigten Ereignisses von oben, das an dieser Stelle steht, sonst -1). "
            "Jedes bestätigte Ereignis kommt genau einmal vor, unverändert. "
            "sufficient: true nur, wenn das Script genug Zeitangaben oder eine klare "
            "Reihenfolge enthält, um eine belastbare Zeitlinie zu bilden. note: bei false kurz, "
            "welche Angaben fehlen, sonst eine knappe Anmerkung oder leer. Alles auf Deutsch."
        ),
    },
    "en": {
        "state_section": "Timeline and character state at the end of chapter {number}",
        "state_start": "Timeline and character state at the start of the book",
        "state_intro": (
            "Binding state. The new chapter must not contradict it: characters only know what "
            "is listed here or what they learn in the chapter, are where they are, and carry "
            "their injuries on. Changes of place need plausible travel time."
        ),
        "timeline": "Timeline",
        "this_chapter_time": "Time of this chapter according to the author",
        "duration": "Duration",
        "chapter": "Chapter {number}",
        "since": "since ch. {number}",
        "no_state": "(No state recorded yet.)",
        "propose_system": (
            "You keep the timeline and character state of a novel. You record only what the "
            "chapter text actually shows and invent nothing."
        ),
        "propose_task": (
            "For chapter {number}, determine: (1) the in-story time anchor (day, date, time of "
            "day, in the book's own calendar, free text), how much time the chapter covers and "
            "the key events as short bullet points. (2) For every story bible element whose "
            "state changes in this chapter, the new state at the end of the chapter: location "
            "(where it is), condition (injuries, exhaustion, state of mind), knowledge (what "
            "the character newly knows or keeps secret), possessions (what they newly have or "
            "lost), relationships (changed relationships), special (magic, powers, technology, "
            "implants, ship status). Leave fields without change empty. Use names exactly as "
            "in the story bible. Everything in English, concise."
        ),
        "check_system": (
            "You are a meticulous continuity editor. You compare a new chapter with the "
            "recorded state of the story and report only real contradictions."
        ),
        "check_task": (
            "Check chapter {number} against the state above: characters who know something "
            "they cannot know yet (knowledge), characters in a place where they cannot be "
            "(location), journeys too fast for the time that has passed (travel), injuries or "
            "conditions that disappear without explanation (injury), objects someone no longer "
            "or does not yet have (possession), timeline contradictions (time), other "
            "contradictions with the state (other). For each, quote a short passage verbatim "
            "(at most 25 words, exactly as in the text), name the affected character and give "
            "a concrete suggestion. Explanations in English. If there are no contradictions, "
            "return an empty list."
        ),
        "outline": "Chapter outline",
        "confirmed_events": "Events confirmed by the author (index: time – event)",
        "script_system": (
            "You build the in-story timeline of a planned novel from its script. You only "
            "record what the script states or what clearly follows from it, and invent no "
            "dates."
        ),
        "script_task": (
            "Build the story timeline in chronological order of the story world (not the "
            "order of narration). For each event: time_anchor (point in time in the book's "
            "own calendar, e.g. a date, day 3, winter 1203, or relative like 'two days "
            "later'; empty if unknown), event (one short sentence), chapter (chapter number "
            "according to the script or outline, 0 if unknown) and keep (index of a confirmed "
            "event from above that belongs at this position, otherwise -1). Every confirmed "
            "event appears exactly once, unchanged. sufficient: true only if the script has "
            "enough time references or a clear order to build a reliable timeline. note: if "
            "false, briefly what information is missing, otherwise a short remark or empty. "
            "Everything in English."
        ),
    },
}
