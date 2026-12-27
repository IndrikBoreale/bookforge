"""Structured answers without an API schema (M32).

A schema (`output_config.format`) is part of what the prompt cache compares, so a call with one
never reads the book block a draft wrote. `complete_described` puts the schema into the prompt
instead and checks the answer here. An answer that is no use is asked for once more, on the same
model, with the schema enforced by the API.
"""

import json
import logging
import re
from typing import Any

from pydantic import BaseModel

from app.errors import AppError
from app.llm import client as llm
from app.llm import profiles
from app.llm.schema import strict_schema
from app.llm.typed import booked, complete_model, lenient
from app.prompts import load_prompts

log = logging.getLogger(__name__)
T = load_prompts("structured")
_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


def unfenced(text: str) -> str:
    """The text without a code block around it."""
    fenced = _FENCE.match(text.strip())
    return fenced[1] if fenced else text


def read[M: BaseModel](text: str, model: type[M]) -> M:
    """The answer as `model`, or `llm.invalid_json`. Read with `lenient`; but where that would
    take a missing list for an empty one or drop an item, the answer is invalid: here nobody
    has enforced the keys, and a dropped scene would leave a hole in the plan."""
    try:
        raw = json.loads(unfenced(text))
        answer = lenient(raw, model)
    except ValueError:
        raise AppError(502, "llm.invalid_json") from None
    for name in model.model_fields:
        value = getattr(answer, name)
        if isinstance(value, list) and (
            not isinstance(raw.get(name), list) or len(value) != len(raw[name])
        ):
            raise AppError(502, "llm.invalid_json")
    return answer


def complete_described[M: BaseModel](
    model: type[M],
    /,
    *,
    profile: str,
    book: str,
    prompt: str,
    language: str,
    schema: dict | None = None,
    action: str | None = None,
    **kwargs: Any,
) -> M:
    """Like `typed.complete_model`, without the API schema. `book` is the stable book block, the
    only part with a cache marker: what follows it is new in every such call."""
    schema = schema or strict_schema(model)
    description = T[language]["json_only"].format(schema=json.dumps(schema, ensure_ascii=False))
    try:
        with booked(profile, action):
            text = llm.complete(
                system=[book],
                prompt=f"{prompt}\n\n{description}",
                **profiles.kwargs(profile),
                **kwargs,
            )
        return read(text, model)
    except AppError as exc:
        # A refused or cut answer would only be refused or cut again
        if exc.detail["code"] not in ("llm.invalid_json", "llm.empty"):
            raise
    log.warning("Invalid answer for %s without an API schema, asking again with it", profile)
    return complete_model(
        model,
        profile=profile,
        system=book,  # As one text: nobody else reads this entry, so no one-hour write
        prompt=prompt,
        schema=schema,
        action=action,
        second_try=False,
        **kwargs,
    )
