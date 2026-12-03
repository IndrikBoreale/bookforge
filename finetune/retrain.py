"""Retraining run started by BookForge (M22): train, evaluate old against new, save a version.

BookForge exports a run folder (`train.jsonl`, `eval.jsonl`, `manifest.json`) and starts
this script detached in WSL2. It writes `status.json` (phase, progress, heartbeat, result)
into the run folder; BookForge only reads that file and decides nothing about the
metrics itself except activating the version when `decision.swap` is true.

Example (normally started by BookForge):
    uv run python retrain.py --run-dir ../data/finetune/de-fantasy/runs/20261203-010000 \
        --model-dir ../data/models/style-de-fantasy \
        --resume-adapter ../data/models/style-de-fantasy/versions/20261120-010000 \
        --compare-with ../data/models/style-de-fantasy/versions/20261120-010000
"""

import argparse
import gc
import json
import os
import shutil
import threading
import traceback
from datetime import UTC, datetime
from pathlib import Path

from bookforge_ft.data import REWRITE_SYSTEM, calibration, load_jsonl, suggest_epochs
from bookforge_ft.evaluate import auc, decide
from train import add_lora, build_trainer, load_base, style_deltas

INCREMENTAL_LR = 1e-4
FULL_LR = 2e-4
HEARTBEAT_SECONDS = 30
OOM_FALLBACK = {"batch": 1, "max_seq": 1024}


class Cancelled(Exception):
    pass


class Status:
    """`status.json` in the run folder, rewritten atomically; a thread keeps the heartbeat."""

    def __init__(self, run_dir: Path):
        self.path = run_dir / "status.json"
        self.data: dict = {"phase": "starting", "progress": 0, "pid": os.getpid()}
        self.lock = threading.Lock()
        self.stopped = threading.Event()

    def update(self, **values) -> None:
        with self.lock:
            self.data.update(values, heartbeat=datetime.now(UTC).isoformat())
            tmp = self.path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self.data, indent=2), "utf-8")
            os.replace(tmp, self.path)

    def start_heartbeat(self) -> None:
        def beat() -> None:
            while not self.stopped.wait(HEARTBEAT_SECONDS):
                self.update()

        self.update()
        threading.Thread(target=beat, daemon=True).start()


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--run-dir", type=Path, required=True)
    p.add_argument("--model-dir", type=Path, required=True, help="data/models/style-<lang>-<genre>")
    p.add_argument("--resume-adapter", type=Path, help="Incremental: adapter to keep training")
    p.add_argument("--compare-with", type=Path, help="Active adapter for the evaluation")
    p.add_argument("--rank", type=int, default=16)
    p.add_argument("--batch", type=int, default=2)
    p.add_argument("--grad-accum", type=int, default=8)
    p.add_argument("--max-seq", type=int, default=2048)
    return p.parse_args()


def check_cancel(run_dir: Path) -> None:
    if (run_dir / "cancel").exists():
        raise Cancelled()


def progress_callback(status: Status, run_dir: Path):
    from transformers import TrainerCallback

    class Progress(TrainerCallback):
        def on_step_end(self, args, state, control, **kwargs):
            check_cancel(run_dir)
            if state.max_steps:
                status.update(progress=round(100 * state.global_step / state.max_steps))

    return Progress()


def assistant_loss(model, tokenizer, messages: list[dict]) -> float:
    """Loss of the assistant tokens only, given the system prompt and the source text."""
    import torch

    prompt = tokenizer.apply_chat_template(messages[:2], add_generation_prompt=True, tokenize=True)
    full = tokenizer.apply_chat_template(messages, tokenize=True)
    ids = torch.tensor([full], device=model.device)
    labels = ids.clone()
    labels[0, : len(prompt)] = -100
    with torch.no_grad():
        return float(model(input_ids=ids, labels=labels).loss)


def measure(model, tokenizer, rows: list[dict], status: Status, run_dir: Path, span: tuple):
    """Assistant losses and style AUC of the adapter that is active on the model."""
    losses = []
    for i, row in enumerate(rows):
        check_cancel(run_dir)
        losses.append(assistant_loss(model, tokenizer, row["messages"]))
        status.update(progress=round(span[0] + (span[1] - span[0]) * (i + 1) / len(rows)))
    author, neutral = style_deltas(model, tokenizer, rows)
    return losses, author, neutral


def evaluate(model, tokenizer, rows: list[dict], compare_with, status, run_dir) -> dict:
    from unsloth import FastLanguageModel

    FastLanguageModel.for_inference(model)
    status.update(phase="evaluating", progress=0)
    new_losses, author, neutral = measure(
        model, tokenizer, rows, status, run_dir, (0, 50 if compare_with else 100)
    )
    if compare_with:
        model.load_adapter(str(compare_with), adapter_name="old")
        model.set_adapter("old")
        old_losses, old_author, old_neutral = measure(
            model, tokenizer, rows, status, run_dir, (50, 100)
        )
        model.set_adapter("default")
        old_auc = auc(old_author, old_neutral)
    else:
        # First training: the base model is the reference, there is no old AUC.
        with model.disable_adapter():
            old_losses = [assistant_loss(model, tokenizer, r["messages"]) for r in rows]
        old_auc = None
    result = decide(old_losses, new_losses, old_auc, auc(author, neutral))
    result["calibration"] = calibration(author, neutral)
    return result


def attempt(args, manifest: dict, status: Status, batch: int, max_seq: int) -> dict:
    train_rows = load_jsonl(args.run_dir / "train.jsonl")
    eval_rows = load_jsonl(args.run_dir / "eval.jsonl")
    incremental = args.resume_adapter is not None
    status.update(phase="loading", progress=0, batch=batch, max_seq=max_seq)
    model, tokenizer = load_base(manifest["base_model"], max_seq)
    if incremental:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, str(args.resume_adapter), is_trainable=True)
    else:
        model = add_lora(model, args.rank)
    epochs = 1 if incremental else suggest_epochs(len(train_rows))
    trainer = build_trainer(
        model,
        tokenizer,
        train_rows,
        [],
        args.run_dir,
        epochs=epochs,
        lr=INCREMENTAL_LR if incremental else FULL_LR,
        batch=batch,
        grad_accum=args.grad_accum,
        max_seq=max_seq,
        callbacks=[progress_callback(status, args.run_dir)],
    )
    status.update(phase="training", progress=0)
    trainer.train()

    version = manifest["version"]
    tmp = args.model_dir / "versions" / f"{version}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    model.save_pretrained(str(tmp))
    tokenizer.save_pretrained(str(tmp))
    result = evaluate(model, tokenizer, eval_rows, args.compare_with, status, args.run_dir)

    status.update(phase="saving", progress=100)
    shutil.copy(args.run_dir / "manifest.json", tmp / "manifest.json")
    info = {
        "language": manifest["language"],
        "genre": manifest["genre"],
        "base_model": manifest["base_model"],
        "system_prompt": REWRITE_SYSTEM[manifest["language"]],
        "calibration": result.pop("calibration"),
        "train_examples": len(train_rows),
        "epochs": epochs,
        "mode": manifest["mode"],
        "resumed_from": manifest.get("resume_from"),
        "metrics": result,
        "trained_at": datetime.now(UTC).isoformat(),
    }
    # bookforge.json makes the folder a version, so it is written last, then renamed.
    (tmp / "bookforge.json").write_text(json.dumps(info, indent=2), "utf-8")
    os.replace(tmp, args.model_dir / "versions" / version)
    return result


def is_oom(exc: BaseException) -> bool:
    return type(exc).__name__ == "OutOfMemoryError" or "out of memory" in str(exc).lower()


def free_gpu() -> None:
    gc.collect()
    try:
        import torch

        torch.cuda.empty_cache()
    except ImportError:
        pass


def main() -> None:
    args = parse_args()
    manifest = json.loads((args.run_dir / "manifest.json").read_text("utf-8"))
    status = Status(args.run_dir)
    status.start_heartbeat()
    tmp = args.model_dir / "versions" / f"{manifest['version']}.tmp"
    try:
        result = None
        try:
            result = attempt(args, manifest, status, args.batch, args.max_seq)
        except Exception as exc:
            if not is_oom(exc):
                raise
            print(f"CUDA out of memory, retrying with {OOM_FALLBACK}", flush=True)
        if result is None:
            # Outside the except block, so the traceback no longer holds the first model.
            shutil.rmtree(tmp, ignore_errors=True)
            free_gpu()
            result = attempt(args, manifest, status, **OOM_FALLBACK)
        status.update(phase="done", progress=100, result=result)
    except Cancelled:
        shutil.rmtree(tmp, ignore_errors=True)
        status.update(phase="cancelled")
    except Exception as exc:
        traceback.print_exc()
        shutil.rmtree(tmp, ignore_errors=True)
        status.update(phase="failed", error=f"{type(exc).__name__}: {exc}"[:500])
    finally:
        status.stopped.set()


if __name__ == "__main__":
    main()
