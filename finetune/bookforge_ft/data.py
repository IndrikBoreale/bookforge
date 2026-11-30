"""Reine Datenlogik ohne ML-Bibliotheken, damit sie ohne GPU getestet werden kann."""

import json
import math
from pathlib import Path

# Muss mit backend/app/finetune/dataset.py übereinstimmen (Test prüft das).
REWRITE_SYSTEM = {
    "de": "Überarbeite den Absatz im persönlichen Stil des Autors. Inhalt bleibt gleich.",
    "en": "Revise the paragraph in the author's personal style. Keep the content.",
}

ROLES = ("system", "user", "assistant")


def validate(example: dict) -> None:
    messages = example.get("messages")
    if not isinstance(messages, list) or [m.get("role") for m in messages] != list(ROLES):
        raise ValueError("Jedes Beispiel braucht die Rollen system, user, assistant")
    for m in messages:
        if not isinstance(m.get("content"), str) or not m["content"].strip():
            raise ValueError("Leerer Inhalt im Beispiel")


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
                raise ValueError(f"{path}, Zeile {number}: {exc}") from None
            examples.append(example)
    return examples


def load_dataset_dir(folder: Path) -> tuple[list[dict], list[dict], dict]:
    folder = Path(folder)
    meta_path = folder / "meta.json"
    if not meta_path.is_file():
        raise FileNotFoundError(
            f"{meta_path} fehlt. Erzeuge die Trainingsdaten zuerst in BookForge (Seite Stilmodell)."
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
    """Wenig Daten: mehr Durchläufe, viele Daten: weniger, um Auswendiglernen zu vermeiden."""
    if train_examples < 200:
        return 3
    if train_examples < 1000:
        return 2
    return 1


# --- Stilnähe ------------------------------------------------------------------------


def calibration(author_deltas: list[float], neutral_deltas: list[float]) -> dict:
    """Mittelpunkt und Skala aus Validierungsdaten: delta = Verlust ohne Adapter minus
    Verlust mit Adapter. Texte des Autors haben ein größeres delta als neutrale Texte."""
    if not author_deltas or not neutral_deltas:
        return {"mid": 0.0, "scale": 0.1}
    mean_a = sum(author_deltas) / len(author_deltas)
    mean_n = sum(neutral_deltas) / len(neutral_deltas)
    return {"mid": (mean_a + mean_n) / 2, "scale": max(abs(mean_a - mean_n) / 4, 1e-3)}


def style_score(delta: float, cal: dict) -> float:
    """0 bis 100: typische Autorentexte landen weit oben, neutrale Texte weit unten."""
    x = (delta - cal["mid"]) / cal["scale"]
    x = max(-50.0, min(50.0, x))
    return round(100 / (1 + math.exp(-x)), 1)
