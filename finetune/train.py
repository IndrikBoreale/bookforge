"""QLoRA training of the style model with Unsloth (WSL2, NVIDIA GPU with at least 12 GB).

Example:
    uv run python train.py --language de --genre fantasy \
        --data ../data/finetune/de-fantasy --out ../data/models/style-de-fantasy
"""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from bookforge_ft.data import (
    REWRITE_SYSTEM,
    calibration,
    load_dataset_dir,
    suggest_epochs,
    word_stats,
)

DEFAULT_BASE = "unsloth/Qwen2.5-7B-Instruct-bnb-4bit"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--language", choices=["de", "en"], required=True)
    # Style family (StyleFamily in backend/app/projects/models.py), not the project genre
    p.add_argument(
        "--genre",
        choices=["fantasy", "scifi", "suspense", "romance", "literary", "light"],
        required=True,
    )
    p.add_argument("--data", type=Path, required=True, help="Folder with train.jsonl, val.jsonl")
    p.add_argument("--out", type=Path, required=True, help="Output folder for the LoRA adapter")
    p.add_argument("--base-model", default=DEFAULT_BASE)
    p.add_argument("--epochs", type=int, default=0, help="0 = automatic, based on dataset size")
    p.add_argument("--rank", type=int, default=16)
    p.add_argument("--max-seq", type=int, default=2048)
    p.add_argument("--lr", type=float, default=2e-4)
    p.add_argument("--batch", type=int, default=2)
    p.add_argument("--grad-accum", type=int, default=8)
    return p.parse_args()


def mean_loss(model, tokenizer, text: str) -> float:
    import torch

    ids = tokenizer(text, return_tensors="pt", truncation=True, max_length=1024).input_ids
    ids = ids.to(model.device)
    with torch.no_grad():
        return float(model(input_ids=ids, labels=ids).loss)


LORA_TARGETS = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


def load_base(base_model: str, max_seq: int):
    """4-bit base model and tokenizer (also used by retrain.py)."""
    from unsloth import FastLanguageModel

    return FastLanguageModel.from_pretrained(
        model_name=base_model, max_seq_length=max_seq, load_in_4bit=True
    )


def add_lora(model, rank: int):
    from unsloth import FastLanguageModel

    return FastLanguageModel.get_peft_model(
        model,
        r=rank,
        lora_alpha=rank,
        lora_dropout=0,
        target_modules=LORA_TARGETS,
        use_gradient_checkpointing="unsloth",
    )


def build_trainer(
    model,
    tokenizer,
    train_rows: list[dict],
    val_rows: list[dict],
    out: Path,
    *,
    epochs: int,
    lr: float,
    batch: int,
    grad_accum: int,
    max_seq: int,
    callbacks: list | None = None,
):
    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer

    def to_text(rows: list[dict]) -> Dataset:
        texts = [tokenizer.apply_chat_template(r["messages"], tokenize=False) for r in rows]
        return Dataset.from_dict({"text": texts})

    return SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=to_text(train_rows),
        eval_dataset=to_text(val_rows) if val_rows else None,
        callbacks=callbacks,
        args=SFTConfig(
            dataset_text_field="text",
            max_seq_length=max_seq,
            per_device_train_batch_size=batch,
            gradient_accumulation_steps=grad_accum,
            num_train_epochs=epochs,
            learning_rate=lr,
            warmup_ratio=0.05,
            logging_steps=10,
            eval_strategy="epoch" if val_rows else "no",
            save_strategy="no",
            output_dir=str(out / "checkpoints"),
            report_to="none",
        ),
    )


def style_deltas(model, tokenizer, rows: list[dict]) -> tuple[list[float], list[float]]:
    """Loss without minus loss with the active adapter, for author and neutral texts."""
    author, neutral = [], []
    for row in rows:
        for text, bucket in (
            (row["messages"][2]["content"], author),
            (row["messages"][1]["content"], neutral),
        ):
            tuned = mean_loss(model, tokenizer, text)
            with model.disable_adapter():
                base = mean_loss(model, tokenizer, text)
            bucket.append(base - tuned)
    return author, neutral


def main() -> None:
    args = parse_args()
    train_rows, val_rows, meta = load_dataset_dir(args.data)
    stats = word_stats(train_rows)
    epochs = args.epochs or suggest_epochs(len(train_rows))
    print(f"Training examples: {stats['examples']} ({stats['words']} words), epochs: {epochs}")

    from unsloth import FastLanguageModel

    model, tokenizer = load_base(args.base_model, args.max_seq)
    model = add_lora(model, args.rank)
    trainer = build_trainer(
        model,
        tokenizer,
        train_rows,
        val_rows,
        args.out,
        epochs=epochs,
        lr=args.lr,
        batch=args.batch,
        grad_accum=args.grad_accum,
        max_seq=args.max_seq,
    )
    trainer.train()

    # Style match calibration: loss without and with adapter on validation data
    FastLanguageModel.for_inference(model)
    author, neutral = style_deltas(model, tokenizer, val_rows[:100])

    args.out.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(args.out))
    tokenizer.save_pretrained(str(args.out))
    info = {
        "language": args.language,
        "genre": args.genre,
        "base_model": args.base_model,
        "system_prompt": REWRITE_SYSTEM[args.language],
        "calibration": calibration(author, neutral),
        "train_examples": stats["examples"],
        "epochs": epochs,
        "dataset": meta,
        "trained_at": datetime.now(UTC).isoformat(),
    }
    (args.out / "bookforge.json").write_text(json.dumps(info, indent=2), "utf-8")
    print(f"Done. Adapter saved to {args.out}")


if __name__ == "__main__":
    main()
