"""JSON answers without an API schema: could the app use them without asking a second time?"""

import json
from typing import Any

from pydantic import BaseModel

from app.llm import described
from app.llm.typed import lenient


def problem(
    text: str, model: type[BaseModel], schema: dict[str, Any], needed: str | None = None
) -> str:
    """Why the answer is no use, or "" if it is valid: the app's own check, and at least one
    entry in the list `needed`, for a call the app cannot do without one."""
    if why := described.problem(text, schema):
        return why
    read = lenient(json.loads(described.unfenced(text)), model)
    return f"no {needed}" if needed and not getattr(read, needed) else ""


def is_fenced(text: str) -> bool:
    return described.unfenced(text) != text
