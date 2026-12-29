# Local style model (M8)

The style model is a small language model (7 to 8 billion parameters) that is fine-tuned on your own texts and runs on your graphics card. It does not write chapters; Claude stays in charge of that. It can do two things:

- **Rate style:** in the chapter view, it marks paragraphs that don't sound like you (style match 0 to 100).
- **Revise:** it rewrites a paragraph in your word choice. You see before and after and only accept what fits.

This feature is optional and aimed at advanced users.

**One model per family of related genres (since M9, families since M9.2):** related genres share one model, so each family is trained and started separately. Each genre names its family in its data (`style_family`):

| Family | Genres | Port | Folders |
|---|---|---|---|
| `fantasy` | fantasy | 8020 | `data/finetune/de-fantasy`, `data/models/style-de-fantasy` |
| `scifi` | science fiction | 8021 | `…/de-scifi` |
| `suspense` | crime, thriller, horror | 8022 | `…/de-suspense` |
| `romance` | romance, feel-good | 8023 | `…/de-romance` |
| `literary` | drama, historical | 8024 | `…/de-literary` |
| `light` | adventure, humour, children's & YA | 8025 | `…/de-light` |

You only need the families you write in. Own texts in the library without a genre count for every family; texts with a genre count only for that genre's family. Corrections only come from projects of the respective family. Every project automatically uses the model of its main genre's family, also with mixed genres.

**Requirements:** Windows with an NVIDIA graphics card (at least 12 GB VRAM, e.g. RTX 3060), about 30 GB of free disk space, WSL2. macOS is not supported for training.

## 1. Create training data in BookForge

1. In the **Library**, upload your own texts with the type **Own text**. Approved chapters are added automatically.
2. Open the **Style model** page and select language and genre. The traffic light shows whether there is enough text:
   - under 20,000 words: too little
   - 20,000 to 50,000 words: good for a first attempt
   - 50,000 words or more: good
3. Click **Create neutral versions**. Claude rewrites your texts in neutral language via the Batch API (the cost is shown beforehand). The model later learns the way from neutral to your style. This usually takes less than an hour. If the page later says that Claude does not find them, for example because the API key belongs to another workspace, put the old key back and create them again: what Claude still has costs nothing new.
4. Then click **Export training data**. The files are saved to `data/finetune/<language>-<family>/`, e.g. `data/finetune/de-fantasy/` or `data/finetune/de-suspense/`.

Your corrections to Claude's chapters (the "written" version compared to your approved version) are added as training pairs as well.

## 2. Set up WSL2 (once)

Open PowerShell **as administrator** (right-click the Start button → **Terminal (Admin)**) and run:

```powershell
wsl --install -d Ubuntu-24.04
```

After the restart, open **Ubuntu** from the Start menu and choose a username and password. The current NVIDIA driver for Windows already includes GPU support for WSL2; you don't need a separate Linux driver.

In Ubuntu, check that the graphics card is visible:

```bash
nvidia-smi
```

Then set up the training environment. Windows drives are available under `/mnt/` in WSL; for example, `F:\GitHub\bookforge` is `/mnt/f/GitHub/bookforge`. Adjust the path to where your BookForge folder is:

```bash
cd /mnt/f/GitHub/bookforge/finetune
```

```bash
bash setup_wsl.sh
```

This downloads Python, PyTorch with CUDA and Unsloth (several GB) and finally checks that the GPU is detected.

## 3. Train

```bash
cd /mnt/f/GitHub/bookforge/finetune
```

```bash
uv run python train.py --language de --genre fantasy --data ../data/finetune/de-fantasy --out ../data/models/style-de-fantasy
```

For another family, replace `fantasy` with its id from the table above, e.g. for crime, thriller and horror:

```bash
uv run python train.py --language de --genre suspense --data ../data/finetune/de-suspense --out ../data/models/style-de-suspense
```

The **Style model** page shows these commands for the selected language and family.

Depending on the amount of data, this takes between 20 minutes and a few hours. The first time, the base model (about 5 GB) is downloaded from HuggingFace. `uv run python train.py --help` shows more options, e.g. `--base-model` for a different base model, or `--epochs`.

## 4. Start the style model

```bash
uv run python serve.py --model ../data/models/style-de-fantasy --port 8020
```

Another family in a second Ubuntu window, on its port from the table above:

```bash
uv run python serve.py --model ../data/models/style-de-suspense --port 8022
```

Every running model needs its own graphics memory. With 12 GB, it's best to start only the model for the family you are currently writing.

As long as this window is open, the **System status** under **Settings** (at the bottom of the sidebar) shows the local style model as running, and **Rate style** and **Revise** are available in every chapter. BookForge expects each family's model on its port from the table above (configurable via `STYLE_MODEL_URL_FANTASY`, `STYLE_MODEL_URL_SUSPENSE` and so on in `.env`; `STYLE_MODEL_URL` overrides all of them). If the model on a port belongs to a different genre or language, BookForge reports that instead of making wrong suggestions.

## 5. Automatic retraining (M22)

Instead of repeating steps 1 and 3 by hand, BookForge can retrain the style model for you. The **Retraining** card on the style model page sets this up per language and genre.

**What is measured.** BookForge compares the training data with what the active adapter version was trained on. New data are your new own passages and new correction pairs from approved chapters. A retraining is recommended when all of these hold:
- at least 10,000 new words (or 20 % of the words the active version was trained on, whichever is more), **or** at least 150 new correction pairs;
- your own text is at least at "first try" (20,000 words);
- the last training is at least 7 days ago.

Without an adapter, a first training is recommended as soon as there is enough own text. The card shows the new data next to the thresholds; all thresholds can be changed there. Passages from the fixed held-out set never count, because they are only used for the comparison.

**Modes.**
- **Off:** no hint, nothing runs by itself.
- **Propose** (default): the style model page and the style panel in the chapter view show "Retraining recommended". You start it with **Train now**.
- **Automatic:** BookForge starts the run itself, but only when all of these hold: the time is inside the window (default 01:00–06:00), the PC has had no keyboard or mouse input for 30 minutes, BookForge has had no request that changes something for 30 minutes, and no autopilot run is active. Missing neutral versions are created first with the Batch API. If they would cost more than the cost cap (default 2 USD), the run stays a proposal. After a failed run, there is at most one more attempt that day. While a run is active, Windows does not go to sleep.

Automatic retraining only runs while BookForge runs. It does not start Windows or BookForge by itself.

**Rollback.** A new version is only activated if it is measurably better on your held-out passages; otherwise the old one stays active. The last three versions are kept. In the **Adapter versions** card, **Activate** switches to any of them and **Roll back** returns to the previous one.

## Troubleshooting

- **`nvidia-smi` not found:** update the NVIDIA driver on Windows, then run `wsl --shutdown` in PowerShell and reopen Ubuntu.
- **Not enough graphics memory (CUDA out of memory):** use `--batch 1 --max-seq 1024` when training.
- **BookForge doesn't see the style model:** check that `serve.py` is running and open `http://localhost:<port>/health` (e.g. 8020 for fantasy, 8022 for suspense) in your browser.
- **Old model without a genre (before M9):** it keeps working. Start it on the port of the genre it is meant for.
- **Retrain:** see step 5, or repeat step 1 (export) and step 3 by hand.
