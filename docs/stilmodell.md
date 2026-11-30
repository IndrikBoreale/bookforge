# Lokales Stilmodell (M8)

Das Stilmodell ist ein kleines Sprachmodell (7 bis 8 Milliarden Parameter), das auf deinen eigenen Texten nachtrainiert wird und auf deiner Grafikkarte läuft. Es schreibt keine Kapitel. Dafür bleibt Claude zuständig. Es kann zwei Dinge:

- **Stil bewerten:** In der Kapitelansicht markiert es Absätze, die untypisch für dich klingen (Stilnähe 0 bis 100).
- **Überarbeiten:** Es formt einen Absatz in deine Wortwahl um. Du siehst Vorher und Nachher und übernimmst nur, was passt.

**Ein Modell je Genre (seit M9):** Für Fantasy und Science Fiction wird je ein eigenes Modell trainiert und gestartet. Eigene Texte in der Bibliothek ohne Genre zählen für beide, Texte mit Genre nur für dieses. Korrekturen fließen nur aus Projekten des jeweiligen Genres ein. Jedes Projekt nutzt automatisch das Modell seines Genres.

Voraussetzungen: Windows mit NVIDIA-Grafikkarte (mindestens 12 GB, z. B. RTX 3060), etwa 30 GB freier Speicher, WSL2.

## 1. Trainingsdaten in BookForge erstellen

1. Lade unter **Bibliothek** deine eigenen Texte mit der Art **Eigener Text** hoch. Freigegebene Kapitel kommen automatisch dazu.
2. Öffne die Seite **Stilmodell** und wähle Sprache und Genre. Die Ampel zeigt, ob die Menge reicht:
   - unter 20.000 Wörter: zu wenig
   - 20.000 bis 50.000 Wörter: erster Versuch
   - ab 50.000 Wörter: gut
3. Klicke auf **Neutrale Fassungen erstellen**. Claude schreibt deine Texte per Batch-API in neutrale Sprache um (Kosten werden vorher angezeigt). Das Modell lernt später den Weg von neutral zu deinem Stil. Das dauert meist unter einer Stunde.
4. Klicke danach auf **Trainingsdaten exportieren**. Die Dateien landen in `data/finetune/de-fantasy/` bzw. `data/finetune/de-scifi/`.

Deine Korrekturen an Claudes Kapiteln (Version „geschrieben“ gegenüber deiner freigegebenen Fassung) fließen zusätzlich als Trainingspaare ein.

## 2. WSL2 einrichten (einmalig)

In PowerShell als Administrator:

```bash
wsl --install -d Ubuntu-24.04
```

Nach dem Neustart Ubuntu öffnen, Benutzername und Passwort festlegen. Der aktuelle NVIDIA-Treiber für Windows bringt die GPU-Unterstützung für WSL2 mit. Kein eigener Linux-Treiber nötig.

In Ubuntu prüfen, ob die Grafikkarte sichtbar ist:

```bash
nvidia-smi
```

Dann die Trainingsumgebung einrichten. Dein Laufwerk `F:` heißt in WSL `/mnt/f`:

```bash
cd /mnt/f/GitHub/bookforge/finetune
```

```bash
bash setup_wsl.sh
```

Das lädt Python, PyTorch mit CUDA und Unsloth (einige GB) und prüft zum Schluss, ob die GPU erkannt wird.

## 3. Trainieren

```bash
cd /mnt/f/GitHub/bookforge/finetune
```

```bash
uv run python train.py --language de --genre fantasy --data ../data/finetune/de-fantasy --out ../data/models/style-de-fantasy
```

Für Science Fiction entsprechend:

```bash
uv run python train.py --language de --genre scifi --data ../data/finetune/de-scifi --out ../data/models/style-de-scifi
```

Je nach Datenmenge dauert das zwischen 20 Minuten und einigen Stunden. Beim ersten Mal wird das Basismodell (etwa 5 GB) von HuggingFace geladen. Weitere Optionen zeigt `uv run python train.py --help`, z. B. `--base-model` für ein anderes Basismodell oder `--epochs`.

## 4. Stilmodell starten

```bash
uv run python serve.py --model ../data/models/style-de-fantasy --port 8020
```

Das SciFi-Modell in einem zweiten Ubuntu-Fenster:

```bash
uv run python serve.py --model ../data/models/style-de-scifi --port 8021
```

Beide gleichzeitig brauchen rund doppelt so viel Grafikspeicher. Mit 12 GB startest du am besten nur das Modell, dessen Genre du gerade schreibst.

Solange dieses Fenster offen ist, zeigt BookForge auf der Startseite „Stilmodell: läuft“, und in jedem Kapitel stehen **Stil bewerten** und **Überarbeiten** bereit. BookForge erwartet das Fantasy-Modell unter `http://localhost:8020` und das SciFi-Modell unter `http://localhost:8021` (anpassbar über `STYLE_MODEL_URL_FANTASY` und `STYLE_MODEL_URL_SCIFI` in `.env`; `STYLE_MODEL_URL` überschreibt beide). Läuft am Port das Modell eines anderen Genres oder einer anderen Sprache, meldet BookForge das, statt falsche Vorschläge zu machen.

## Häufige Probleme

- **`nvidia-smi` nicht gefunden:** NVIDIA-Treiber unter Windows aktualisieren, dann in PowerShell `wsl --shutdown` und Ubuntu neu öffnen.
- **Speicher der Grafikkarte reicht nicht (CUDA out of memory):** `--batch 1 --max-seq 1024` beim Training verwenden.
- **BookForge sieht das Stilmodell nicht:** Prüfen, ob `serve.py` läuft, und im Browser `http://localhost:8020/health` (Fantasy) bzw. `http://localhost:8021/health` (SciFi) öffnen.
- **Altes Modell ohne Genre (vor M9):** Es funktioniert weiter. Starte es auf dem Port des Genres, für das es gedacht ist.
- **Neu trainieren:** Mit mehr Text oder nach vielen weiteren freigegebenen Kapiteln einfach Schritt 1 (Export) und 3 wiederholen.
