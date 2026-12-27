"""Fetch current model prices from the official Anthropic pricing page.

No API returns prices, but the docs page has a Markdown version with one table per model
(`| Model | Base input tokens | 5m cache writes | 1h cache writes | Cache hits ... | Output |`).
Parsing it costs nothing and needs no API key.
"""

import re

import httpx
from pydantic import BaseModel

from app.costs.pricing import ModelPrice, Pricing, get_pricing, save_pricing
from app.errors import AppError, bad_request

PRICING_URL = "https://platform.claude.com/docs/en/about-claude/pricing.md"
_HEADER = re.compile(r"^\|\s*Model\s*\|\s*Base input tokens", re.IGNORECASE)
_PRICE = re.compile(r"\$\s*([0-9]+(?:\.[0-9]+)?)\s*/\s*MTok", re.IGNORECASE)
_SUP = re.compile(r"<sup>.*?</sup>", re.IGNORECASE)
_PAREN = re.compile(r"\((.*)\)")


class PriceUpdate(BaseModel):
    pricing: Pricing
    changed: list[str]


def fetch_markdown() -> str:
    try:
        response = httpx.get(PRICING_URL, timeout=15, follow_redirects=True)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise AppError(502, "costs.pricing_fetch_failed") from exc
    return response.text


def _model_id(cell: str) -> str | None:
    """'Claude Opus 5.5' -> 'claude-opus-5-5'. Skipped: retired models (not callable on the
    Anthropic API; as the dearest of their family they would also set the price of its unknown
    models) and Haiku 5.5's second row for prompts over 100K tokens, which BookForge stays
    below."""
    match = _PAREN.search(cell)
    if match and re.search(r"\bretired\b|\bprompts over\b", match.group(1), re.IGNORECASE):
        return None
    name = _PAREN.sub("", cell).strip().lower()
    if not name.startswith("claude "):
        return None
    return re.sub(r"[\s.]+", "-", name)


def _price(cell: str) -> float | None:
    match = _PRICE.search(_SUP.sub("", cell))
    return float(match.group(1)) if match else None


def parse_prices(markdown: str) -> dict[str, ModelPrice]:
    lines = markdown.splitlines()
    start = next((i for i, line in enumerate(lines) if _HEADER.match(line.strip())), None)
    prices: dict[str, ModelPrice] = {}
    if start is not None:
        for line in lines[start + 2 :]:  # skip header and separator
            line = line.strip()
            if not line.startswith("|"):
                break
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) < 6:
                continue
            model = _model_id(cells[0])
            inp, write, write_1h, read, out = (_price(c) for c in cells[1:6])
            if model is None or None in (inp, write, read, out) or model in prices:
                continue
            prices[model] = ModelPrice(
                input=inp, output=out, cache_read=read, cache_write=write, cache_write_1h=write_1h
            )
    if not prices:
        raise bad_request("costs.pricing_parse_failed")
    return prices


def update_from_web() -> PriceUpdate:
    current = get_pricing()
    fetched = {
        # The parsed table has base prices only; keep a known long-context tier.
        name: price.model_copy(update={"long_context": old.long_context})
        if (old := current.models.get(name)) and price.long_context is None
        else price
        for name, price in parse_prices(fetch_markdown()).items()
    }
    changed = sorted(name for name, price in fetched.items() if current.models.get(name) != price)
    merged = Pricing(batch_discount=current.batch_discount, models={**current.models, **fetched})
    return PriceUpdate(pricing=save_pricing(merged), changed=changed)
