"""HTTP client for the local style models (finetune/serve.py in WSL2).

Each genre has its own server with its own adapter (default: fantasy 8020, sci-fi 8021).
Before every request, the client checks via /health that the matching model is really running.
"""

import httpx

from app.config import get_settings
from app.errors import AppError

TIMEOUT = httpx.Timeout(120.0, connect=2.0)


def _url(genre: str, path: str) -> str:
    return f"{get_settings().style_model_url_for(genre).rstrip('/')}{path}"


def health(genre: str) -> dict | None:
    try:
        response = httpx.get(_url(genre, "/health"), timeout=2.0)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError):
        return None


def _check_model(genre: str, language: str) -> None:
    info = health(genre)
    if info is None:
        raise AppError(503, "style_model.unavailable")
    # Older models without a genre are accepted so they stay usable.
    model_genre = info.get("genre")
    if (model_genre and model_genre != genre) or info.get("language", language) != language:
        raise AppError(
            503,
            "style_model.genre_mismatch",
            expected=f"{language}/{genre}",
            found=f"{info.get('language')}/{model_genre or '-'}",
        )


def _post(genre: str, path: str, payload: dict) -> dict:
    try:
        response = httpx.post(_url(genre, path), json=payload, timeout=TIMEOUT)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        raise AppError(502, "style_model.error", status=exc.response.status_code) from None
    except (httpx.HTTPError, ValueError):
        raise AppError(503, "style_model.unavailable") from None


def score(paragraphs: list[str], language: str, genre: str) -> list[float]:
    _check_model(genre, language)
    data = _post(genre, "/score", {"paragraphs": paragraphs, "language": language})
    scores = data.get("scores", [])
    if len(scores) != len(paragraphs):
        raise AppError(502, "style_model.error", status=200)
    return [float(s) for s in scores]


def rewrite(text: str, language: str, genre: str) -> str:
    _check_model(genre, language)
    data = _post(genre, "/rewrite", {"text": text, "language": language})
    result = str(data.get("text", "")).strip()
    if not result:
        raise AppError(502, "style_model.error", status=200)
    return result
