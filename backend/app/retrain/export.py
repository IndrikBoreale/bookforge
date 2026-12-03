"""Training data of a retraining run (M22): held-out set, incremental or full export, manifest.

A run folder `data/finetune/<lang>-<genre>/runs/<id>/` holds `train.jsonl`, `eval.jsonl` and
`manifest.json`; `finetune/retrain.py` reads it and copies the manifest into the version.
"""

import hashlib
import json
import random
from datetime import UTC, datetime
from pathlib import Path

from app.errors import bad_request
from app.finetune import dataset
from app.retrain import versions

# Must match DEFAULT_BASE in finetune/train.py.
BASE_MODEL = "unsloth/Qwen2.5-7B-Instruct-bnb-4bit"
MAX_INCREMENTAL_STREAK = 4
SEED = 42

Pair = tuple[str, str]


def is_held_out(text: str) -> bool:
    """Stable held-out membership; must match `finetune/bookforge_ft/evaluate.py`."""
    return int(hashlib.sha1(text.encode("utf-8")).hexdigest(), 16) % 10 == 0


def pair_hash(pair: Pair) -> str:
    return hashlib.sha1(f"{pair[0]}\0{pair[1]}".encode()).hexdigest()


def runs_dir(language: str, genre: str) -> Path:
    return dataset.export_dir(language, genre) / "runs"


def version_manifest(language: str, genre: str, version: str | None) -> dict:
    path = versions.version_dir(language, genre, version) if version else None
    try:
        return json.loads((path / "manifest.json").read_text("utf-8")) if path else {}
    except (OSError, ValueError):
        return {}


def _manual_seen(language: str, genre: str) -> set[str]:
    """Author texts of the hand-made export the `manual` adapter was trained on, if present."""
    path = dataset.export_dir(language, genre) / "train.jsonl"
    seen: set[str] = set()
    if not path.is_file():
        return seen
    for line in path.read_text("utf-8").splitlines():
        try:
            seen.add(json.loads(line)["messages"][2]["content"])
        except (ValueError, KeyError, IndexError, TypeError):
            continue
    return seen


def plan_mode(active, manifest: dict, train_pairs: int) -> str:
    """Full on the first run, a changed base model, after 4 incremental runs in a row or when
    the data doubled since the last full run; otherwise incremental."""
    if active is None or not manifest or active.base_model != BASE_MODEL:
        return "full"
    if manifest.get("incremental_streak", 0) >= MAX_INCREMENTAL_STREAK:
        return "full"
    if train_pairs >= 2 * manifest.get("full_pairs", train_pairs):
        return "full"
    return "incremental"


def _write_jsonl(path: Path, language: str, pairs: list[Pair]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for source, target in pairs:
            messages = [
                {"role": "system", "content": dataset.REWRITE_SYSTEM[language]},
                {"role": "user", "content": source},
                {"role": "assistant", "content": target},
            ]
            f.write(json.dumps({"messages": messages}, ensure_ascii=False) + "\n")


def export_run(language: str, genre: str, run_id: str) -> dict:
    """Writes the run folder and returns its manifest."""
    pairs = dataset.correction_pairs(language, genre) + dataset.neutral_pairs(language, genre)
    held = [p for p in pairs if is_held_out(p[1])]
    train = [p for p in pairs if not is_held_out(p[1])]
    if not train:
        raise bad_request("finetune.no_pairs")
    listing = versions.list_versions(language, genre)
    active = next((v for v in listing.versions if v.active), None)
    manifest = version_manifest(language, genre, listing.active)
    if listing.active == versions.MANUAL:
        seen = _manual_seen(language, genre)
        held = [p for p in held if p[1] not in seen]

    mode = plan_mode(active, manifest, len(train))
    hashes = {pair_hash(p) for p in train}
    if mode == "incremental":
        known = set(manifest.get("pair_hashes", []))
        new = [p for p in train if pair_hash(p) not in known]
        if not new:
            raise bad_request("retrain.no_new_data")
        old = [p for p in train if pair_hash(p) in known]
        rows = new + random.Random(SEED).sample(old, min(len(old), len(new)))
        hashes |= known
        streak, full_pairs = manifest.get("incremental_streak", 0) + 1, manifest["full_pairs"]
    else:
        rows, streak, full_pairs = list(train), 0, len(train)
    random.Random(SEED).shuffle(rows)

    folder = runs_dir(language, genre) / run_id
    folder.mkdir(parents=True, exist_ok=True)
    _write_jsonl(folder / "train.jsonl", language, rows)
    _write_jsonl(folder / "eval.jsonl", language, held)
    result = {
        "version": run_id,
        "language": language,
        "genre": genre,
        "mode": mode,
        "base_model": BASE_MODEL,
        "resume_from": listing.active if mode == "incremental" else None,
        "compare_with": listing.active,
        "train_examples": len(rows),
        "eval_examples": len(held),
        "incremental_streak": streak,
        "full_pairs": full_pairs,
        "created_at": datetime.now(UTC).isoformat(),
        "pair_hashes": sorted(hashes),
    }
    (folder / "manifest.json").write_text(json.dumps(result, indent=1), "utf-8")
    return result
