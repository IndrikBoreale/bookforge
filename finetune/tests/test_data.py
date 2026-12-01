import json
from pathlib import Path

import pytest
import yaml

from bookforge_ft import data


def write_dataset(folder: Path, rows: int = 3) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    example = {
        "messages": [
            {"role": "system", "content": "s"},
            {"role": "user", "content": "neutral text"},
            {"role": "assistant", "content": "der Text des Autors"},
        ]
    }
    for name, n in (("train.jsonl", rows), ("val.jsonl", 1)):
        (folder / name).write_text("\n".join(json.dumps(example) for _ in range(n)) + "\n")
    (folder / "meta.json").write_text(json.dumps({"language": "de"}))


def test_load_dataset_dir(tmp_path):
    write_dataset(tmp_path)
    train, val, meta = data.load_dataset_dir(tmp_path)
    assert len(train) == 3 and len(val) == 1 and meta["language"] == "de"
    assert data.word_stats(train) == {"examples": 3, "words": 12, "max_words": 4}


def test_invalid_rows_are_reported(tmp_path):
    (tmp_path / "bad.jsonl").write_text(
        json.dumps({"messages": [{"role": "user", "content": "x"}]})
    )
    with pytest.raises(ValueError, match="line 1"):
        data.load_jsonl(tmp_path / "bad.jsonl")
    with pytest.raises(FileNotFoundError, match="Style model"):
        data.load_dataset_dir(tmp_path / "missing")


def test_epochs_and_scores():
    assert data.suggest_epochs(50) == 3 and data.suggest_epochs(500) == 2
    assert data.suggest_epochs(5000) == 1
    cal = data.calibration([0.6, 0.8], [0.1, 0.1])
    assert data.style_score(0.7, cal) > 85
    assert data.style_score(0.1, cal) < 15
    assert 45 < data.style_score(cal["mid"], cal) < 55
    assert data.calibration([], []) == {"mid": 0.0, "scale": 0.1}


def test_system_prompt_matches_backend():
    prompts = Path(__file__).parents[2] / "backend" / "app" / "prompts"
    for lang, text in data.REWRITE_SYSTEM.items():
        backend = yaml.safe_load((prompts / lang / "finetune.yaml").read_text("utf-8"))
        assert backend["rewrite_system"] == text, lang
