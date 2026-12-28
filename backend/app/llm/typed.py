"""Typed Claude calls: the answer comes back as a Pydantic model instead of a raw dict.

`complete_model` builds the strict schema from the model, applies the call profile and
books the call to the profile's action; `batch_result` reads one Batch API outcome the same
way. Validation is lenient like the hand-written parsers it replaces: list items that do not
fit are dropped (`valid_items` semantics, also in nested models), a missing or wrong list is
empty and a missing text is "". Anything else that does not fit raises `llm.invalid_json`; a
direct call first asks once more, on the next stronger model (`llm.complete_json`).
"""

import json
import types
from contextlib import AbstractContextManager
from typing import Any, Union, get_args, get_origin, overload

from pydantic import BaseModel, TypeAdapter, ValidationError

from app.costs import tracker
from app.errors import AppError
from app.llm import client as llm
from app.llm import profiles
from app.llm.schema import strict_schema


def _list_item(annotation: Any) -> Any:
    """The item type of a `list[X]` annotation, else None."""
    return get_args(annotation)[0] if get_origin(annotation) is list else None


def _model_of(annotation: Any) -> type[BaseModel] | None:
    """The model of a `Model` or `Model | None` annotation, else None."""
    if get_origin(annotation) in (Union, types.UnionType):
        options = [a for a in get_args(annotation) if a is not type(None)]
        annotation = options[0] if len(options) == 1 else None
    return (
        annotation if isinstance(annotation, type) and issubclass(annotation, BaseModel) else None
    )


def _fits(value: Any, item: Any) -> Any:
    """`value` as `item` (a model leniently), or raises ValueError."""
    model = _model_of(item)
    if model is not None:
        return lenient(value, model)
    return TypeAdapter(item).validate_python(value)


def _clean(raw: dict, model: type[BaseModel]) -> dict:
    data = dict(raw)
    for name, field in model.model_fields.items():
        value = data.get(name)
        item = _list_item(field.annotation)
        if item is not None:
            items = value if isinstance(value, list) else []
            kept = []
            for entry in items:
                try:
                    kept.append(_fits(entry, item))
                except ValueError:
                    continue
            data[name] = kept
        elif name not in data and field.is_required() and field.annotation is str:
            data[name] = ""
        elif isinstance(value, dict) and (sub := _model_of(field.annotation)) is not None:
            data[name] = _clean(value, sub)
    return data


def lenient[M: BaseModel](raw: Any, model: type[M]) -> M:
    """`raw` (a JSON object) as `model`, cleaned as described in the module docstring.
    Raises ValueError (pydantic's ValidationError) if it still does not fit."""
    if not isinstance(raw, dict):
        raise ValueError(f"expected an object for {model.__name__}")
    return model.model_validate(_clean(raw, model))


def parse[M: BaseModel](raw: Any, model: type[M]) -> M:
    """`lenient`, raising `llm.invalid_json` instead of ValueError."""
    try:
        return lenient(raw, model)
    except (ValueError, ValidationError):
        raise AppError(502, "llm.invalid_json") from None


def booked(profile: str, action: str | None) -> AbstractContextManager[object]:
    """Books a call to `action`, else to the request's action, else to `profile`."""
    current = tracker.current().action
    return tracker.usage_context(action=action or (current if current != "other" else profile))


def complete_model[M: BaseModel](
    model: type[M],
    /,
    *,
    profile: str,
    system: Any,
    prompt: str,
    schema: dict | None = None,
    action: str | None = None,
    **kwargs: Any,
) -> M:
    """Claude's structured answer as `model`.

    `schema` defaults to `strict_schema(model)`; pass it when the answer model is stricter
    than what the API should enforce (e.g. length limits). The call is booked to `action`,
    else to the request's action, else (no action set, e.g. a background task) to `profile`.
    `model=` is a model the user picked instead of the profile's. Other keyword arguments
    (`prefix`, `max_tokens`, ...) go to `llm.complete_json`."""
    with booked(profile, action):
        return llm.complete_json(
            system=system,
            prompt=prompt,
            schema=schema or strict_schema(model),
            read=lambda raw: parse(raw, model),
            **profiles.kwargs(profile, kwargs.pop("model", None)),
            **kwargs,
        )


@overload
def batch_result(outcome: dict | None, model: None = None) -> str: ...
@overload
def batch_result(outcome: dict | None, model: type[dict]) -> dict: ...
@overload
def batch_result[M: BaseModel](outcome: dict | None, model: type[M]) -> M: ...
def batch_result(outcome, model=None):
    """One result of `llm.batch_poll` (`{"ok", "text"}` or `{"ok": False, "error"}`).

    A failed or missing outcome raises its error code with its `params`, if any
    (`batch.missing` if there is no code). Without a
    model the stripped text is returned (`llm.empty` if there is none); with `dict` the JSON
    object; with a model the answer parsed like `complete_model` (`llm.invalid_json`)."""
    if not outcome or not outcome.get("ok"):
        outcome = outcome or {}
        code = outcome.get("error") or "batch.missing"
        raise AppError(502, code, **outcome.get("params", {}))
    text = str(outcome.get("text") or "")
    if model is None:
        if not text.strip():
            raise AppError(502, "llm.empty")
        return text.strip()
    try:
        raw = json.loads(text)
    except ValueError:
        raise AppError(502, "llm.invalid_json") from None
    if model is dict:
        if not isinstance(raw, dict):
            raise AppError(502, "llm.invalid_json")
        return raw
    return parse(raw, model)
