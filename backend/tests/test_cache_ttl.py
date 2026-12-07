"""One-hour cache for the stable book block; 1-hour cache writes priced separately."""

import json
from types import SimpleNamespace

import pytest

from app.costs import pricing, tracker
from app.llm import blocks
from app.llm import client as llm

MARKER = {"type": "ephemeral"}
MARKER_1H = {"type": "ephemeral", "ttl": "1h"}


@pytest.fixture(autouse=True)
def any_length_caches(monkeypatch):
    """The short test texts would fall below the minimum cacheable length (blocks.py)."""
    monkeypatch.setattr(blocks, "min_cache_tokens", lambda model: 0)


def _request(system, prefix=None):
    return llm._request(
        system=system, prompt="task", model="m", max_tokens=10, effort="low", prefix=prefix
    )


def test_only_the_stable_book_block_is_cached_for_an_hour():
    params = _request(["stable", "changing"])
    assert [b["cache_control"] for b in params["system"]] == [MARKER_1H, MARKER]
    # 1-hour entries must come before 5-minute ones: the user prefix and the changing block
    # behind it (issue #242) stay at 5 minutes
    params = _request(["stable", "changing"], prefix="chapter")
    assert [b["cache_control"] for b in params["system"]] == [MARKER_1H]
    content = params["messages"][0]["content"]
    assert [b.get("cache_control") for b in content] == [MARKER, MARKER, None]
    # One-off calls with a single text keep the cheaper 5-minute write
    assert _request("one")["system"][0]["cache_control"] == MARKER
    # Without a stable block the changing one is not promoted to an hour
    assert _request(["", "changing"])["system"] == [
        {"type": "text", "text": "changing", "cache_control": MARKER}
    ]


def test_batch_requests_keep_the_one_hour_marker():
    params = llm.batch_request("ch-1", system=["stable", "changing"], prompt="task", model="m")
    assert params["params"]["system"][0]["cache_control"] == MARKER_1H


def test_cost_of_one_hour_writes():
    # Opus 5.5: $4 input, so $5 per million 5-minute writes and $8 per million 1-hour writes
    assert pricing.price_for("claude-opus-5-5")[0].cache_write_1h == 8
    cost = pricing.cost_usd(
        "claude-opus-5-5", cache_write_tokens=3_000_000, cache_write_1h_tokens=1_000_000
    )
    assert cost == pytest.approx(2 * 5 + 8)
    batch = pricing.cost_usd(
        "claude-opus-5-5", cache_write_tokens=1_000_000, cache_write_1h_tokens=1_000_000, batch=True
    )
    assert batch == pytest.approx(4)
    # Haiku's long-context tier scales the 1-hour price the same way (2x its input)
    haiku = pricing.price_for("claude-haiku-5-5")[0]
    assert haiku.cache_write_1h == pytest.approx(0.2)
    assert haiku.long_context and haiku.long_context.cache_write_1h == pytest.approx(1.0)


def test_usage_dict_splits_writes_by_ttl():
    usage = SimpleNamespace(
        input_tokens=10,
        output_tokens=20,
        cache_read_input_tokens=30,
        cache_creation_input_tokens=500,
        cache_creation=SimpleNamespace(
            ephemeral_5m_input_tokens=100, ephemeral_1h_input_tokens=400
        ),
    )
    tokens = tracker.usage_dict(usage)
    assert tokens["cache_write_tokens"] == 500 and tokens["cache_write_1h_tokens"] == 400
    # Round trip through the dict (partial streams, batch results) keeps the split
    assert tracker.usage_dict(tokens) == tokens
    as_dict = {
        "cache_creation_input_tokens": 500,
        "cache_creation": {"ephemeral_1h_input_tokens": 7},
    }
    assert tracker.usage_dict(as_dict)["cache_write_1h_tokens"] == 7


def test_usage_without_breakdown_counts_all_writes_as_five_minutes(client):
    usage = {"cache_creation_input_tokens": 1_000_000, "cache_creation": None}
    assert tracker.usage_dict(usage)["cache_write_1h_tokens"] == 0
    assert tracker.record("claude-opus-5-5", usage) == pytest.approx(5)
    split = {
        "cache_creation_input_tokens": 1_000_000,
        "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 1_000_000},
    }
    assert tracker.record("claude-opus-5-5", split) == pytest.approx(8)
    total = client.get("/api/costs").json()["total"]
    assert total["cache_write_tokens"] == 2_000_000 and total["cost_usd"] == pytest.approx(13)


def test_old_pricing_files_get_the_one_hour_price(client):
    old = {"input": 3, "output": 15, "cache_read": 0.3, "cache_write": 3.75}
    pricing._path().parent.mkdir(parents=True, exist_ok=True)
    pricing._path().write_text(json.dumps({"models": {"old-model": old}}), "utf-8")
    assert pricing.get_pricing().models["old-model"].cache_write_1h == 6
    data = client.get("/api/costs/pricing").json()
    assert data["models"]["old-model"]["cache_write_1h"] == 6
    data["models"]["old-model"]["cache_write_1h"] = 7
    client.put("/api/costs/pricing", json=data)
    assert pricing.price_for("old-model")[0].cache_write_1h == 7
