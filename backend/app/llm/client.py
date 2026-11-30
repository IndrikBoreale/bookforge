"""Schmale Hülle um die Anthropic API. In Tests per set_llm() austauschbar."""

from collections.abc import Callable
from typing import Literal

from app.config import get_settings
from app.errors import AppError

Effort = Literal["low", "medium", "high", "xhigh", "max"]

# Bei einer Ablehnung durch die Sicherheitsfilter springt serverseitig ein Ersatzmodell ein.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def anthropic_llm(*, system: str, prompt: str, model: str, max_tokens: int, effort: Effort) -> str:
    import anthropic

    settings = get_settings()
    if not settings.api_key_configured:
        raise AppError(400, "llm.no_api_key")
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value())
    try:
        response = client.beta.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": effort},
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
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

    if response.stop_reason == "refusal":
        raise AppError(422, "llm.refused")
    return "".join(block.text for block in response.content if block.type == "text").strip()


_llm: Callable[..., str] = anthropic_llm


def set_llm(llm: Callable[..., str]) -> None:
    """Für Tests: LLM-Aufruf austauschen."""
    global _llm
    _llm = llm


def reset_llm() -> None:
    set_llm(anthropic_llm)


def complete(
    *,
    system: str,
    prompt: str,
    model: str | None = None,
    max_tokens: int = 16000,
    effort: Effort = "medium",
) -> str:
    settings = get_settings()
    if _llm is anthropic_llm and not settings.api_key_configured:
        raise AppError(400, "llm.no_api_key")
    return _llm(
        system=system,
        prompt=prompt,
        model=model or settings.bookforge_model_analysis,
        max_tokens=max_tokens,
        effort=effort,
    )
