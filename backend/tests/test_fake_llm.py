"""Offline fake of Claude (BOOKFORGE_FAKE_LLM) and the demo seed script."""

import importlib
import json
import pkgutil
import time

import pytest
from fastapi.testclient import TestClient

import app
from app.config import get_settings
from app.costs import tracker
from app.generation.scenes import ScenePlan
from app.llm import client as llm
from app.llm import fake
from app.llm.described import complete_described
from app.llm.reading import WAITING
from app.llm.schema import strict_schema
from app.main import create_app
from app.marketing import service as marketing
from scripts.seed_demo import seed
from tests.helpers.threads import HOLD, PATIENCE

# Every keyword the strict schemas use; a new one needs support in fake.from_schema.
KEYWORDS = {
    *("type", "properties", "required", "additionalProperties", "items", "enum", "anyOf"),
    *("minLength", "maxLength", "minItems", "maxItems", "minimum", "maximum"),
}
TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "null": type(None),
}


def check(value, schema, path="$"):
    """Small validator for the subset of JSON Schema that strict_schema produces."""
    assert set(schema) <= KEYWORDS, f"{path}: unsupported keywords {set(schema) - KEYWORDS}"
    if "anyOf" in schema:
        errors = []
        for option in schema["anyOf"]:
            try:
                return check(value, option, path)
            except AssertionError as exc:
                errors.append(exc)
        raise AssertionError(f"{path}: no anyOf option fits: {errors}")
    if "enum" in schema:
        assert value in schema["enum"], f"{path}: {value!r} not in enum"
    kinds = schema.get("type")
    if kinds is not None:
        kinds = kinds if isinstance(kinds, list) else [kinds]
        ok = any(
            isinstance(value, TYPES[k]) and not (k in ("integer", "number") and value is True)
            for k in kinds
        )
        assert ok, f"{path}: {value!r} is not {kinds}"
    if isinstance(value, str):
        assert schema.get("minLength", 0) <= len(value) <= schema.get("maxLength", len(value))
    if isinstance(value, int | float) and not isinstance(value, bool):
        assert schema.get("minimum", value) <= value <= schema.get("maximum", value), path
    if isinstance(value, list):
        assert schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", len(value))
    if isinstance(value, dict):
        props = schema.get("properties", {})
        assert set(schema.get("required", [])) <= set(value), f"{path}: missing keys"
        if schema.get("additionalProperties") is False:
            assert set(value) <= set(props), f"{path}: extra keys"
        for key, sub in props.items():
            check(value[key], sub, f"{path}.{key}")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            check(item, schema["items"], f"{path}[{i}]")


def app_schemas() -> dict[str, dict]:
    """The answer schemas the app sends to Claude: module constants plus the built ones."""
    found = {}
    for module in pkgutil.walk_packages(app.__path__, "app."):
        mod = importlib.import_module(module.name)
        for name, value in vars(mod).items():
            if "SCHEMA" in name and name.isupper() and isinstance(value, dict):
                found[f"{module.name}.{name}"] = value
    found["scenes"] = strict_schema(ScenePlan)
    found["marketing"] = marketing.answer_schema(list(marketing.FIELD_TYPES))
    return found


SCHEMAS = app_schemas()


def test_finds_the_app_schemas():
    assert len(SCHEMAS) >= 25


@pytest.mark.parametrize("name", sorted(SCHEMAS))
def test_fake_answer_fits_schema(name):
    schema = SCHEMAS[name]
    text = fake.fake_llm(
        system="s", prompt="p", model="m", max_tokens=1, effort="low", schema=schema
    )
    check(json.loads(text), schema)


def test_prose_has_scene_breaks():
    text = fake.prose()
    assert text.count("\n\n* * *\n\n") == 2
    assert "Mara" in text


@pytest.fixture
def fake_client(monkeypatch):
    monkeypatch.setenv("BOOKFORGE_FAKE_LLM", "true")
    get_settings.cache_clear()
    return TestClient(create_app())


def test_quotes_come_from_the_prompt():
    """Issue #246: quotes name a sentence of the prompt, so auto-fix can locate them."""
    schema = {
        "type": "object",
        "properties": {"quote": {"type": "string"}, "explanation": {"type": "string"}},
    }
    chapter = fake.prose()
    answer = json.loads(
        fake.fake_llm(
            system="s", prompt=chapter, model="m", max_tokens=1, effort="low", schema=schema
        )
    )
    assert answer["quote"] in chapter and answer["explanation"] == "Platzhalter"
    blind = json.loads(
        fake.fake_llm(system="s", prompt="x", model="m", max_tokens=1, effort="low", schema=schema)
    )
    assert blind["quote"] == "Platzhalter"


def test_setting_installs_the_fake(fake_client):
    health = fake_client.get("/api/health").json()
    assert health["fake_llm"] is True
    assert health["api_key_configured"] is True
    assert llm.complete(system="s", prompt="p") == fake.prose()
    assert "".join(llm.stream(system="s", prompt="p")) == fake.prose()


@pytest.mark.parametrize("language", ["de", "en"])
def test_schema_described_in_the_prompt_is_answered_at_once(fake_client, language):
    """A second call would double the thinking time of THINK_MARK and the booked cost."""
    with tracker.usage_context(project="demo", action="beats"):
        plan = complete_described(
            ScenePlan, profile="scene_plan", book="b", prompt="p", language=language
        )
    assert plan.scenes
    with tracker.connect() as conn:
        assert conn.execute("SELECT count(*) FROM llm_usage").fetchone()[0] == 1


def test_slow_mark_only_slows_the_stream(fake_client, monkeypatch):
    pauses = []
    monkeypatch.setattr(fake.time, "sleep", pauses.append)
    list(llm.stream(system="s", prompt="p"))
    assert not any(pauses)
    assert "".join(llm.stream(system="s", prompt=f"p {fake.SLOW_MARK}")) == fake.prose()
    assert sum(pauses) > 2


def test_think_mark_is_silent_before_any_answer_until_a_cancel(fake_client, monkeypatch):
    monkeypatch.setattr(fake, "THINK_SECONDS", 0.4)
    marked = f"p {fake.THINK_MARK}"
    started = time.monotonic()
    assert llm.complete(system="s", prompt=marked) == fake.prose()
    assert time.monotonic() - started >= 0.4
    pieces = list(llm.stream(system="s", prompt="p", prefix=marked))
    assert (pieces[0], "".join(pieces)) == (WAITING, fake.prose())

    monkeypatch.setattr(fake, "THINK_SECONDS", HOLD)
    stream = llm.stream(system="s", prompt=marked)
    assert next(stream) == WAITING
    started = time.monotonic()
    stream.close()
    assert time.monotonic() - started < PATIENCE


def test_calls_book_usage(fake_client):
    project = fake_client.post("/api/projects", json={"title": "Demo", "genre": "fantasy"}).json()
    with tracker.usage_context(project=project["slug"], action="draft"):
        llm.complete(system="s" * 400, prompt="p" * 800)
        list(llm.stream(system="s", prompt="p"))
    total = fake_client.get(f"/api/projects/{project['slug']}/costs").json()["total"]
    assert total["calls"] == 2
    assert total["output_tokens"] > 0
    assert total["cost_usd"] > 0


def test_batch_ends_at_once(fake_client):
    schema = strict_schema(ScenePlan)
    request = llm.batch_request("ch-1", system="s", prompt="p", schema=schema)
    info = llm.batch_poll(llm.batch_submit([request]))
    assert info["status"] == "ended"
    check(json.loads(info["results"]["ch-1"]["text"]), schema)


def test_seed_creates_the_demo(fake_client):
    created = seed(fake_client)
    base = f"/api/projects/{created['project']}"
    status = {c["number"]: c["status"] for c in fake_client.get(f"{base}/chapters").json()}
    assert status[1] not in ("planned", "plan_approved")
    assert status[2] == "plan_approved"
    assert status[3] == status[4] == "planned"
    assert fake_client.get(f"{base}/chapters/2").json()["beats"].startswith("1. **")
    assert len(fake_client.get(f"{base}/threads").json()) == 2
    assert len(fake_client.get(f"{base}/setups").json()) == 2
    series = fake_client.get(f"/api/series/{created['series']}").json()
    assert series["volumes"] == [created["project"], created["volume"]]
    translation = fake_client.get(f"{base}/translations").json()
    assert translation["slug"] == created["translation"]


def test_string_lists_are_distinct():
    schema = {"type": "array", "minItems": 3, "items": {"type": "string", "maxLength": 11}}
    values = fake.from_schema(schema, "options")
    assert len(set(values)) == len(values) == 3
    assert all(len(v) <= 11 for v in values)


def test_fake_mode_embeds_offline(monkeypatch):
    from app.style import passages

    passages.set_embedder(passages.fastembed_embedder)
    monkeypatch.setenv("BOOKFORGE_FAKE_LLM", "true")
    get_settings.cache_clear()
    create_app()
    assert passages._embedder is fake.fake_embedder
