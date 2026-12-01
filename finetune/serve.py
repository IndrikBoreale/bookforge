"""Lokaler Server für ein Stilmodell (ein Adapter je Sprache und Genre).

BookForge spricht ihn über STYLE_MODEL_URL_FANTASY bzw. STYLE_MODEL_URL_SCIFI an.

Beispiel:
    uv run python serve.py --model ../data/models/style-de-fantasy --port 8020
    uv run python serve.py --model ../data/models/style-de-scifi --port 8021
"""

import argparse
import json
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from bookforge_ft.data import style_score

app = FastAPI(title="BookForge Stilmodell")
STATE: dict = {}


class RewriteRequest(BaseModel):
    text: str = Field(min_length=1)
    language: str


class ScoreRequest(BaseModel):
    paragraphs: list[str]
    language: str


def _check_language(language: str) -> None:
    if language != STATE["info"]["language"]:
        raise HTTPException(400, f"Dieses Modell ist für '{STATE['info']['language']}' trainiert")


@app.get("/health")
def health() -> dict:
    info = STATE["info"]
    return {
        "status": "ok",
        "language": info["language"],
        "genre": info.get("genre"),
        "base_model": info["base_model"],
        "trained_at": info.get("trained_at"),
        "train_examples": info.get("train_examples"),
    }


@app.post("/rewrite")
def rewrite(data: RewriteRequest) -> dict:
    _check_language(data.language)
    model, tokenizer = STATE["model"], STATE["tokenizer"]
    messages = [
        {"role": "system", "content": STATE["info"]["system_prompt"]},
        {"role": "user", "content": data.text},
    ]
    inputs = tokenizer.apply_chat_template(
        messages, add_generation_prompt=True, return_tensors="pt"
    ).to(model.device)
    limit = int(len(tokenizer(data.text).input_ids) * 1.6) + 32
    output = model.generate(
        input_ids=inputs, max_new_tokens=limit, temperature=0.7, top_p=0.9, do_sample=True
    )
    text = tokenizer.decode(output[0][inputs.shape[1] :], skip_special_tokens=True).strip()
    return {"text": text}


@app.post("/score")
def score(data: ScoreRequest) -> dict:
    _check_language(data.language)
    from train import mean_loss

    model, tokenizer = STATE["model"], STATE["tokenizer"]
    scores = []
    for paragraph in data.paragraphs:
        tuned = mean_loss(model, tokenizer, paragraph)
        with model.disable_adapter():
            base = mean_loss(model, tokenizer, paragraph)
        scores.append(style_score(base - tuned, STATE["info"]["calibration"]))
    return {"scores": scores}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--model", type=Path, required=True, help="Ordner mit dem trainierten Adapter")
    p.add_argument("--port", type=int, default=8020)
    p.add_argument("--host", default="0.0.0.0")
    args = p.parse_args()

    from unsloth import FastLanguageModel

    STATE["info"] = json.loads((args.model / "bookforge.json").read_text("utf-8"))
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=str(args.model), max_seq_length=2048, load_in_4bit=True
    )
    FastLanguageModel.for_inference(model)
    STATE["model"], STATE["tokenizer"] = model, tokenizer
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
