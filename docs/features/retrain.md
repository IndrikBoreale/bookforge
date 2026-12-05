# Automatic style-model retraining

Spec for M22. Status and decisions: [ROADMAP](../ROADMAP.md). Builds on the style model (M8/M9): [finetune](finetune.md), guide [style-model](../style-model.md).

## M22 Automatic style-model retraining

Today the author trains the style model by hand. They create neutral versions, export, run `train.py` in WSL2 and restart `serve.py`. Nobody checks whether the new adapter is better, and the old one is overwritten.

M22 automates this chain per language and genre:
1. BookForge notices when enough new approved text has accumulated since the last training.
2. It trains in WSL2 when the GPU is free.
3. It compares the new adapter with the current one on held-out passages of the author's own text.
4. It activates the new adapter only if it is measurably better. Earlier versions stay available for rollback.

### Trigger rules (per language/genre)
- **New data** means training pairs whose text hash is not in the manifest of the active version. Every version stores the hashes of the pairs it was trained on.
- A retraining is **recommended** when all three conditions hold:
  - new author words ≥ max(10,000, 20 % of the words the active adapter was trained on), **or** ≥ 150 new correction pairs;
  - readiness is at least `first_try`;
  - the last training is at least 7 days ago.

  All thresholds are adjustable in the settings.
- With no adapter yet, a first training is recommended once readiness is `first_try` or `good`.
- **Modes** per language/genre:
  - `off`;
  - `propose` (default): a hint plus a "Train now" button;
  - `automatic`: runs inside a time window (default 01:00–06:00) **and** only after the PC has had no input for ≥ 30 minutes (Windows `GetLastInputInfo`) and BookForge has had no request for 30 minutes.

  Automatic mode is only active when the author switches it on.
- A scheduler thread, started in the existing `lifespan` in `main.py`, checks every 5 minutes. It runs only while BookForge runs.
- A training never starts while an autopilot run (M19) is active. The autopilot falls back to Claude when the style model is unavailable, which costs tokens and skips its style gate.

### Run flow
1. **Prepare data:**
   - Passages without a neutral version get a Batch API job for exactly those passages.
   - In automatic mode a cost cap applies (default 2 USD per run). Above the cap the run is only proposed.
   - Costs are recorded through M13.
2. **Export** to `data/finetune/<lang>-<genre>/runs/<id>/`:
   - `train.jsonl`: for an incremental run, the new pairs plus an equal-sized replay sample of old pairs;
   - `eval.jsonl`: the fixed held-out set;
   - `manifest.json`.
3. **Free the GPU** (see below), then **start in WSL2** from the Windows backend:
   - Command: `wsl.exe [-d <distro>] --cd <finetune dir> -- bash -lc "uv run python retrain.py --run-dir … [--resume-adapter …] --compare-with …"`.
   - Windows paths are converted with `wslpath -a`.
   - The process is detached (`Popen`, no open pipe). It writes `status.json` (phase, progress %, heartbeat) and `train.log` into the run folder.
   - The backend only reads that file, so a run survives a backend restart.
4. **Training** (`finetune/retrain.py`, reusing the building blocks of `train.py`):
   - **Incremental (default):** the active adapter is loaded trainable (`PeftModel.from_pretrained(..., is_trainable=True)`). Training runs for 1 epoch on new pairs plus the replay sample, at half the learning rate (1e-4). This is sound for QLoRA, because the 4-bit base weights stay frozen and only the LoRA adapter keeps learning.
   - **Full:** used in these cases:
     - the first time;
     - when the base model changed;
     - after 4 incremental runs in a row;
     - when the data doubled since the last full run.

     This keeps drift from accumulating.
   - On CUDA OOM: one retry with `--batch 1 --max-seq 1024`.
5. **Evaluation** in the same WSL process. The base model stays loaded, and the old adapter is added with `load_adapter`. The evaluation is local and deterministic, without Claude.
   - **Main metric: held-out loss** of the author's real text, given the neutral version or Claude's draft. Only the assistant tokens count. The comparison is paired per passage, and a bootstrap with a fixed seed gives a 95 % interval of the improvement.
   - **Second metric: AUC of the style score.** Author paragraphs should score higher than neutral versions and Claude drafts. The new adapter's calibration is recomputed on the held-out set.
   - **Decision:** swap only if all of these hold:
     - the loss improves by ≥ 1 % and the interval's lower bound is > 0;
     - the AUC drops by at most 0.02;
     - the held-out set has ≥ 30 passages.

     Below 30 passages nothing is swapped automatically, and the author decides.
6. **Fixed held-out set:**
   - Every passage with `int(sha1(text), 16) % 10 == 0` is held out.
   - The set is stable, never used for training from now on, and grows with new text.
   - For a hand-trained adapter, passages found in its `train.jsonl` (if still present) are removed from the first comparison.

### Versions, swap, rollback
- Layout:
  - one folder per version: `data/models/style-<lang>-<genre>/versions/<timestamp>/` with the adapter, `bookforge.json`, metrics and manifest;
  - an active pointer: `current.json`, written atomically. No symlinks, because they behave badly across Windows and WSL.
- Training writes to `<id>.tmp/` and renames on success. **The active pointer changes only after a passed evaluation**, or on an explicit activate/rollback by the author.
- A hand-trained adapter directly in the model folder is adopted as version `manual` without moving files. `serve.py --model ../data/models/style-<lang>-<genre>` keeps working.
- The last 3 versions are kept (about 100–200 MB each). "Activate" and "Roll back" are available in the UI.

### GPU/VRAM safety
Training (about 10–11 GB) and a running style server (about 5–6 GB) do not fit on 12 GB together.
- **Admin endpoints:** `serve.py` gets `POST /admin/unload` and `POST /admin/load`, accessible from localhost only.
  - Unload frees the GPU (`del model`, `torch.cuda.empty_cache()`).
  - Load loads the adapter that `current.json` points to.
  - `/health` also reports `loaded`, `version` and `training`.
- **Before a run:**
  - The backend unloads **all** style family servers (8020–8025); stopped ones are skipped.
  - It checks free VRAM via `wsl nvidia-smi` (default ≥ 10 GB, `FINETUNE_MIN_FREE_VRAM_GB`). If not enough is free, the run waits as `waiting_gpu` and is retried later, without an error.
  - A server without admin endpoints (older version) blocks automatic runs. The UI asks the author to close it.
- **During training:**
  - The servers answer `503 style_model.training`. The UI shows "Style model is training" instead of an error, and the autopilot treats it as unavailable.
  - A lock (`data/models/.training.lock` with PID and heartbeat) allows one training at a time across all genres.
  - While a run is active, the backend calls `SetThreadExecutionState` so Windows does not sleep.
- **After a run:** the backend always reloads the servers, whether the run succeeded or failed.

### Failure handling
- The active pointer is never touched by a failed run, and the `.tmp` folder is discarded.
- A heartbeat older than 10 minutes marks the run `failed`, releases the lock and reloads the servers.
- After a failure there is at most one automatic retry per day.
- On macOS or without `wsl.exe` the feature is disabled, and the UI says why.

### Token and GPU efficiency
- Triggers, training and evaluation cost no Claude tokens.
- **Neutral cache:** neutral versions are cached by passage hash, and results of existing `finetune_jobs` are backfilled. A passage is never neutralized twice, which also makes the manual "Create neutral versions" cheaper.
- **Passage cap:** `own_passages()` used to cut at 2,000 passages, so new chapters would never reach training once the library is large. Over the cap, new passages are preferred and old ones are sampled.
- **Run time:**
  - An incremental run takes about 20–40 minutes, compared with hours for a full one.
  - The evaluation reuses the loaded base model. It only does forward passes (base, old, new) on about 100–300 passages and generates nothing, which takes about 5 minutes.

### Configuration (`.env`)
- `FINETUNE_WSL_DISTRO`: WSL distribution, empty = default distribution.
- `FINETUNE_MIN_FREE_VRAM_GB`: free VRAM required before a run (default 10).
- Retrain settings (mode, window, thresholds, cost cap) live in `data/style_retrain.json`, following the `backup.json` pattern.

### UI (style model page)
- **"Automatic retraining" card:**
  - mode, time window, thresholds and cost cap;
  - new data since the last training compared with the threshold;
  - "Train now";
  - the running status with phase (data, neutralizing, waiting for GPU, training x %, evaluating) and "Cancel".
- **History:** date, incremental or full, examples, duration, loss old→new, AUC old→new, and the decision (swapped, kept, failed with reason). It also has Activate/Roll back actions and a log excerpt on failure.
- **Hint:** "Retraining recommended" on the style model page and as a small hint in `StylePanel`.
- The manual instructions stay for manual use.

### Decisions
- The default mode is `propose`; `automatic` is opt-in.
- The automatic cost cap is 2 USD per run, for neutral versions only.
- The time window is 01:00–06:00 plus ≥ 30 minutes idle.
- The optional Claude blind comparison of rewrites is not part of M22 and may come later. The local metrics decide the swap.
- Training runs only while BookForge runs. A Windows scheduled task is out of scope.

### Risks
- **Overfitting on little new data.** Mitigated by:
  - minimum thresholds;
  - the replay sample;
  - 1 epoch at half the learning rate;
  - the held-out gate, with no automatic swap below 30 held-out passages.
- **VRAM left after unload.** About 0.4 GB of CUDA context stays in the server process, and the OOM retry with a smaller batch covers this. It is not yet verified on a real RTX 3060; tests use a fake runner.
- **Biased held-out set for a hand-trained adapter.** If its `train.jsonl` was overwritten, the old adapter may have seen held-out passages. That biases the comparison towards keeping the old adapter, which is the conservative direction.
- **Drift over many incremental runs.** Countered by the periodic full run.

## Code map
- Backend package `retrain/`: `versions.py`, `export.py`, `runner.py`, `trigger.py`, `scheduler.py` (started from `lifespan` in `main.py`), settings `settings.py` in `data/style_retrain.json`; neutral cache `finetune/neutral_cache.py`.
- UI on `pages/StyleModelPage`: `RetrainCard`, `RetrainSettingsForm`, `RetrainHint`, `StyleVersionsCard`.
- Tests: `test_retrain`, `test_retrain_run`, `test_retrain_trigger`.

## Slices
Merge strictly in this order. A slice starts from `main` only after its predecessor is merged.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 0 | Spec | this file, ROADMAP row | – | claude/retrain-0-spec |
| 1 | Neutral cache | global migration `neutral_cache` with backfill from `finetune_jobs`, `finetune/neutral_cache.py`, `start_neutralize` submits only uncached passages, `neutral_pairs` reads the cache, passage cap prefers new passages and samples old ones, tests in `test_style_model` (~300 LoC) | 0 | claude/retrain-1-neutral-cache |
| 2 | Adapter versions | `finetune/serve.py`: `current.json` resolution, `/admin/unload`, `/admin/load`, health fields `loaded`/`version`/`training`. `retrain/versions.py` (pointer, legacy adoption as `manual`, activate, rollback, keep 3). `finetune/client.py`: `unload`/`load`, error `style_model.training`. Router `api/retrain.py` (versions list, activate, rollback), `retrainApi.ts`, version list on `StyleModelPage`, i18n `retrain.json`, tests `test_retrain` (~450 LoC) | 1 | claude/retrain-2-versions |
| 3 | Training and evaluation | `finetune/retrain.py` and `finetune/bookforge_ft/evaluate.py` (held-out loss, paired bootstrap, AUC, decision rule; tests in `finetune/tests`). `retrain/export.py` (held-out set, incremental export with replay, manifest). `retrain/runner.py` (WSL launch, `status.json`, lock, heartbeat timeout, VRAM check, autopilot guard). Global migration `style_model_runs`, "Train now"/cancel/status/history routes, `RetrainCard` with status and history, config `FINETUNE_WSL_DISTRO`/`FINETUNE_MIN_FREE_VRAM_GB`, `docs/setup.md`, tests with a fake runner (~650 LoC, review guide) | 2 | claude/retrain-3-training |
| 4 | Automatic triggers | `retrain/trigger.py` (new-data counting, thresholds), `retrain/scheduler.py` (thread from `lifespan`, idle detection, keep-awake, cost cap, retry once per day), settings in `data/style_retrain.json` with settings routes and UI, "Retraining recommended" hint in `StylePanel`, `docs/style-model.md` section, module-map row, ROADMAP status, tests (~400 LoC) | 3 | claude/retrain-4-triggers |
