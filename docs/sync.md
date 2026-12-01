# Kontext-Sync zwischen Geräten

BookForge kann deinen Schreibkontext über ein **eigenes privates GitHub-Repo** mit allen Geräten teilen, auf denen BookForge läuft. Auf einem neuen Gerät startest du damit sofort ein Projekt mit deinem Stil. Was du auf einem Gerät dazulernst, kommt auf den anderen an.

Kosten: keine. GitHub Free erlaubt beliebig viele private Repos, und die synchronisierten Daten sind nur wenige MB groß (kein Git LFS nötig).

## Was synchronisiert wird

| Wird geteilt | Bleibt auf dem Gerät |
|---|---|
| Gelernte Stilregeln (vorgeschlagen, aktiv, abgelehnt) | Referenzbücher (Urheberrecht), nur ihr Fingerabdruck steht in Vorlagen |
| Eigene Texte und freigegebene Kapitel als Stilbeispiele (nur der Text, nicht PDF/EPUB) | Projekte mit Script, Story Bible, Kapiteln |
| Stilvorlagen (Quellen, Wortlisten, Stilrichtlinie, Satzlängen, Namensregeln) | Fine-Tuning-Gewichte, Trainingsdaten, Embedding-Modell |

Die Suchindizes (Embeddings) baut jedes Gerät nach dem Holen selbst auf.

## Einrichten (einmalig)

1. Auf GitHub ein neues **privates** Repo anlegen, z. B. `bookforge-context`. Lass es leer (kein README).
2. Auf jedem Gerät muss Git Zugriff auf GitHub haben, und zwar ohne Rückfrage im Terminal:
   - **Windows:** Git für Windows bringt den Git Credential Manager mit. Einmal in einem Terminal `git ls-remote https://github.com/<dein-name>/bookforge-context.git` ausführen und im Browserfenster anmelden. Danach HTTPS-Adresse verwenden.
   - **SSH (alle Systeme):** SSH-Key bei GitHub hinterlegen und einmal `ssh -T git@github.com` ausführen, damit der Host bekannt ist. Danach die SSH-Adresse verwenden.
3. In der Datei `.env` im BookForge-Ordner eintragen und BookForge neu starten:

   ```
   BOOKFORGE_SYNC_REPO=https://github.com/<dein-name>/bookforge-context.git
   # optional
   BOOKFORGE_SYNC_BRANCH=main
   BOOKFORGE_DEVICE_NAME=Laptop
   ```

Auf dem Dashboard erscheint dann die Kachel **Kontext-Sync**.

## Arbeiten mit mehreren Geräten

- **Beim Start** holt BookForge automatisch den aktuellen Stand. Ohne Internet startet es trotzdem normal.
- **Hochladen** schickt deine Änderungen ins Repo. Vorher wird immer erst geholt, damit nichts verloren geht. Die Kachel zeigt, wie viele lokale Änderungen noch nicht hochgeladen sind.
- **Gleichzeitige Änderungen:** Pro Regel, Text oder Vorlage gewinnt die neuere Änderung. Löschen wird ebenfalls übertragen.
- **Stilvorlagen:** Im Stil-Tab eines Projekts „Als Stilvorlage speichern“ wählen. Beim Anlegen eines neuen Projekts die Vorlage auswählen. Fehlt ein Referenzbuch der Vorlage auf diesem Gerät, zeigt BookForge das an. Lädst du dasselbe Buch hier in die Bibliothek, erkennt die Vorlage es automatisch.
- Ein eigener Text, den du auf „Referenz“ umstellst, wird auf den anderen Geräten entfernt.

## Technik

- Der lokale Klon liegt in `data/sync/repo/`. Die Datenbank ist der Punkt, an dem zusammengeführt wird. Git dient nur zum Transport, deshalb gibt es keine Merge-Konflikte zum Auflösen.
- Aufbau des Repos: `rules/<id>.json`, `texts/<id>/meta.json` + `text.md`, `templates/<id>.json`, `manifest.json`.
- BookForge speichert kein Token. Die Anmeldung läuft über das Git-Login des Geräts.
- Code: `backend/app/sync/`, API unter `/api/sync` und `/api/style-templates`.
