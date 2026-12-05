# ruff: noqa: E501 (the fixture copies the real table's long lines)
import json

import httpx
import pytest

from app.config import get_settings
from app.costs import price_fetch
from app.errors import AppError

PAGE = """## Model pricing

| Model | Base input tokens | 5m cache writes | 1h cache writes | Cache hits and refreshes | Output tokens |
| :---- | :---- | :---- | :---- | :---- | :---- |
| Claude Fable 5.2 | $8 / MTok | $10 / MTok | $16 / MTok | $0.20 / MTok<sup>1</sup> | $40 / MTok |
| Claude Opus 5.5 | $3 / MTok | $3.75 / MTok | $6 / MTok | $0.15 / MTok<sup>2</sup> | $15 / MTok |
| Claude Opus 4.1 ([retired, except on Bedrock (x)](https://example.com)) | $15 / MTok | $18.75 / MTok | $30 / MTok | $1.50 / MTok | $75 / MTok |
| Claude Sonnet 5 | $2 / MTok<sup>3</sup> | $2.50 / MTok | $4 / MTok | $0.20 / MTok | $10 / MTok<sup>3</sup> |
| Claude Haiku 5.5 (for prompts up to 100,000 tokens) | $0.10 / MTok | $0.125 / MTok | $0.20 / MTok | $0.01 / MTok | $0.50 / MTok |
| Claude Haiku 5.5 (for prompts over 100,000 tokens) | $0.50 / MTok | $0.625 / MTok | $1 / MTok | $0.05 / MTok | $2.50 / MTok |

* **MTok:** Million tokens.

| Model | Input | Output |
| :---- | :---- | :---- |
| Claude Opus 5.5 | $99 / MTok | $99 / MTok |
"""


def test_parse_prices():
    prices = price_fetch.parse_prices(PAGE)
    assert set(prices) == {
        "claude-fable-5-2",
        "claude-opus-5-5",
        "claude-sonnet-5",
        "claude-haiku-5-5",
    }
    opus = prices["claude-opus-5-5"]
    assert (opus.input, opus.output, opus.cache_read, opus.cache_write) == (3, 15, 0.15, 3.75)
    assert opus.cache_write_1h == 6
    assert prices["claude-sonnet-5"].input == 2
    assert prices["claude-haiku-5-5"].input == 0.10  # the "up to 100K" row wins


def test_parse_prices_rejects_unknown_layout():
    with pytest.raises(AppError) as exc:
        price_fetch.parse_prices("# Pricing\n\nNo table here.")
    assert exc.value.detail["code"] == "costs.pricing_parse_failed"


def test_refresh_saves_changed_prices(client, monkeypatch):
    monkeypatch.setattr(price_fetch, "fetch_markdown", lambda: PAGE)
    res = client.post("/api/costs/pricing/refresh")
    assert res.status_code == 200
    body = res.json()
    assert body["changed"] == ["claude-opus-5-5"]
    assert body["pricing"]["models"]["claude-opus-5-5"]["input"] == 3
    stored = json.loads((get_settings().bookforge_data / "pricing.json").read_text("utf-8"))
    assert set(stored["models"]) == {"claude-opus-5-5"}

    # A second refresh with the same page changes nothing.
    assert client.post("/api/costs/pricing/refresh").json()["changed"] == []
    assert client.get("/api/costs/pricing").json()["models"]["claude-opus-5-5"]["input"] == 3


def test_refresh_reports_fetch_failure(client, monkeypatch):
    def fail(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(price_fetch.httpx, "get", fail)
    res = client.post("/api/costs/pricing/refresh")
    assert res.status_code == 502
    assert res.json()["detail"]["code"] == "costs.pricing_fetch_failed"
