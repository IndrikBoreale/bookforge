"""Offline fake of Claude for the running app (`BOOKFORGE_FAKE_LLM=true`).

Every flow that calls Claude can then be clicked through without an API key, e.g. by the
end-to-end tests: a call with a JSON schema (sent to the API or described in the prompt) gets
minimal valid JSON built from that schema, a prose call and the writing stream get German
placeholder prose with `* * *` scene breaks, and the Batch API finishes at once. Each call books
plausible token counts, so the cost views fill as with real calls. The answers are deterministic
and say nothing about quality.
"""

import hashlib
import json
import logging
import re
import time
from collections.abc import Iterator, Sequence
from itertools import count
from typing import Any

import numpy as np

from app.llm import client
from app.llm.blocks import System, system_text
from app.llm.reading import current_cancel
from app.llm.usage import ABORTED
from app.prompts import load_prompts

log = logging.getLogger(__name__)

# German placeholders by field name; any other string field gets "Platzhalter".
NAMES = ["Mara Lindqvist", "Jonas Brekke", "Skarvik"]
LABELS = {
    "title": "Platzhaltertitel",
    "name": None,  # from NAMES
    "summary": "Kurze Zusammenfassung als Platzhalter.",
    "description": "Beschreibung als Platzhalter.",
    "text": "Platzhaltertext ohne echten Inhalt.",
    "pov": "Mara",
    "place": "Leuchtturm",
    "time": "Abend",
    "language": "de",
    "passage_id": "p1",  # Auto-fix numbers the passages of a finding from p1
}

SENTENCES = [
    "Der Wind trug den Geruch von Salz und Tang über die Klippen.",
    "Mara Lindqvist stieg die Wendeltreppe hinauf und zählte die Stufen.",
    "Unten im Hafen von Skarvik schaukelten die Boote im letzten Licht.",
    "„Kommst du?“, rief Jonas Brekke, doch seine Stimme verlor sich im Sturm.",
    "Sie legte die Hand auf das kalte Glas der Lampe und wartete.",
    "Irgendwo jenseits des Nebels antwortete ein Horn, tief und fremd.",
]
SCENE_BREAK = "* * *"
# In the author's feedback: the stream takes a few seconds, so a test can act while Claude writes.
SLOW_MARK = "[langsam]"
# In the author's text, notes or feedback: every call that reads them is silent for a while before
# it answers, as Claude is while it thinks. So a test can reload the page or cancel meanwhile.
THINK_MARK = "[denkt nach]"
THINK_SECONDS = 6.0
# Fields that quote the text Claude was given. The fake fills them with a sentence of its own
# prose that occurs in the prompt, so reviews quote real passages that auto-fix can locate.
QUOTE_FIELDS = ("quote", "stop_quote")
# What stands before the schema in a prompt that describes it (llm/described.py)
SCHEMA_INTROS = [
    t["json_only"].partition("{schema}")[0] for t in load_prompts("structured").values()
]


def _label(key: str, index: int) -> str:
    if key in ("name", "names", "character", "characters", "aliases"):
        return NAMES[index % len(NAMES)]
    if key == "term":  # One word of a name (pronunciation)
        return NAMES[index % len(NAMES)].split()[0]
    if key in ("a", "b"):  # The two characters of a relationship
        return NAMES[(index + (key == "b")) % len(NAMES)]
    label = LABELS.get(key) or "Platzhalter"
    return f"{label} {index + 1}" if key == "title" else label


def _numbered(text: str, index: int, limit: int | None) -> str:
    if index == 0:
        return text
    suffix = f" {index + 1}"
    return (text[: limit - len(suffix)] if limit else text) + suffix


def quotable(*texts: str | None) -> list[str]:
    """The sentences of the fake's prose that occur in the given prompt texts, in order."""
    joined = "\n".join(t for t in texts if t)
    return [s for s in SENTENCES if s in joined]


def from_schema(
    schema: dict[str, Any],
    key: str = "",
    index: int = 0,
    depth: int = 0,
    quotes: Sequence[str] = (),
) -> Any:
    """Minimal valid value for a strict structured-output schema (see llm/schema.py):
    the first enum value, the first non-null type, 1 to 3 array items, all object keys,
    lengths and numbers within their limits. Strings are never empty. A QUOTE_FIELDS
    string takes one of `quotes` (sentences of the prompt, see `quotable`) if there are any."""
    if "enum" in schema:
        return schema["enum"][0]
    if "anyOf" in schema:
        options = [s for s in schema["anyOf"] if s.get("type") != "null"] or schema["anyOf"]
        return from_schema(options[0], key, index, depth, quotes)
    kind = schema.get("type", "string")
    if isinstance(kind, list):
        kind = next((k for k in kind if k != "null"), "null")
    if kind == "object":
        props = schema.get("properties", {})
        return {
            name: from_schema(sub, name, index, depth + 1, quotes) for name, sub in props.items()
        }
    if kind == "array":
        items = max(1, 3 - depth // 2)  # 3 at the top, fewer further down
        items = min(max(items, schema.get("minItems", 0)), schema.get("maxItems", items))
        sub = schema.get("items", {})
        values = [from_schema(sub, key, i, depth + 1, quotes) for i in range(items)]
        if sub.get("type") == "string" and "enum" not in sub:
            # Distinct strings, so lists that drop duplicates (answer options) keep every item.
            values = [_numbered(v, i, sub.get("maxLength")) for i, v in enumerate(values)]
        return values
    if kind in ("integer", "number"):
        value = index + 1
        value = min(max(value, schema.get("minimum", value)), schema.get("maximum", value))
        return value if kind == "integer" else float(value)
    if kind == "boolean":
        return False
    if kind == "null":
        return None
    text = quotes[index % len(quotes)] if quotes and key in QUOTE_FIELDS else _label(key, index)
    return text[: schema["maxLength"]] if "maxLength" in schema else text


def prose(scenes: int = 3, paragraphs: int = 3) -> str:
    """German placeholder text in `scenes` scenes separated by `* * *`."""
    blocks = []
    for scene in range(scenes):
        paras = []
        for p in range(paragraphs):
            start = (scene * paragraphs + p) % len(SENTENCES)
            paras.append(" ".join(SENTENCES[(start + i) % len(SENTENCES)] for i in range(3)))
        blocks.append("\n\n".join(paras))
    return f"\n\n{SCENE_BREAK}\n\n".join(blocks)


def _tokens(*texts: str | None) -> int:
    return max(1, sum(len(t or "") for t in texts) // 4)


def _usage(system: System, prompt: str, prefix: str | None, answer: str) -> dict[str, int]:
    return {
        "input_tokens": _tokens(prompt),
        "output_tokens": _tokens(answer),
        "cache_read_input_tokens": _tokens(system_text(system), prefix),
        "cache_creation_input_tokens": 0,
    }


def _described_schema(prompt: str) -> dict | None:
    """The schema at the end of a prompt that describes it instead of sending it to the API."""
    for intro in SCHEMA_INTROS:
        _, found, schema = prompt.rpartition(intro)
        if found:
            return json.loads(schema)
    return None


def _answer(schema: dict | None, *texts: str | None) -> str:
    """JSON for a schema (quotes taken from `texts`, the prompt), else placeholder prose."""
    if not schema:
        return prose()
    return json.dumps(from_schema(schema, quotes=quotable(*texts)), ensure_ascii=False)


def _think(*texts: str | None) -> bool:
    """True if the call was cancelled meanwhile."""
    marked = any(THINK_MARK in (text or "") for text in texts)
    return marked and current_cancel().wait(THINK_SECONDS)


def fake_llm(
    *,
    system: System,
    prompt: str,
    model: str,
    max_tokens: int,
    effort: str,
    schema: dict | None = None,
    prefix: str | None = None,
) -> str:
    _think(prefix, prompt)
    text = _answer(schema or _described_schema(prompt), prefix, prompt)
    client.report_usage(model, _usage(system, prompt, prefix, text), stop_reason="end_turn")
    return text


def fake_stream_llm(
    *,
    system: System,
    prompt: str,
    model: str,
    max_tokens: int,
    effort: str,
    prefix: str | None = None,
) -> Iterator[str]:
    text = prose()
    pause = 0.1 if SLOW_MARK in prompt else 0.0
    sent = 0
    stop_reason = ABORTED
    try:
        if _think(prefix, prompt):
            return
        for i in range(0, len(text), 40):
            piece = text[i : i + 40]
            sent += len(piece)
            yield piece
            time.sleep(pause)
        stop_reason = "end_turn"
    finally:
        # Also books an aborted stream, with the text sent so far.
        usage = _usage(system, prompt, prefix, text[:sent])
        client.report_usage(model, usage, stop_reason=stop_reason)


_batches: dict[str, list[dict[str, Any]]] = {}
_batch_ids = count(1)


def fake_batch_submit(requests: list[dict[str, Any]]) -> str:
    batch_id = f"fake-batch-{next(_batch_ids)}"
    _batches[batch_id] = requests
    return batch_id


def fake_batch_poll(batch_id: str) -> dict[str, Any]:
    """Every batch has ended on the first poll; usage travels along as with the real API."""
    results = {}
    for request in _batches.get(batch_id, []):
        params = request["params"]
        schema = params.get("output_config", {}).get("format", {}).get("schema")
        system = "".join(block["text"] for block in params["system"])
        content = params["messages"][0]["content"]
        prompt = content if isinstance(content, str) else "".join(b["text"] for b in content)
        text = _answer(schema, prompt)
        results[request["custom_id"]] = {
            "ok": True,
            "text": text,
            "model": params["model"],
            "usage": _usage(system, prompt, None, text),
            "stop_reason": "end_turn",
        }
    done = len(results)
    return {
        "status": "ended",
        "counts": {"processing": 0, "succeeded": done, "errored": 0},
        "results": results,
        "duration_ms": 0,
    }


def fake_embedder(texts: Sequence[str]) -> np.ndarray:
    """Deterministic bag-of-words vectors instead of the local embedding model, which would
    otherwise be downloaded into every fresh data folder."""
    vectors = np.zeros((len(texts), 256), dtype=np.float32)
    for row, text in enumerate(texts):
        for word in re.findall(r"\w+", text.lower()):
            vectors[row, int(hashlib.md5(word.encode()).hexdigest(), 16) % 256] += 1
    return vectors


def install() -> None:
    """Replace every Claude entry point of llm/client.py, and the embedding model, with fakes."""
    from app.style import passages

    client.set_llm(fake_llm)
    client.set_stream_llm(fake_stream_llm)
    client.set_batch(fake_batch_submit, fake_batch_poll)
    passages.set_embedder(fake_embedder)
    log.warning(
        "BOOKFORGE_FAKE_LLM is on: Claude is replaced by an offline fake. "
        "All generated text is placeholder text; no API calls are made."
    )
