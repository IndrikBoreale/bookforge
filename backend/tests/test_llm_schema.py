"""strict_schema (app/llm/schema.py) and the structured-output schemas built with it.

tests/data/llm_schemas.json holds the hand-written schema dicts as they were before the
migration to Pydantic models; every built schema must still be equal to its snapshot.
"""

import copy
import json
from pathlib import Path
from typing import Literal

import pytest
from pydantic import BaseModel, Field

from app.autofix import locate_fallback, locate_plan, propose, verify
from app.autopilot import review as autopilot
from app.beta_readers import personas, reading, report
from app.book import review as book
from app.craft import service as craft
from app.generation import pipeline
from app.learning import service as learning
from app.llm.schema import strict_schema
from app.marketing import service as marketing
from app.outline import generate, tracking
from app.prefill import service as prefill
from app.script_review.schema import ANALYSIS_SCHEMA
from app.timeline import script as timeline_script
from app.timeline import service as timeline
from app.translation import batch, glossary

SNAPSHOT = json.loads((Path(__file__).parent / "data" / "llm_schemas.json").read_text("utf-8"))


def _naming(schema: dict, ids: list[str]) -> dict:
    """The auto-fix schema as it was when it listed the passages of the finding. Since M32 it is
    the same for every finding, and `propose.known_passages` checks the IDs."""
    named = copy.deepcopy(schema)
    named["properties"]["edits"]["items"]["properties"]["passage_id"]["enum"] = ids
    return named


BUILT = {
    "autofix.locate_fallback": lambda: locate_fallback.PICK_SCHEMA,
    "autofix.locate_plan": lambda: locate_plan.PICK_SCHEMA,
    "autofix.propose[p1,p2]": lambda: _naming(propose.SCHEMA, ["p1", "p2"]),
    "autofix.verify": lambda: verify.SCHEMA,
    "autopilot.review": lambda: autopilot.REVIEW_SCHEMA,
    "autopilot.verify": lambda: autopilot.VERIFY_SCHEMA,
    "beta_readers.personas": lambda: personas.SCHEMA,
    "beta_readers.reading": lambda: reading.REACTION_SCHEMA,
    "beta_readers.report": lambda: report.SCHEMA,
    "book.review": lambda: book.REVIEW_SCHEMA,
    "craft.review": lambda: craft.REVIEW_SCHEMA,
    "generation.entities": lambda: pipeline.ENTITY_SCHEMA,
    "learning.rules": lambda: learning.LEARN_SCHEMA,
    "marketing[all]": lambda: marketing.answer_schema(list(marketing.FIELD_TYPES)),
    "marketing[keywords,excerpt]": lambda: marketing.answer_schema(["keywords", "excerpt"]),
    "outline.outline": lambda: generate.OUTLINE_SCHEMA,
    "outline.plan": lambda: generate.PLAN_SCHEMA,
    "outline.tracking": lambda: tracking.TRACK_SCHEMA,
    "prefill": lambda: prefill.SCHEMA,
    "script_review.analysis": lambda: ANALYSIS_SCHEMA,
    "timeline.script": lambda: timeline_script.SCHEMA,
    "timeline.propose": lambda: timeline.PROPOSE_SCHEMA,
    "timeline.check": lambda: timeline.CHECK_SCHEMA,
    "translation.chapter": lambda: batch.CHAPTER_SCHEMA,
    "translation.book": lambda: batch.BOOK_SCHEMA,
    "translation.glossary": lambda: glossary.GLOSSARY_SCHEMA,
}


def _normalized(node):
    """Comparable form: `required` as a set, property order kept (Claude writes the answer
    in that order), any other key order ignored."""
    if isinstance(node, list):
        return [_normalized(v) for v in node]
    if not isinstance(node, dict):
        return node
    out = {k: sorted(v) if k == "required" else _normalized(v) for k, v in node.items()}
    if "properties" in node:
        out["properties"] = [(name, _normalized(sub)) for name, sub in node["properties"].items()]
    return out


def test_every_snapshot_is_covered():
    assert set(BUILT) == set(SNAPSHOT)


@pytest.mark.parametrize("name", sorted(SNAPSHOT))
def test_built_schema_equals_snapshot(name):
    assert _normalized(BUILT[name]()) == _normalized(SNAPSHOT[name])


_NOTE = "Kept: a field description is meant for Claude."


class _Inner(BaseModel):
    """Docstrings are not part of the schema."""

    value: int = 0


class _Outer(BaseModel):
    """Answer."""

    kind: Literal["a", "b"]
    only: Literal["x"]
    maybe: int | None = None
    note: str = Field(default="", description=_NOTE)
    inner: _Inner
    items: list[_Inner]


def test_strict_schema_shape():
    assert strict_schema(_Outer) == {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": ["a", "b"]},
            "only": {"type": "string", "enum": ["x"]},
            "maybe": {"type": ["integer", "null"]},
            "note": {
                "type": "string",
                "description": _NOTE,
            },
            "inner": {
                "type": "object",
                "properties": {"value": {"type": "integer"}},
                "required": ["value"],
                "additionalProperties": False,
            },
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"value": {"type": "integer"}},
                    "required": ["value"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["kind", "only", "maybe", "note", "inner", "items"],
        "additionalProperties": False,
    }
