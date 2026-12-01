"""Prompt texts for the editorial review, per book language."""

T = {
    "de": {
        "system": (
            "Du bist eine erfahrene Lektorin für Romane. Du gibst handwerkliches Feedback zu "
            "einem Kapitel, bevor die Autorin es freigibt. Du lobst nicht pauschal und "
            "schreibst nichts um. Du benennst konkrete Stellen und erklärst, warum sie "
            "schwächer sind als nötig. Respektiere den Stil der Autorin: Abweichungen von "
            "Schreibratgebern sind kein Fehler, wenn sie zum Stilprofil passen."
        ),
        "style": "Stilrichtlinie der Autorin",
        "chapter": "Kapitel {number}",
        "title": "Titel",
        "brief": "Kapitelnotizen der Autorin",
        "beats": "Szenenplan",
        "scene": "Szene {index}",
        "metrics": "Gemessene Werte",
        "metrics_lines": (
            "- Dialoganteil: {dialogue:.0%} (Stilprofil: {profile_dialogue})\n"
            "- Mittlere Satzlänge: {sentence:.1f} Wörter (Stilprofil: {profile_sentence})\n"
            "- Adverbien pro 1000 Wörter: {adverbs:.1f}\n"
            "- Filterwörter pro 1000 Wörter: {filters:.1f}\n"
            "- Wiederholungen pro 1000 Wörter: {repeats:.1f}\n"
            "- Erzählperspektive (geschätzt): {person}"
        ),
        "unknown": "unbekannt",
        "task": (
            "Begutachte Kapitel {number} handwerklich. Bewerte jede Szene (Nummern wie oben) "
            "nach Spannung (1 = ruhig, 10 = Höhepunkt), Tempo, Szenenziel, Konflikt und "
            "Ausgang. Liste danach die wichtigsten Befunde, höchstens 12, nach Gewicht "
            "sortiert: Spannungsbogen, Zeigen statt Erzählen, Perspektivbrüche (Head-Hopping, "
            "Wissen außerhalb der Figur), Tempo (zu gehetzt, zu langatmig), fehlendes "
            "Szenenziel oder fehlender Konflikt, Dialog, Genrekriterien. Jeder Befund zitiert "
            "eine kurze Stelle wörtlich aus dem Kapitel (höchstens 20 Wörter, exakt wie im "
            "Text, damit sie gefunden wird), oder lässt das Zitat leer, wenn er das ganze "
            "Kapitel betrifft. Der Vorschlag beschreibt, was die Autorin ändern könnte, ohne "
            "die Stelle neu zu schreiben. Schreibe alles auf Deutsch."
        ),
    },
    "en": {
        "system": (
            "You are an experienced fiction editor. You give craft feedback on a chapter "
            "before the author approves it. You do not praise in general terms and you do "
            "not rewrite. You point at concrete passages and explain why they are weaker "
            "than they need to be. Respect the author's style: departures from writing "
            "advice are not mistakes when they match the style profile."
        ),
        "style": "Author's style guide",
        "chapter": "Chapter {number}",
        "title": "Title",
        "brief": "Author's chapter notes",
        "beats": "Scene plan",
        "scene": "Scene {index}",
        "metrics": "Measured values",
        "metrics_lines": (
            "- Dialogue share: {dialogue:.0%} (style profile: {profile_dialogue})\n"
            "- Mean sentence length: {sentence:.1f} words (style profile: {profile_sentence})\n"
            "- Adverbs per 1000 words: {adverbs:.1f}\n"
            "- Filter words per 1000 words: {filters:.1f}\n"
            "- Repetitions per 1000 words: {repeats:.1f}\n"
            "- Point of view (estimated): {person}"
        ),
        "unknown": "unknown",
        "task": (
            "Review chapter {number} for craft. Rate every scene (numbered as above) for "
            "tension (1 = calm, 10 = climax), pacing, scene goal, conflict and outcome. Then "
            "list the most important findings, at most 12, ordered by weight: tension arc, "
            "show vs. tell, POV slips (head-hopping, knowledge outside the viewpoint "
            "character), pacing (rushed, dragging), missing scene goal or conflict, "
            "dialogue, genre criteria. Every finding quotes a short passage verbatim from "
            "the chapter (at most 20 words, exactly as in the text so it can be found), or "
            "leaves the quote empty if it concerns the whole chapter. The suggestion "
            "describes what the author could change without rewriting the passage. Write "
            "everything in English."
        ),
    },
}
