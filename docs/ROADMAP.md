# BookForge Roadmap

Diese Datei ist die gemeinsame Grundlage für alle Arbeitssitzungen. Neue Sessions lesen sie zuerst, zusammen mit `CLAUDE.md` und `README.md`.

## Ziel

Ein lokal laufendes Tool, das mit dem Stil des Autors, einem (lückenhaften) Script und festen Vorgaben Bücher Kapitel für Kapitel schreibt.

- Jedes Kapitel wird manuell freigegeben, bevor das nächste entsteht.
- Fehlende Figuren, Orte und Begriffe erfindet das Tool. Sie landen in der Story Bible und gelten für alle späteren Kapitel.
- Am Ende laufen Logik-, Rechtschreib- und Stilprüfungen über das ganze Buch.
- Das System lernt aus den Korrekturen des Autors und später per Fine-Tuning.
- Ergebnis: eine DOCX-Datei, die sich direkt in Kindle Create importieren und über KDP veröffentlichen lässt.

## Feste Entscheidungen

| Thema | Entscheidung |
|---|---|
| Sprachmodell | Claude API, Standard Claude Opus 5.5, Modell-IDs in `.env` änderbar |
| Oberfläche | Lokale Web-UI (React + Vite), Deutsch und Englisch umschaltbar |
| Backend | Python 3.12, FastAPI, uv |
| Buchsprache | Primär Deutsch, Übersetzung DE nach EN als eigene Funktion |
| Script | Markdown-, Text-, EPUB- oder PDF-Dateien (EPUB/PDF werden beim Hochladen in Markdown umgewandelt) |
| Eigener Stil | Eigene Texte zählen standardmäßig dreifach gegenüber Referenzbüchern |
| Hardware für Fine-Tuning | RTX 3060 mit 12 GB |
| Daten | Alles in `data/` (gitignored). Bücher, Manuskripte und Keys kommen nie ins Repo |
| Git | Jede Änderung per Branch und PR. Gemergt wird nur vom Owner (siehe `CLAUDE.md`) |
| Export | DOCX für Kindle Create, zusätzlich Markdown und EPUB |

## Meilensteine

| | Inhalt | Stand |
|---|---|---|
| M0 | Grundgerüst, CI, Repo-Regeln | erledigt |
| M1 | Projekte, Script-Import, Story Bible, DE/EN-Oberfläche | erledigt |
| M2 | Bibliothek (PDF/EPUB/TXT/MD), Stilkennzahlen, Stilprofil, Stilrichtlinie | erledigt |
| M3 | Kapitel-Pipeline: Szenenplan, Entwurf, Überarbeitung, Freigabe | erledigt |
| M4 | Prüfungen pro Kapitel: LanguageTool, Satzlängen, Wortlisten, Namen | erledigt |
| M5 | Prüfungen über das ganze Buch und Kindle-Create-Export | erledigt |
| M6 | Übersetzung DE nach EN mit Glossar | erledigt |
| M7 | Lernen aus Feedback | erledigt |
| M8 | Fine-Tuning eines lokalen Modells | erledigt (Training lokal in WSL2) |
| M9 | Genre pro Projekt (Fantasy/SciFi), Genre-Richtlinien, Stilmodell je Genre | erledigt |
| M10 | Kontext-Sync zwischen Geräten über ein privates GitHub-Repo | erledigt (Anleitung: docs/sync.md) |

## Geplante Funktionen im Detail

### M3 Kapitel-Pipeline
- Kapitel werden der Reihe nach angelegt. Ein neues Kapitel ist erst möglich, wenn alle vorherigen freigegeben sind.
- Ablauf pro Kapitel: Notizen zum Kapitel, Szenenplan (Claude schlägt vor, der Autor bearbeitet), Entwurf (live gestreamt), Bearbeiten im Editor, Neu schreiben mit Feedback, Freigabe.
- Kontext für Claude: Script, Story Bible, Stilrichtlinie und Vorgaben, Zusammenfassungen aller früheren Kapitel, Ende des vorherigen Kapitels im Wortlaut, passende Stilbeispiele aus der Bibliothek.
- Nach jedem Entwurf schlägt Claude neue Figuren, Orte und Begriffe als Bible-Einträge vor.
- Jede Fassung wird als Version gespeichert (Grundlage für M7).
- Bei Freigabe: Zusammenfassung erzeugen, Vorschläge bestätigen, Kapitel als Markdown-Datei ablegen.

### M4 Prüfungen pro Kapitel
- LanguageTool lokal per Docker, Namen aus der Story Bible als Projekt-Wörterbuch.
- Sätze über der Maximallänge, verbotene Wörter, unbekannte oder abweichend geschriebene Namen.
- Ergebnisse direkt im Text markiert.

### M5 Gesamtprüfung und Export
- Logik und Kontinuität über alle Kapitel (Widersprüche, offene Handlungsfäden, Wissensfehler von Figuren), Stil-Drift, Wiederholungen.
- DOCX für Kindle Create: Kapiteltitel als Überschrift 1, Seitenumbruch vor jedem Kapitel, saubere Formatvorlagen, Titelei, keine Kopf-/Fußzeilen, korrekte Anführungszeichen je Sprache.
- Prüfung vor dem Export: leere Kapitel, fehlende Titel, offene Rechtschreibfehler.

### M6 Übersetzung
- Übersetzungsprojekt wird aus einem fertigen deutschen Projekt abgeleitet.
- Glossar aus der Story Bible: pro Eintrag festlegen, ob der Name bleibt oder übersetzt wird.
- Kapitelweise Übersetzung, Freigabe trotzdem pro Kapitel, danach englische Prüfungen.

### M7 Lernen aus Feedback
- Unterschiede zwischen Entwurf und freigegebener Fassung plus Kommentare werden zu Stilregeln verdichtet.
- Regeln gelten projektübergreifend und sind im UI bestätig- und löschbar.
- Freigegebene Passagen werden zu Stilbeispielen.

### M8 Fine-Tuning
- QLoRA auf einem 7-8B-Modell auf der RTX 3060, trainiert vor allem auf eigenen und freigegebenen Texten.
- Einsatz als lokaler Stil-Überarbeiter und Stil-Bewerter. Claude bleibt der Hauptautor.

### M9 Genre
- Beim Anlegen eines Projekts ist das Genre Pflicht: Fantasy oder Science Fiction. Altprojekte ohne Genre laufen weiter, bekommen aber einen Hinweis und keine Genre-Richtlinien.
- Genre-Wissen aus einer Recherche (docs/GENRES.md) liegt als freigegebene Standard-Richtlinien in `backend/app/genres/data/*.yaml`: Subgenre-Ton, Autor-Richtlinien, Prüfkriterien, Story-Bible-Hinweise, Sprachhinweise.
- Pro Projekt: Subgenre, Anglizismen-Toleranz, Info-Dump-Schwelle, einzelne Richtlinien abwählen, eigene ergänzen.
- Einsatz: Richtlinien im System-Prompt, Prüfkriterien beim Neu schreiben und in der Gesamtprüfung, Bible-Hinweise bei der Entitäten-Extraktion, Genre in Stilrichtlinien-Erzeugung und Übersetzung.
- Stilmodell: ein Adapter je Sprache und Genre, eigener Server-Port je Genre (8020/8021). Lernregeln optional pro Genre.
### M10 Kontext-Sync
- Gelernte Regeln, eigene Texte (inkl. freigegebener Kapitel) und Stilvorlagen liegen zusätzlich in einem privaten Git-Repo und werden auf allen Geräten abgeglichen.
- Holen beim Start, Hochladen per Knopf. Zusammengeführt wird in der Datenbank, pro Eintrag gewinnt die neuere Änderung, Löschungen werden als Grabsteine übertragen.
- Stilvorlagen machen das Stilprofil eines Projekts für neue Projekte wiederverwendbar. Quellen werden über Sync-ID bzw. Text-Fingerabdruck aufgelöst.

## Offene Fragen

Hier sammeln, was vor einem Meilenstein geklärt werden muss. Planungsergebnisse aus anderen Sessions als eigene Datei unter `docs/` ablegen und hier verlinken.

- M6 entschieden: US-Englisch, Claude schlägt Namensübersetzungen vor (Personennamen bleiben), Übersetzung aller Kapitel per Batch-API, Freigabe pro Kapitel.
- M5 entschieden: nur E-Book, Überschrift „Kapitel N“ mit Titel, Szenenwechsel * * *, Zusatzseiten Impressum, Danksagung, Über den Autor.
- M9 entschieden: nur Fantasy und SciFi als Pflichtauswahl, Adapter pro Genre, Lernregeln optional pro Genre, Recherche-Inhalte vollständig übernommen (Freigabe im Chat, pro Projekt in der App anpassbar).
- M10 entschieden: eigenes privates Repo (nicht das Code-Repo), kein Git LFS. Referenzbücher, Projekte und Modellgewichte werden nicht synchronisiert. Anmeldung über das Git-Login des Geräts, kein Token in BookForge.
- M8 entschieden: Stil-Überarbeiter und Stil-Bewertung, Training in WSL2, Textmenge zeigt BookForge mit Ampel an. Standard-Basismodell in finetune/train.py, über --base-model änderbar.

## Hinweise für parallele Sessions

- Code entsteht nacheinander, nicht parallel, um Konflikte zwischen PRs zu vermeiden.
- Recherche und Planung für unabhängige Themen (Export, Fine-Tuning) können parallel laufen. Ergebnisse als Datei unter `docs/` per PR einreichen.
