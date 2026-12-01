# Local style model (M8)

The style model is a small language model (7 to 8 billion parameters) that is fine-tuned on your own texts and runs on your graphics card. It does not write chapters; Claude stays in charge of that. It can do two things:

- **Rate style:** in the chapter view, it marks paragraphs that don't sound like you (style match 0 to 100).
- **Revise:** it rewrites a paragraph in your word choice. You see before and after and only accept what fits.

This feature is optional and aimed at advanced users.

**Requirements:** Windows with an NVIDIA graphics card (at least 12 GB VRAM, e.g. RTX 3060), about 30 GB of free disk space, WSL2. macOS is not supported for training.

## 1. Create training data in BookForge

1. In the **Library**, upload your own texts with the type **Own text**. Approved chapters are added automatically.
2. Open the **Style model** page. The traffic light shows whether there is enough text:
   - under 20,000 words: too little
   - 20,000 to 50,000 words: good for a first attempt
   - 50,000 words or more: good
3. Click **Create neutral versions**. Claude rewrites your texts in neutral language via the Batch API (the cost is shown beforehand). The model later learns the way from neutral to your style. This usually takes less than an hour.
4. Then click **Export training data**. The files are saved to `data/finetune/de/`.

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
uv run python train.py --language de --data ../data/finetune/de --out ../data/models/style-de
```

Depending on the amount of data, this takes between 20 minutes and a few hours. The first time, the base model (about 5 GB) is downloaded from HuggingFace. `uv run python train.py --help` shows more options, e.g. `--base-model` for a different base model, or `--epochs`.

## 4. Start the style model

```bash
uv run python serve.py --model ../data/models/style-de --port 8020
```

As long as this window is open, the BookForge start page shows the local style model as running, and **Rate style** and **Revise** are available in every chapter. BookForge reaches the server at `http://localhost:8020` (configurable via `STYLE_MODEL_URL` in `.env`).

## Troubleshooting

- **`nvidia-smi` not found:** update the NVIDIA driver on Windows, then run `wsl --shutdown` in PowerShell and reopen Ubuntu.
- **Not enough graphics memory (CUDA out of memory):** use `--batch 1 --max-seq 1024` when training.
- **BookForge doesn't see the style model:** check that `serve.py` is running and open `http://localhost:8020/health` in your browser.
- **Retrain:** with more text or after many more approved chapters, simply repeat step 1 (export) and step 3.
