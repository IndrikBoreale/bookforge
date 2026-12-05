"""Local server for a style model (one adapter per language and style family).

BookForge reaches it via STYLE_MODEL_URL_<FAMILY> (default ports: fantasy 8020, scifi 8021,
suspense 8022, romance 8023, literary 8024, light 8025).

Example:
    uv run python serve.py --model ../data/models/style-de-fantasy --port 8020
    uv run python serve.py --model ../data/models/style-de-suspense --port 8022

If the folder has a `current.json` (M22), the adapter version it names is loaded;
otherwise the adapter directly in the folder. BookForge frees the GPU for a training run
with `POST /admin/unload?reason=training` and loads the active version again with
`POST /admin/load` (localhost only).
"""

import argparse
import gc
import json
import threading
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from bookforge_ft.data import style_score
from bookforge_ft.versions import is_local_client, resolve_adapter

app = FastAPI(title="BookForge Stilmodell")
STATE: dict = {"model": None, "tokenizer": None, "version": None, "training": False}
LOCK = threading.Lock()


class RewriteRequest(BaseModel):
    text: str = Field(min_length=1)
    language: str


class ScoreRequest(BaseModel):
    paragraphs: list[str]
    language: str


def load_current() -> None:
    """Loads the active adapter version of the model folder (replaces a loaded one)."""
    from unsloth import FastLanguageModel

    folder, version = resolve_adapter(STATE["model_dir"])
    info = json.loads((folder / "bookforge.json").read_text("utf-8"))
    unload_model()
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=str(folder), max_seq_length=2048, load_in_4bit=True
    )
    FastLanguageModel.for_inference(model)
    STATE.update(info=info, model=model, tokenizer=tokenizer, version=version, training=False)


def unload_model() -> None:
    """Drops the model and frees the GPU memory it held."""
    STATE["model"] = STATE["tokenizer"] = None
    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except ImportError:
        pass


def _loaded() -> tuple:
    """Model and tokenizer, or 503 while unloaded (code the BookForge backend maps)."""
    model, tokenizer = STATE["model"], STATE["tokenizer"]
    if model is None:
        code = "style_model.training" if STATE["training"] else "style_model.unloaded"
        raise HTTPException(503, {"code": code})
    return model, tokenizer


def _check_language(language: str) -> None:
    if language != STATE["info"]["language"]:
        raise HTTPException(400, f"This model is trained for '{STATE['info']['language']}'")


def _require_local(request: Request) -> None:
    if not is_local_client(request.client.host if request.client else None):
        raise HTTPException(403, "Admin endpoints are only available from localhost")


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
        "loaded": STATE["model"] is not None,
        "version": STATE["version"],
        "training": STATE["training"],
    }


@app.post("/admin/unload")
def admin_unload(request: Request, reason: str | None = None) -> dict:
    _require_local(request)
    with LOCK:
        unload_model()
        STATE["training"] = reason == "training"
    return health()


@app.post("/admin/load")
def admin_load(request: Request) -> dict:
    _require_local(request)
    with LOCK:
        try:
            load_current()
        except (OSError, ValueError) as exc:
            raise HTTPException(500, str(exc)) from None
    return health()


@app.post("/rewrite")
def rewrite(data: RewriteRequest) -> dict:
    _check_language(data.language)
    model, tokenizer = _loaded()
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

    model, tokenizer = _loaded()
    scores = []
    for paragraph in data.paragraphs:
        tuned = mean_loss(model, tokenizer, paragraph)
        with model.disable_adapter():
            base = mean_loss(model, tokenizer, paragraph)
        scores.append(style_score(base - tuned, STATE["info"]["calibration"]))
    return {"scores": scores}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument(
        "--model", type=Path, required=True, help="Model folder (adapter or current.json)"
    )
    p.add_argument("--port", type=int, default=8020)
    p.add_argument("--host", default="0.0.0.0")
    args = p.parse_args()

    STATE["model_dir"] = args.model
    load_current()
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
