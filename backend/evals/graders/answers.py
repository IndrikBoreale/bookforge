"""JSON answers without an API schema: does the app's own reader get everything out of them?"""

import json
import re

from pydantic import BaseModel

from app.llm.typed import lenient

_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


def problem(text: str, model: type[BaseModel], field: str) -> str:
    """Why the answer is no use, or "" if it is valid. `lenient` drops list items that do not
    fit and reads a missing list as empty, so both are checked here: an answer that lost
    something or has nothing in `field` is not valid."""
    fenced = _FENCE.match(text.strip())
    try:
        raw = json.loads(fenced[1] if fenced else text)
    except ValueError:
        return "no JSON"
    try:
        read = lenient(raw, model)
    except ValueError:
        return "does not fit the answer model"
    items = raw.get(field)
    if not isinstance(items, list) or not items:
        return f"no {field}"
    lost = len(items) - len(getattr(read, field))
    return f"{lost} of {len(items)} {field} do not fit" if lost else ""


def is_fenced(text: str) -> bool:
    return _FENCE.match(text.strip()) is not None
