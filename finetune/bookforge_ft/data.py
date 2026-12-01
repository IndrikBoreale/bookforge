"""Pure data logic without ML libraries so it can be tested without a GPU."""

import json
import math
from pathlib import Path

# Must match rewrite_system in backend/app/prompts/<lang>/finetune.yaml (a test checks this).
REWRITE_SYSTEM = {
    "de": "Überarbeite den Absatz im persönlichen Stil des Autors. Inhalt bleibt gleich.",
    "en": "Revise the paragraph in the author's personal style. Keep the content.",
}

ROLES = ("system", "user", "assistant")


def validate(example: dict) -> None:
    messages = example.get("messages")
    if not isinstance(messages, list) or [m.get("role") for m in messages] != list(ROLES):
        raise ValueError("Every example needs the roles system, user, assistant")
    for m in messages:
        if not isinstance(m.get("content"), str) or not m["content"].strip():
            raise ValueError("Empty content in example")


def load_jsonl(path: Path) -> list[dict]:
    examples = []
    with Path(path).open(encoding="utf-8") as f:
        for number, line in enumerate(f, start=1):
            if not line.strip():
                continue
            example = json.loads(line)
            try:
                validate(example)
            except ValueError as exc:
                raise ValueError(f"{path}, line {number}: {exc}") from None
            examples.append(example)
    return examples


def load_dataset_dir(folder: Path) -> tuple[list[dict], list[dict], dict]:
    folder = Path(folder)
    meta_path = folder / "meta.json"
    if not meta_path.is_file():
        raise FileNotFoundError(
            f"{meta_path} is missing. Create the training data in BookForge (Style model page)."
        )
    meta = json.loads(meta_path.read_text("utf-8"))
    return load_jsonl(folder / "train.jsonl"), load_jsonl(folder / "val.jsonl"), meta


def word_stats(examples: list[dict]) -> dict:
    lengths = [len(e["messages"][2]["content"].split()) for e in examples]
    return {
        "examples": len(examples),
        "words": sum(lengths),
        "max_words": max(lengths, default=0),
    }


def suggest_epochs(train_examples: int) -> int:
    """Little data: more epochs, lots of data: fewer, to avoid memorization."""
    if train_examples < 200:
        return 3
    if train_examples < 1000:
        return 2
    return 1


# --- Style match ---------------------------------------------------------------------


def calibration(author_deltas: list[float], neutral_deltas: list[float]) -> dict:
    """Midpoint and scale from validation data: delta = loss without adapter minus
    loss with adapter. The author's texts have a larger delta than neutral texts."""
    if not author_deltas or not neutral_deltas:
        return {"mid": 0.0, "scale": 0.1}
    mean_a = sum(author_deltas) / len(author_deltas)
    mean_n = sum(neutral_deltas) / len(neutral_deltas)
    return {"mid": (mean_a + mean_n) / 2, "scale": max(abs(mean_a - mean_n) / 4, 1e-3)}


def style_score(delta: float, cal: dict) -> float:
    """0 to 100: typical author texts end up high, neutral texts low."""
    x = (delta - cal["mid"]) / cal["scale"]
    x = max(-50.0, min(50.0, x))
    return round(100 / (1 + math.exp(-x)), 1)
