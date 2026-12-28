"""Request building and error mapping for the Anthropic API, shared by client.py and batch.py."""

from contextlib import contextmanager
from typing import Any, Literal

from app.config import get_settings
from app.costs import tracker
from app.errors import AppError
from app.llm.blocks import System, cached_blocks, drop_short_markers, split_changing

Effort = Literal["low", "medium", "high", "xhigh", "max"]

# If the safety filters refuse, a fallback model takes over on the server side.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models the API offers no server-side fallback for (by the start of their ID)
WITHOUT_FALLBACK = ("claude-haiku-",)


def _client():
    import anthropic

    settings = get_settings()
    if not settings.api_key_configured:
        raise AppError(400, "llm.no_api_key")
    return anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value())


def _request(
    *,
    system: System,
    prompt: str,
    model: str,
    max_tokens: int,
    effort: Effort,
    schema: dict | None = None,
    prefix: str | None = None,
) -> dict[str, Any]:
    output_config: dict[str, Any] = {"effort": effort}
    if schema is not None:
        output_config["format"] = {"type": "json_schema", "schema": schema}
    system, changing = split_changing(system, prefix)
    return drop_short_markers(
        {
            "model": model,
            "max_tokens": max_tokens,
            # Cache markers: style, script and Bible are reused cheaply across calls.
            "system": cached_blocks(system),
            "messages": [{"role": "user", "content": _content(prompt, prefix, changing)}],
            "output_config": output_config,
            "betas": [FALLBACK_BETA],
            "fallbacks": "default",
        }
    )


def prompt_chars(system: System, prompt: str, prefix: str | None) -> int:
    blocks = [system] if isinstance(system, str) else system
    return sum(map(len, blocks)) + len(prefix or "") + len(prompt)


def _content(prompt: str, prefix: str | None, changing: str = "") -> str | list[dict[str, Any]]:
    """User message. A stable prefix (e.g. the chapter context) gets its own cache marker,
    so several calls that only differ in the rest of the prompt read it from the cache. The
    changing system part (see blocks.split_changing) follows it as a block with its own marker."""
    if not prefix:
        return prompt
    marker = {"type": "ephemeral"}
    content = [{"type": "text", "text": prefix, "cache_control": marker}]
    if changing:
        content.append({"type": "text", "text": changing, "cache_control": marker})
    return [*content, {"type": "text", "text": prompt}]


@contextmanager
def _translate_errors(model: str):
    import anthropic
    import httpx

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
        raise status_error(exc.status_code, str(exc)) from None
    # The SDK passes on the errors of its HTTP library once an answer has begun
    except (anthropic.APIConnectionError, httpx.TransportError):
        raise AppError(502, "llm.connection_error") from None


def status_error(status: int, message: str) -> AppError:
    """Maps an API status error that has no dedicated exception class to a message key."""
    if status == 400 and "credit balance" in message.lower():
        # The API reports exhausted prepaid credits as a plain 400 invalid_request_error.
        return AppError(402, "llm.credits_exhausted")
    if status == 529:
        return AppError(503, "llm.overloaded")
    return AppError(502, "llm.api_error", status=status)


def stop_error(stop_reason: str | None) -> AppError | None:
    """The error of an answer that must not be used although the API call succeeded; None for a
    complete one. Whatever is not known to be complete is not."""
    if stop_reason in ("end_turn", "stop_sequence"):
        return None
    if stop_reason is None:  # The answer just ended: the connection was closed in the middle
        return AppError(502, "llm.connection_error")
    if stop_reason == "refusal":
        return AppError(422, "llm.refused")
    if stop_reason in ("max_tokens", "model_context_window_exceeded"):  # Cut off
        return AppError(422, "llm.too_long")
    # schema_enforcement_failed (models after 5.5), or a reason this app does not know
    return AppError(502, "llm.invalid_json")


def _check_key(real: bool) -> None:
    if real and not get_settings().api_key_configured:
        raise AppError(400, "llm.no_api_key")
    tracker.check_budget()
