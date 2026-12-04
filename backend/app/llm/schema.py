"""JSON schemas for structured Claude outputs (`llm.complete_json`), built from Pydantic models.

The API enforces the schema in strict mode: every object lists all its properties as required
and allows no others. `strict_schema` turns `model_json_schema()` into that form, so a
feature describes its answer as a model instead of a hand-written dict.
"""

from typing import Any

from pydantic import BaseModel

# Annotations Pydantic adds that the answer schema does not need.
_ANNOTATIONS = frozenset({"title", "default", "examples"})
_SUBSCHEMA_LISTS = ("anyOf", "allOf", "oneOf", "prefixItems")


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """The strict structured-output schema of `model`.

    Nested models are inlined (no `$defs`/`$ref`), every object gets `required` with all its
    properties and `additionalProperties: false`, `title`/`default` and model docstrings are
    dropped, a `const` becomes a one-value `enum`, and `X | None` becomes `{"type": [X, "null"]}`.
    A field with a default is still required: the answer must contain every key.
    """
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})
    schema.pop("description", None)  # the model's docstring
    return _strict(schema, defs)


def _strict(node: dict[str, Any], defs: dict[str, Any]) -> dict[str, Any]:
    ref = node.get("$ref")
    if ref is not None:
        target = {k: v for k, v in defs[ref.removeprefix("#/$defs/")].items() if k != "description"}
        node = {**target, **{k: v for k, v in node.items() if k != "$ref"}}
    out: dict[str, Any] = {}
    for key, value in node.items():
        if key in _ANNOTATIONS:
            continue
        if key == "properties":
            out[key] = {name: _strict(sub, defs) for name, sub in value.items()}
        elif key in ("items", "additionalProperties") and isinstance(value, dict):
            out[key] = _strict(value, defs)
        elif key in _SUBSCHEMA_LISTS:
            out[key] = [_strict(sub, defs) for sub in value]
        else:
            out[key] = value
    if "const" in out:
        out["enum"] = [out.pop("const")]
    variants = out.get("anyOf")
    if variants and all(set(v) == {"type"} and isinstance(v["type"], str) for v in variants):
        del out["anyOf"]
        out["type"] = [v["type"] for v in variants]
    if out.get("type") == "object" and "properties" in out:
        out["required"] = list(out["properties"])
        out["additionalProperties"] = False
    return out
