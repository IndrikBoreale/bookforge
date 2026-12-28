"""What a request may cost: expected (for the dry run) and at most (for the dollar limit).

Both are estimates made from the length of the prompt. The upper bound assumes few characters
per token, every marked block written to the cache and an answer that fills `max_tokens`.
"""

import json
import re
from dataclasses import dataclass
from typing import Any

from app.costs import calibration, pricing

# Characters per token: as the app counts German books (nearly all cases are German; English has
# more), and for the bound a value below everything measured so far (1.97 to 2.05)
EXPECTED_CHARS, SAFE_CHARS = calibration.DEFAULT["de"], 1.6
SAFE_OVERHEAD = 500  # tokens the API adds itself (answer format, roles)


def table() -> pricing.Pricing:
    """The prices the app ships, without the changes the author made in their data folder."""
    return pricing.Pricing(models=dict(pricing.DEFAULT_MODELS))


@dataclass(frozen=True)
class PromptSize:
    """Characters of a request by how the API bills them the first time."""

    plain: int
    write_5m: int
    write_1h: int

    @property
    def total(self) -> int:
        return self.plain + self.write_5m + self.write_1h


def _text_blocks(params: dict[str, Any]) -> list[dict[str, Any]]:
    system = params.get("system") or []
    groups = [system, *(m["content"] for m in params["messages"])]
    blocks: list[dict[str, Any]] = []
    for group in groups:
        blocks += [{"text": group}] if isinstance(group, str) else group
    return blocks


def prompt_size(params: dict[str, Any]) -> PromptSize:
    """A marker caches everything before it, so unmarked text counts to the next marker."""
    pending = short = long = 0
    for block in _text_blocks(params):
        pending += len(block.get("text", ""))
        marker = block.get("cache_control")
        if marker:
            if marker.get("ttl") == "1h":
                long += pending
            else:
                short += pending
            pending = 0
    schema = params.get("output_config", {}).get("format")
    if schema:
        pending += len(json.dumps(schema))
    return PromptSize(pending, short, long)


def _cost(params: dict, output: int, chars: float, extra: int, batch: bool) -> float:
    size = prompt_size(params)
    long = int(size.write_1h / chars)
    return pricing.cost_usd(
        params["model"],
        input_tokens=int(size.plain / chars) + extra,
        output_tokens=output,
        cache_write_tokens=int(size.write_5m / chars) + long,
        cache_write_1h_tokens=long,
        batch=batch,
        pricing=table(),
    )


def expected(params: dict[str, Any], output: int, batch: bool) -> float:
    return _cost(params, min(output, params["max_tokens"]), EXPECTED_CHARS, 0, batch)


def at_most(params: dict[str, Any], batch: bool) -> float:
    return _cost(params, params["max_tokens"], SAFE_CHARS, SAFE_OVERHEAD, batch)


def expected_input(params: dict[str, Any]) -> int:
    return int(prompt_size(params).total / EXPECTED_CHARS) + 1


def used(model: str, usage: dict[str, int], batch: bool) -> float:
    """Cost of a finished call from the usage values of the API (see wire.usage_of)."""
    model = re.sub(r"-\d{8}$", "", model)
    return pricing.cost_usd(
        model,
        input_tokens=usage["input"],
        output_tokens=usage["output"],
        cache_read_tokens=usage["cache_read"],
        cache_write_tokens=usage["cache_write_5m"] + usage["cache_write_1h"],
        cache_write_1h_tokens=usage["cache_write_1h"],
        batch=batch,
        pricing=table(),
    )
