"""HTTP-Client für das lokale Stilmodell (finetune/serve.py in WSL2, Port 8020)."""

import httpx

from app.config import get_settings
from app.errors import AppError

TIMEOUT = httpx.Timeout(120.0, connect=2.0)


def _url(path: str) -> str:
    return f"{get_settings().style_model_url.rstrip('/')}{path}"


def health() -> dict | None:
    try:
        response = httpx.get(_url("/health"), timeout=2.0)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError):
        return None


def _post(path: str, payload: dict) -> dict:
    try:
        response = httpx.post(_url(path), json=payload, timeout=TIMEOUT)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        raise AppError(502, "style_model.error", status=exc.response.status_code) from None
    except (httpx.HTTPError, ValueError):
        raise AppError(503, "style_model.unavailable") from None


def score(paragraphs: list[str], language: str) -> list[float]:
    data = _post("/score", {"paragraphs": paragraphs, "language": language})
    scores = data.get("scores", [])
    if len(scores) != len(paragraphs):
        raise AppError(502, "style_model.error", status=200)
    return [float(s) for s in scores]


def rewrite(text: str, language: str) -> str:
    data = _post("/rewrite", {"text": text, "language": language})
    result = str(data.get("text", "")).strip()
    if not result:
        raise AppError(502, "style_model.error", status=200)
    return result
