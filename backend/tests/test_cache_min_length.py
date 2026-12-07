"""Cache markers only on prefixes the model can cache (llm/blocks.py MIN_CACHE_TOKENS)."""

import warnings

from app.llm import blocks, request
from app.llm import client as llm
from tests.helpers.chapters import draft
from tests.workflow import accept

LONG = "Wort " * 1000  # about 1400 tokens by the estimate


def _params(system, prefix=None, model="claude-opus-5-5"):
    return request._request(
        system=system, prompt="task", model=model, max_tokens=10, effort="low", prefix=prefix
    )


def test_minimum_per_model():
    assert blocks.min_cache_tokens("claude-opus-5-5") == 512
    assert blocks.min_cache_tokens("claude-sonnet-5-5") == 512
    assert blocks.min_cache_tokens("claude-sonnet-5") == 1024
    assert blocks.min_cache_tokens("claude-haiku-4-5-20251001") == 4096


def test_marker_on_a_short_prefix_is_dropped():
    params = _params(["kurz", "auch kurz"])
    assert [b.get("cache_control") for b in params["system"]] == [None, None]
    # What counts is the prefix up to the marker: a short first block, then a long one
    params = _params(["kurz", LONG])
    assert [b.get("cache_control") for b in params["system"]] == [None, blocks.MARKER]
    params = _params([LONG, "kurz"], prefix="Kapitel")
    assert params["system"][0]["cache_control"] == blocks.MARKER_1H
    assert all("cache_control" in b for b in params["messages"][0]["content"][:2])


def test_minimum_follows_the_model():
    medium = "Wort " * 2000  # about 2900 tokens: enough for Opus 5.5, too short for Haiku 4.5
    assert "cache_control" in _params(["", medium])["system"][0]
    assert "cache_control" not in _params([medium], model="claude-haiku-4-5")["system"][0]


def test_warns_about_markers_below_the_minimum(client, book, claude, monkeypatch):
    """Not a failure: the request drops such a marker. The warning shows call sites whose
    cached block is too short for the model with the test book, worth a look when it grows."""
    raw: list[dict] = []
    inner, inner_stream = llm._llm, llm._stream_llm

    def record(**kwargs):
        raw.append(kwargs)
        return inner(**kwargs)

    def record_stream(**kwargs):
        raw.append(kwargs)
        yield from inner_stream(**kwargs)

    llm.set_llm(record)
    llm.set_stream_llm(record_stream)
    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht", "brief": "Abend"})
    client.post(f"/api/projects/{book}/chapters/1/beats")
    draft(client, book, 1)
    assert accept(client, book, 1).status_code == 200
    assert raw

    monkeypatch.setattr(request, "drop_short_markers", lambda params: params)
    for kwargs in raw:
        short = blocks.short_markers(request._request(**kwargs))
        if short:
            where = kwargs["prompt"][-60:].replace("\n", " ")
            warnings.warn(
                f"{len(short)} cache marker(s) below {blocks.min_cache_tokens(kwargs['model'])}"
                f" tokens for {kwargs['model']} (task …{where})",
                stacklevel=1,
            )
