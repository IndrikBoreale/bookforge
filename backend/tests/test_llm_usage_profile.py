"""Every recorded Claude call says what kind of call it was (M32): call profile, effort,
duration, stop reason, 1-hour cache writes and prompt length."""

import ast
from pathlib import Path

import pytest

import app
from app.config import get_settings
from app.costs import tracker
from app.db import connect
from app.llm import batch_calls, profiles
from app.llm import client as llm
from app.llm.request import _request
from tests.helpers.claude_sdk import FakeSdk

SCHEMA = {"type": "object", "properties": {}, "additionalProperties": False}
ASK = {"system": ["Buch", "Bibel"], "prefix": "Kontext", "prompt": "Aufgabe"}
CHARS = len("BuchBibelKontextAufgabe")


def rows() -> list[dict]:
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM llm_usage ORDER BY id")]


def kind(row: dict) -> tuple:
    return row["profile"], row["effort"], row["stop_reason"], row["prompt_chars"]


def test_normal_and_structured_calls(monkeypatch):
    FakeSdk(("{}", "end_turn")).install(monkeypatch)
    llm.complete(**ASK, **profiles.kwargs("chapter_summary"))
    llm.complete_json(**ASK, schema=SCHEMA, **profiles.kwargs("clarify"))
    summary, clarify = rows()
    assert kind(summary) == ("chapter_summary", "low", "end_turn", CHARS)
    assert kind(clarify) == ("clarify", "medium", "end_turn", CHARS)
    assert summary["cache_write_1h_tokens"] == 300
    assert summary["duration_ms"] >= 0


def test_streams_and_aborted_streams(monkeypatch):
    FakeSdk(("Es |war |Nacht", "end_turn")).install(monkeypatch)
    assert "".join(llm.stream(**ASK, **profiles.kwargs("draft"))) == "Es war Nacht"
    aborted = llm.stream(**ASK, **profiles.kwargs("draft"))
    assert next(aborted) == "Es "
    aborted.close()
    done, cut = rows()
    assert kind(done) == ("draft", "high", "end_turn", CHARS)
    assert kind(cut) == ("draft", "high", "aborted", CHARS)
    assert done["duration_ms"] >= 0 and cut["duration_ms"] >= 0


def test_a_cut_answer_is_recorded_with_its_stop_reason(monkeypatch):
    FakeSdk(("Halb", "max_tokens")).install(monkeypatch)
    with pytest.raises(Exception, match="llm.too_long"):
        llm.complete(**ASK, **profiles.kwargs("story_recap"))
    assert kind(rows()[0])[:3] == ("story_recap", "low", "max_tokens")


def _submit(*names: str) -> str:
    return llm.batch_submit(
        [
            llm.batch_request(f"ch-{n}", **ASK, **profiles.kwargs(name))
            for n, name in enumerate(names, start=1)
        ]
    )


def test_batch_results_get_what_was_remembered_at_the_submit(monkeypatch):
    sdk = FakeSdk().install(monkeypatch)
    batch_id = _submit("translation_chapter", "book_review")
    assert [set(request) for request in sdk.batches[0]] == [{"custom_id", "params"}] * 2
    assert rows() == []
    llm.batch_poll(batch_id)
    first, second = rows()
    assert kind(first) == ("translation_chapter", "medium", "end_turn", CHARS)
    assert kind(second) == ("book_review", "high", "end_turn", CHARS)
    assert (first["batch"], first["chapter"], first["duration_ms"]) == (1, 1, 180_000)


def test_a_batch_from_before_is_recorded_with_empty_fields(monkeypatch):
    FakeSdk().install(monkeypatch)
    batch_id = _submit("translation_chapter")
    with connect() as conn:
        conn.execute("DELETE FROM llm_batch_calls")
    llm.batch_poll(batch_id)
    [row] = rows()
    assert (row["profile"], row["effort"], row["prompt_chars"]) == (None, None, None)
    assert row["input_tokens"] == 1000 and row["cost_usd"] > 0


def test_old_batches_are_forgotten(monkeypatch):
    FakeSdk().install(monkeypatch)
    old = _submit("translation_chapter")
    with connect() as conn:
        conn.execute("UPDATE llm_batch_calls SET created_at = '2026-01-01T00:00:00+00:00'")
    new = _submit("translation_chapter")
    assert batch_calls.recall(old) == {}
    assert set(batch_calls.recall(new)) == {"ch-1"}


def test_failing_records_never_break_a_call(monkeypatch):
    FakeSdk().install(monkeypatch)

    def broken(*args, **kwargs):
        raise RuntimeError("global.db is locked")

    monkeypatch.setattr(tracker, "record", broken)
    monkeypatch.setattr(batch_calls, "connect", broken)
    assert llm.complete(**ASK, **profiles.kwargs("chapter_summary")) == "ok"
    info = llm.batch_poll(_submit("translation_chapter"))
    assert info["results"]["ch-1"]["text"] == "ok"


# --- Every call site -------------------------------------------------------------------

CALLS = {"complete", "complete_json", "stream", "batch_request"}
# Shared arguments of a direct and a batch call; they end in `**profiles.kwargs(...)` themselves
SHARED_ARGUMENTS = {"call_args"}


def _name(func: ast.expr) -> str:
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")


def _is_claude_call(call: ast.Call, imported: set[str]) -> bool:
    if isinstance(call.func, ast.Attribute):
        owner = call.func.value
        return isinstance(owner, ast.Name) and owner.id == "llm" and call.func.attr in CALLS
    return _name(call.func) in imported


def _has_profile(node: ast.Call | ast.Dict) -> bool:
    if isinstance(node, ast.Dict):
        spread = [v for k, v in zip(node.keys, node.values, strict=True) if k is None]
    else:
        if any(k.arg == "profile" for k in node.keywords):
            return True
        spread = [k.value for k in node.keywords if k.arg is None]
    return any(
        isinstance(value, ast.Call)
        and (_name(value.func) in SHARED_ARGUMENTS or ast.unparse(value.func) == "profiles.kwargs")
        for value in spread
    )


def _call_sites() -> dict[str, bool]:
    """Every direct Claude call in `app/` outside of `app/llm/`: whether it names a profile."""
    root = Path(app.__file__).parent
    found = {}
    for path in root.rglob("*.py"):
        if path.is_relative_to(root / "llm"):
            continue
        tree = ast.parse(path.read_text("utf-8"))
        imported = {
            alias.asname or alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module == "app.llm.client"
            for alias in node.names
            if alias.name in CALLS
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _is_claude_call(node, imported):
                found[f"{path.relative_to(root).as_posix()}:{node.lineno}"] = _has_profile(node)
            if isinstance(node, ast.FunctionDef) and node.name in SHARED_ARGUMENTS:
                dicts = [n for n in ast.walk(node) if isinstance(n, ast.Dict)]
                found[f"{path.relative_to(root).as_posix()}:{node.name}"] = any(
                    _has_profile(d) for d in dicts
                )
    return found


def test_every_call_site_names_a_profile():
    """`complete_model` cannot be called without one; these can."""
    sites = _call_sites()
    assert len(sites) > 15, "the search does not find the calls any more"
    assert [site for site, named in sites.items() if not named] == []


# --- Requests -------------------------------------------------------------------------

WRITER = ANALYSIS = "claude-opus-5-5"
REVIEW = "claude-sonnet-5-5"
FAST = "claude-haiku-5-5"
CHECK = "claude-sonnet-5-6"
# Model and effort of every profile before M32 (None: the user picks the model). Declared they
# were the same, except that `autopilot_verify` was declared with REVIEW: it ran on FAST anyway,
# because the default of the autopilot setting said so.
BEFORE = {
    "appendix": (ANALYSIS, "low"),
    "approval_analysis": (REVIEW, "low"),
    "audiobook_lexicon": (ANALYSIS, "low"),
    "autofix_locate": (FAST, "low"),
    "autofix_propose": (WRITER, "medium"),
    "autofix_verify": (FAST, "low"),
    "autopilot_draft": (WRITER, "high"),
    "autopilot_passage": (WRITER, "medium"),
    "autopilot_review": (REVIEW, "medium"),
    "autopilot_verify": (FAST, "low"),
    "beta_personas": (ANALYSIS, "low"),
    "beta_reaction": (None, "medium"),
    "beta_recap": (None, "low"),
    "beta_report": (None, "medium"),
    "book_review": (ANALYSIS, "high"),
    "chapter_summary": (REVIEW, "low"),
    "clarify": (ANALYSIS, "medium"),
    "content_notes": (FAST, "low"),
    "craft": (ANALYSIS, "medium"),
    "draft": (WRITER, "high"),
    "entity_extraction": (REVIEW, "low"),
    "finetune_dataset": (WRITER, "low"),
    "learning": (ANALYSIS, "medium"),
    "marketing": (ANALYSIS, "medium"),
    "outline_derive": (ANALYSIS, "high"),
    "outline_generate": (ANALYSIS, "high"),
    "outline_tracking": (REVIEW, "low"),
    "passage_variant": (WRITER, "high"),
    "prefill": (ANALYSIS, "low"),
    "relations_book": (ANALYSIS, "medium"),
    "relations_chapter": (REVIEW, "low"),
    "scene_plan": (WRITER, "medium"),
    "script_review": (ANALYSIS, "medium"),
    "series_recap": (ANALYSIS, "low"),
    "story_recap": (REVIEW, "low"),
    "style_guideline": (ANALYSIS, "medium"),
    "timeline_check": (ANALYSIS, "medium"),
    "timeline_propose": (REVIEW, "low"),
    "timeline_script": (ANALYSIS, "medium"),
    "translation_book": (WRITER, "medium"),
    "translation_chapter": (WRITER, "medium"),
    "translation_glossary": (ANALYSIS, "low"),
    "voice_check": (REVIEW, "medium"),
    "voice_suggest": (ANALYSIS, "medium"),
}
# What M32 shipped differently after the quality comparison (docs/features/costs.md, "Results")
SWITCHED = {
    "craft": (CHECK, "medium"),
    "entity_extraction": (FAST, "medium"),
    "timeline_check": (CHECK, "medium"),
}
# Functions that came later (M34)
ADDED = {"import_consolidate": (REVIEW, "medium")}
DECLARED = BEFORE | SWITCHED | ADDED


def test_the_preset_best_quality_resolves_every_profile_as_before_m32(client, monkeypatch):
    def resolved(name, model):
        call = profiles.kwargs(name, None if model else "claude-picked")
        return call["model"] if model else None, call["effort"]

    assert client.put("/api/costs/ai-preset", json={"preset": "best"}).status_code == 200
    assert {n: resolved(n, m) for n, (m, _) in BEFORE.items()} == BEFORE
    assert set(profiles.all_profiles()) == set(BEFORE | ADDED)

    # By role, so that .env still counts
    monkeypatch.setattr(get_settings(), "bookforge_model_analysis", "claude-test-analysis")
    monkeypatch.setattr(get_settings(), "bookforge_model_review", "claude-test-review")
    assert profiles.model("craft") == profiles.model("timeline_check") == "claude-test-analysis"
    assert profiles.model("entity_extraction") == "claude-test-review"


def test_without_overrides_each_profile_sends_its_declared_model_and_effort_and_no_name(
    monkeypatch,
):
    """A change of a profile's model or effort has to be made here too. Around these two, the
    request is what `_request` builds from the call's own arguments."""
    sdk = FakeSdk(("{}", "end_turn")).install(monkeypatch)
    assert set(profiles.all_profiles()) == set(DECLARED)
    for name, (model, effort) in DECLARED.items():
        call = profiles.kwargs(name, None if model else "claude-picked")
        expected = {"model": model or "claude-picked", "effort": effort}
        sdk.requests.clear()
        llm.complete(**ASK, max_tokens=500, **call)
        llm.complete_json(**ASK, schema=SCHEMA, max_tokens=500, **call)
        list(llm.stream(**ASK, max_tokens=500, **call))
        text = _request(**ASK, max_tokens=500, **expected)
        structured = _request(**ASK, schema=SCHEMA, max_tokens=500, **expected)
        assert sdk.requests == [text, structured, text], name
        llm.batch_submit([llm.batch_request("a", **ASK, max_tokens=500, **call)])
        params = {k: v for k, v in text.items() if k not in ("betas", "fallbacks")}
        assert sdk.batches[-1] == [{"custom_id": "a", "params": params}], name
