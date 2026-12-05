"""Price table per model in USD per million tokens.

The defaults follow the Anthropic price list (as of 2026-11). They can be overridden per
model in the UI; overrides are stored in data/pricing.json, so new or repriced models work
without code changes.

Cost rules of the API:
- Cache writes cost 1.25x the input price with the 5-minute TTL (most calls) and 2x with
  the 1-hour TTL (the stable book block, see llm/blocks.py). Price files from before the
  1-hour price get it filled in as 2x input.
- Cache reads have their own, model-specific price.
- The Batch API halves every price, including cache reads and writes.
"""

import json
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.config import get_settings


class TierPrice(BaseModel):
    input: float = Field(ge=0)
    output: float = Field(ge=0)
    cache_read: float = Field(ge=0)
    cache_write: float = Field(ge=0)
    cache_write_1h: float = Field(ge=0)

    @model_validator(mode="before")
    @classmethod
    def _default_write_1h(cls, data: Any) -> Any:
        """Older pricing.json files have no 1-hour price: the API charges 2x input."""
        if isinstance(data, dict) and data.get("cache_write_1h") is None and "input" in data:
            data = {**data, "cache_write_1h": round(float(data["input"]) * 2, 4)}
        return data


class LongContextPrice(TierPrice):
    """Prices for a whole call whose prompt (input plus cache tokens) exceeds `threshold`."""

    threshold: int = Field(gt=0)


class ModelPrice(TierPrice):
    # None for models without a long-context surcharge (and in older pricing.json files).
    long_context: LongContextPrice | None = None


class Pricing(BaseModel):
    batch_discount: float = Field(0.5, ge=0, le=1)
    models: dict[str, ModelPrice]


def _p(inp: float, out: float, read: float) -> ModelPrice:
    return ModelPrice(
        input=inp,
        output=out,
        cache_read=read,
        cache_write=round(inp * 1.25, 4),
        cache_write_1h=round(inp * 2, 4),
    )


DEFAULT_MODELS: dict[str, ModelPrice] = {
    "claude-fable-5-2": _p(8.0, 40.0, 0.20),
    "claude-fable-5-1": _p(10.0, 50.0, 0.25),
    "claude-fable-5": _p(10.0, 50.0, 1.0),
    "claude-opus-5-5": _p(4.0, 20.0, 0.20),
    "claude-opus-5": _p(5.0, 25.0, 0.50),
    "claude-opus-4-8": _p(5.0, 25.0, 0.50),
    "claude-opus-4-7": _p(5.0, 25.0, 0.50),
    "claude-opus-4-6": _p(5.0, 25.0, 0.50),
    "claude-sonnet-5-5": _p(2.0, 10.0, 0.10),
    "claude-sonnet-5": _p(2.0, 10.0, 0.20),
    "claude-sonnet-4-6": _p(3.0, 15.0, 0.30),
    # Haiku 5.5 costs 5x above 100K prompt tokens; the cache prices of that tier are
    # assumed to scale the same way.
    "claude-haiku-5-5": _p(0.10, 0.50, 0.01).model_copy(
        update={
            "long_context": LongContextPrice(
                threshold=100_000,
                input=0.50,
                output=2.50,
                cache_read=0.05,
                cache_write=0.625,
                cache_write_1h=1.0,
            )
        }
    ),
    "claude-haiku-4-5": _p(1.0, 5.0, 0.10),
}

# Used when a model is neither in the table nor matches a known family.
FALLBACK_MODEL = "claude-opus-5-5"
DEFAULT_BATCH_DISCOUNT = 0.5


def _path():
    return get_settings().bookforge_data / "pricing.json"


def _overrides() -> dict[str, Any]:
    path = _path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def get_pricing() -> Pricing:
    data = _overrides()
    models = dict(DEFAULT_MODELS)
    for name, price in (data.get("models") or {}).items():
        try:
            models[name] = ModelPrice.model_validate(price)
        except ValueError:
            continue
    return Pricing(batch_discount=data.get("batch_discount", DEFAULT_BATCH_DISCOUNT), models=models)


def save_pricing(pricing: Pricing) -> Pricing:
    """Store only what differs from the defaults so later default updates still apply."""
    changed = {
        name: price.model_dump()
        for name, price in pricing.models.items()
        if DEFAULT_MODELS.get(name) != price
    }
    data: dict[str, Any] = {"models": changed}
    if pricing.batch_discount != DEFAULT_BATCH_DISCOUNT:
        data["batch_discount"] = pricing.batch_discount
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), "utf-8")
    return get_pricing()


def reset_pricing() -> Pricing:
    _path().unlink(missing_ok=True)
    return get_pricing()


def price_for(model: str, pricing: Pricing | None = None) -> tuple[ModelPrice, bool]:
    """Price of a model and whether it was known. Unknown IDs with a date or other suffix
    (claude-opus-5-5-20270101) fall back to the longest known prefix."""
    pricing = pricing or get_pricing()
    if model in pricing.models:
        return pricing.models[model], True
    prefixes = [name for name in pricing.models if model.startswith(name)]
    if prefixes:
        return pricing.models[max(prefixes, key=len)], True
    return pricing.models.get(FALLBACK_MODEL, DEFAULT_MODELS[FALLBACK_MODEL]), False


def cost_usd(
    model: str,
    *,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    cache_write_1h_tokens: int = 0,
    batch: bool = False,
    pricing: Pricing | None = None,
) -> float:
    """cache_write_tokens is the total of all cache writes; cache_write_1h_tokens is the
    part of it written with the 1-hour TTL (priced at cache_write_1h)."""
    pricing = pricing or get_pricing()
    base, _known = price_for(model, pricing)
    long = base.long_context
    prompt = input_tokens + cache_read_tokens + cache_write_tokens
    write_1h = min(cache_write_1h_tokens, cache_write_tokens)
    price: TierPrice = long if long and prompt > long.threshold else base
    total = (
        input_tokens * price.input
        + output_tokens * price.output
        + cache_read_tokens * price.cache_read
        + (cache_write_tokens - write_1h) * price.cache_write
        + write_1h * price.cache_write_1h
    ) / 1_000_000
    if batch:
        total *= pricing.batch_discount
    return total
