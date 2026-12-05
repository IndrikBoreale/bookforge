"""HTTP client for the local style models (finetune/serve.py in WSL2).

Each style family has its own server with its own adapter (default ports 8020-8025, see
config.py).
Before every request, the client checks via /health that the matching model is really running.
"""

from typing import Literal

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
    if info.get("loaded") is False:
        raise AppError(
            503, "style_model.training" if info.get("training") else "style_model.unavailable"
        )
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
        if exc.response.status_code == 503:
            training = _detail_code(exc.response) == "style_model.training"
            raise AppError(
                503, "style_model.training" if training else "style_model.unavailable"
            ) from None
        raise AppError(502, "style_model.error", status=exc.response.status_code) from None
    except (httpx.HTTPError, ValueError):
        raise AppError(503, "style_model.unavailable") from None


def _detail_code(response: httpx.Response) -> str | None:
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        return None
    return detail.get("code") if isinstance(detail, dict) else None


AdminResult = Literal["ok", "not_running", "unsupported"]


def _admin(genre: str, path: str, params: dict | None = None) -> AdminResult:
    """Calls an admin endpoint of serve.py (M22). Servers before M22 answer 404: unsupported."""
    try:
        response = httpx.post(_url(genre, path), params=params, timeout=TIMEOUT)
    except httpx.HTTPError:
        return "not_running"
    if response.status_code in (404, 405):
        return "unsupported"
    if response.is_error:
        raise AppError(502, "style_model.error", status=response.status_code)
    return "ok"


def unload(genre: str, reason: str | None = None) -> AdminResult:
    """Frees the GPU; with reason `training` the server answers 503 style_model.training."""
    return _admin(genre, "/admin/unload", {"reason": reason} if reason else None)


def load(genre: str) -> AdminResult:
    """Loads the version that current.json of the server's model folder names."""
    return _admin(genre, "/admin/load")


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
