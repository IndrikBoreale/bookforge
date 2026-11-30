"""Schmale Hülle um die Anthropic API. In Tests per set_llm()/set_stream_llm() austauschbar."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, Literal

from app.config import get_settings
from app.errors import AppError

Effort = Literal["low", "medium", "high", "xhigh", "max"]

# Bei einer Ablehnung durch die Sicherheitsfilter springt serverseitig ein Ersatzmodell ein.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def _client():
    import anthropic

    settings = get_settings()
    if not settings.api_key_configured:
        raise AppError(400, "llm.no_api_key")
    return anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value())


def _request(
    *, system: str, prompt: str, model: str, max_tokens: int, effort: Effort, schema: dict | None
) -> dict[str, Any]:
    output_config: dict[str, Any] = {"effort": effort}
    if schema is not None:
        output_config["format"] = {"type": "json_schema", "schema": schema}
    return {
        "model": model,
        "max_tokens": max_tokens,
        # Systemprompt als Block mit Cache-Markierung: Stil, Bible und Script bleiben über
        # mehrere Aufrufe gleich und werden so günstiger wiederverwendet.
        "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": prompt}],
        "output_config": output_config,
        "betas": [FALLBACK_BETA],
        "fallbacks": "default",
    }


@contextmanager
def _translate_errors(model: str):
    import anthropic

    try:
        yield
    except anthropic.AuthenticationError:
        raise AppError(400, "llm.auth_failed") from None
    except anthropic.PermissionDeniedError:
        raise AppError(400, "llm.permission_denied") from None
    except anthropic.NotFoundError:
        raise AppError(400, "llm.model_not_found", model=model) from None
    except anthropic.RateLimitError:
        raise AppError(429, "llm.rate_limited") from None
    except anthropic.APIStatusError as exc:
        raise AppError(502, "llm.api_error", status=exc.status_code) from None
    except anthropic.APIConnectionError:
        raise AppError(502, "llm.connection_error") from None


def _text_of(message) -> str:
    if message.stop_reason == "refusal":
        raise AppError(422, "llm.refused")
    return "".join(block.text for block in message.content if block.type == "text").strip()


def anthropic_llm(
    *,
    system: str,
    prompt: str,
    model: str,
    max_tokens: int,
    effort: Effort,
    schema: dict | None = None,
) -> str:
    client = _client()
    params = _request(
        system=system,
        prompt=prompt,
        model=model,
        max_tokens=max_tokens,
        effort=effort,
        schema=schema,
    )
    with _translate_errors(model), client.beta.messages.stream(**params) as stream:
        return _text_of(stream.get_final_message())


def anthropic_stream_llm(
    *, system: str, prompt: str, model: str, max_tokens: int, effort: Effort
) -> Iterator[str]:
    client = _client()
    params = _request(
        system=system, prompt=prompt, model=model, max_tokens=max_tokens, effort=effort, schema=None
    )
    with _translate_errors(model), client.beta.messages.stream(**params) as stream:
        yield from stream.text_stream
        final = stream.get_final_message()
    if final.stop_reason == "refusal":
        raise AppError(422, "llm.refused")
    if final.stop_reason == "max_tokens":
        raise AppError(422, "llm.too_long")


_llm: Callable[..., str] = anthropic_llm
_stream_llm: Callable[..., Iterator[str]] = anthropic_stream_llm


def set_llm(llm: Callable[..., str]) -> None:
    """Für Tests: LLM-Aufruf austauschen."""
    global _llm
    _llm = llm


def set_stream_llm(llm: Callable[..., Iterator[str]]) -> None:
    global _stream_llm
    _stream_llm = llm


def reset_llm() -> None:
    set_llm(anthropic_llm)
    set_stream_llm(anthropic_stream_llm)


def _check_key(real: bool) -> None:
    if real and not get_settings().api_key_configured:
        raise AppError(400, "llm.no_api_key")


def complete(
    *,
    system: str,
    prompt: str,
    model: str | None = None,
    max_tokens: int = 16000,
    effort: Effort = "medium",
) -> str:
    _check_key(_llm is anthropic_llm)
    return _llm(
        system=system,
        prompt=prompt,
        model=model or get_settings().bookforge_model_analysis,
        max_tokens=max_tokens,
        effort=effort,
    )


def complete_json(
    *,
    system: str,
    prompt: str,
    schema: dict,
    model: str | None = None,
    max_tokens: int = 16000,
    effort: Effort = "medium",
) -> Any:
    """Antwort als JSON, durch output_config.format garantiert schema-konform."""
    _check_key(_llm is anthropic_llm)
    text = _llm(
        system=system,
        prompt=prompt,
        model=model or get_settings().bookforge_model_analysis,
        max_tokens=max_tokens,
        effort=effort,
        schema=schema,
    )
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        raise AppError(502, "llm.invalid_json") from None


def stream(
    *,
    system: str,
    prompt: str,
    model: str | None = None,
    max_tokens: int = 64000,
    effort: Effort = "high",
) -> Iterator[str]:
    _check_key(_stream_llm is anthropic_stream_llm)
    return _stream_llm(
        system=system,
        prompt=prompt,
        model=model or get_settings().bookforge_model_writer,
        max_tokens=max_tokens,
        effort=effort,
    )
