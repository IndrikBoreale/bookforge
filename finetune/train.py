"""QLoRA-Training des Stilmodells mit Unsloth (WSL2, NVIDIA-GPU mit mind. 12 GB).

Beispiel:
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
    p.add_argument("--genre", choices=["fantasy", "scifi"], required=True)
    p.add_argument("--data", type=Path, required=True, help="Ordner mit train.jsonl, val.jsonl")
    p.add_argument("--out", type=Path, required=True, help="Zielordner für den LoRA-Adapter")
    p.add_argument("--base-model", default=DEFAULT_BASE)
    p.add_argument("--epochs", type=int, default=0, help="0 = automatisch nach Datenmenge")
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


def main() -> None:
    args = parse_args()
    train_rows, val_rows, meta = load_dataset_dir(args.data)
    stats = word_stats(train_rows)
    epochs = args.epochs or suggest_epochs(len(train_rows))
    print(f"Trainingsbeispiele: {stats['examples']} ({stats['words']} Wörter), Epochen: {epochs}")

    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer
    from unsloth import FastLanguageModel

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.base_model, max_seq_length=args.max_seq, load_in_4bit=True
    )
    model = FastLanguageModel.get_peft_model(
        model,
        r=args.rank,
        lora_alpha=args.rank,
        lora_dropout=0,
        target_modules=[
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ],
        use_gradient_checkpointing="unsloth",
    )

    def to_text(rows: list[dict]) -> Dataset:
        texts = [tokenizer.apply_chat_template(r["messages"], tokenize=False) for r in rows]
        return Dataset.from_dict({"text": texts})

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=to_text(train_rows),
        eval_dataset=to_text(val_rows) if val_rows else None,
        args=SFTConfig(
            dataset_text_field="text",
            max_seq_length=args.max_seq,
            per_device_train_batch_size=args.batch,
            gradient_accumulation_steps=args.grad_accum,
            num_train_epochs=epochs,
            learning_rate=args.lr,
            warmup_ratio=0.05,
            logging_steps=10,
            eval_strategy="epoch" if val_rows else "no",
            save_strategy="no",
            output_dir=str(args.out / "checkpoints"),
            report_to="none",
        ),
    )
    trainer.train()

    # Kalibrierung der Stilnähe: Verlust ohne und mit Adapter auf Validierungsdaten
    FastLanguageModel.for_inference(model)
    author, neutral = [], []
    for row in val_rows[:100]:
        for text, bucket in (
            (row["messages"][2]["content"], author),
            (row["messages"][1]["content"], neutral),
        ):
            tuned = mean_loss(model, tokenizer, text)
            with model.disable_adapter():
                base = mean_loss(model, tokenizer, text)
            bucket.append(base - tuned)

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
    print(f"Fertig. Adapter gespeichert in {args.out}")


if __name__ == "__main__":
    main()
