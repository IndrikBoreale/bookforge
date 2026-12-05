"""Shared helper for fake Claudes: calls as single texts."""

from app.llm.blocks import system_text


def flat(kwargs: dict) -> dict:
    """A recorded call with the system blocks as one text and a cached prefix put in front
    of the prompt, as Claude reads them. The prefix stays available under `prefix`."""
    out = {**kwargs, "system": system_text(kwargs["system"])}
    if kwargs.get("prefix"):
        out["prompt"] = f"{kwargs['prefix']}\n\n{kwargs['prompt']}"
    return out
