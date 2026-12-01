"""Prompt texts for series support, per book language."""

S = {
    "de": {
        "recap": "Bisherige Bände der Reihe (Rückblick)",
        "recap_intro": (
            "Dieses Buch ist Band {number} der Reihe „{series}“. Alles aus den früheren "
            "Bänden ist verbindlich: Figuren, Ereignisse, Wissen und Zustände dürfen dem "
            "nicht widersprechen."
        ),
        "volume": "Band {number}: {title}",
        "no_recap": "(Noch kein Rückblick vorhanden.)",
        "summary_system": (
            "Du fasst einen fertigen Roman als Rückblick für die Fortsetzung einer Reihe "
            "zusammen. Der Rückblick dient als Gedächtnis für die folgenden Bände."
        ),
        "summary_task": (
            "Fasse Band {number} („{title}“) anhand der Kapitelzusammenfassungen oben in "
            "300 bis 500 Wörtern zusammen. Danach eine Liste 'Stand am Ende des Bandes': "
            "wo die Figuren sind, wer was weiß, Beziehungen, Verletzungen und Verluste, "
            "wichtige Gegenstände, offene Handlungsfäden. Nur Markdown, keine Einleitung."
        ),
        "chapters": "Kapitelzusammenfassungen",
        "review_task": (
            "Prüfe zusätzlich die Kontinuität zu den früheren Bänden (Rückblick oben): "
            "Widersprüche zu Ereignissen, Zuständen oder Wissen aus früheren Bänden meldest "
            "du mit der Kategorie earlier_volume."
        ),
    },
    "en": {
        "recap": "Earlier volumes of the series (recap)",
        "recap_intro": (
            "This book is volume {number} of the series “{series}”. Everything from the "
            "earlier volumes is binding: characters, events, knowledge and states must not "
            "contradict it."
        ),
        "volume": "Volume {number}: {title}",
        "no_recap": "(No recap yet.)",
        "summary_system": (
            "You summarise a finished novel as a recap for the next book in a series. The "
            "recap is the memory for the following volumes."
        ),
        "summary_task": (
            "Summarise volume {number} (“{title}”) from the chapter summaries above in 300 to "
            "500 words. Then a list 'State at the end of the volume': where the characters "
            "are, who knows what, relationships, injuries and losses, important items, open "
            "plot threads. Markdown only, no introduction."
        ),
        "chapters": "Chapter summaries",
        "review_task": (
            "Also check continuity with the earlier volumes (recap above): report "
            "contradictions with events, states or knowledge from earlier volumes with the "
            "category earlier_volume."
        ),
    },
}
