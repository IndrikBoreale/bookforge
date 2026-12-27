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


_TYPES: dict[str, type | tuple[type, ...]] = {
    "object": dict,
    "array": list,
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "null": type(None),
}


def _is(value: Any, kind: str) -> bool:
    if isinstance(value, bool):  # Python counts it as a number
        return kind == "boolean"
    return isinstance(value, _TYPES[kind])


def mismatch(value: Any, schema: dict[str, Any], path: str = "$") -> str:
    """Where `value` breaks what the API enforces of a strict schema, or "" if it fits: types,
    enums, missing keys, at every depth. Like the API it does not look at lengths and limits.
    A key too many is let through: it is ignored, and nothing that was asked for is lost."""
    if "anyOf" in schema:
        found = [mismatch(value, option, path) for option in schema["anyOf"]]
        return "" if "" in found else found[0]
    kinds = schema.get("type", [])
    kinds = [kinds] if isinstance(kinds, str) else kinds
    if kinds and not any(_is(value, kind) for kind in kinds):
        return f"{path} is not {' or '.join(kinds)}"
    if "enum" in schema and value not in schema["enum"]:
        return f"{path} is none of the allowed values"
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                return f"{path}.{key} is missing"
        parts = [(value[k], sub, f"{path}.{k}") for k, sub in properties.items() if k in value]
    elif isinstance(value, list):
        parts = [(v, schema.get("items", {}), f"{path}[{i}]") for i, v in enumerate(value)]
    else:
        return ""
    return next((why for part in parts if (why := mismatch(*part))), "")
