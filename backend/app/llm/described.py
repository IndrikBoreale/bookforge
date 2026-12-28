"""Structured answers without an API schema (M32).

A schema (`output_config.format`) is part of what the prompt cache compares, so a call with one
never reads the book block a draft wrote. `complete_described` puts the schema into the prompt
instead and checks the answer here. An invalid one is asked for once more, with the schema
enforced by the API: from the next stronger model as elsewhere, or from the same if there is none.
"""

import json
import logging
from typing import Any

from pydantic import BaseModel

from app.errors import AppError
from app.llm import client as llm
from app.llm import profiles
from app.llm.schema import mismatch, strict_schema
from app.llm.typed import booked, complete_model, parse
from app.prompts import load_prompts

log = logging.getLogger(__name__)
T = load_prompts("structured")
_FENCE = "```"


def unfenced(text: str) -> str:
    """The text without a code block around it."""
    block = text.strip()
    if len(block) < 2 * len(_FENCE) or not (block.startswith(_FENCE) and block.endswith(_FENCE)):
        return text
    return block[len(_FENCE) : -len(_FENCE)].removeprefix("json").strip()


def problem(text: str, schema: dict[str, Any]) -> str:
    """Why the answer is invalid, or "": judged by what the API would have enforced. So nothing
    that is missing gets filled in silently, as `lenient` would do below the top level."""
    try:
        raw = json.loads(unfenced(text))
    except ValueError:
        return "no JSON"
    return mismatch(raw, schema)


def read[M: BaseModel](text: str, model: type[M], schema: dict[str, Any]) -> M:
    """The answer as `model`, or `llm.invalid_json`. A valid one is read like one with an API
    schema: an item beyond the limits of `model` is dropped."""
    if why := problem(text, schema):
        log.info("The answer does not fit its schema: %s", why)
        raise AppError(502, "llm.invalid_json")
    return parse(json.loads(unfenced(text)), model)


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
        return read(text, model, schema)
    except AppError as exc:
        # A refused or cut answer would only be refused or cut again
        if exc.detail["code"] not in ("llm.invalid_json", "llm.empty"):
            raise
    log.warning("Invalid answer for %s without an API schema, asking again with it", profile)
    tried = profiles.model(profile)
    return complete_model(
        model,
        profile=profile,
        system=book,  # As one text: nobody else reads this entry, so no one-hour write
        prompt=prompt,
        schema=schema,
        action=action,
        model=profiles.stronger_model(profile, tried) or tried,
        second_try=False,
        **kwargs,
    )
