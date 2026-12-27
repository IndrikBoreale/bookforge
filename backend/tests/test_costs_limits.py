"""`app/costs/limits.py` against the call sites, read with `ast`."""

import ast
import importlib
import inspect
from pathlib import Path

from app.costs import limits
from app.llm import client, profiles

APP = Path(__file__).parents[1] / "app"
# The limit a call has that names none
DEFAULTS = {
    name: inspect.signature(getattr(client, name)).parameters["max_tokens"].default
    for name in ("complete", "complete_json", "stream", "batch_request")
}
DEFAULTS["complete_model"] = DEFAULTS["complete_json"]
# Calls whose profile is a variable here
INDIRECT = {
    "autofix/queue.py": ("autofix_propose",),
    "generation/passage.py": ("autopilot_passage", "rewrite_passage"),
}


def _name(node) -> str:
    return getattr(node, "attr", getattr(node, "id", ""))


def _profile(call: ast.Call) -> str | None:
    for kw in call.keywords:
        value = kw.value
        if kw.arg == "profile" and isinstance(value, ast.Constant):
            return value.value
        if kw.arg is None and isinstance(value, ast.Call) and _name(value.func) == "kwargs":
            first = value.args[0]
            return first.value if isinstance(first, ast.Constant) else None
    return None


def _number(node, module) -> int:
    return node.value if isinstance(node, ast.Constant) else getattr(module, _name(node))


def _found() -> dict[str, int]:
    found: dict[str, list[int]] = {}
    for path in sorted(APP.rglob("*.py")):
        file = path.relative_to(APP).as_posix()
        if file.startswith("llm/"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        nodes = list(ast.walk(tree))
        calls = [n for n in nodes if isinstance(n, ast.Call)]
        module = importlib.import_module("app." + file.removesuffix(".py").replace("/", "."))
        # Requests handed to the Batch API as dicts (book/review_batch.py)
        in_dicts = [
            _number(value, module)
            for node in nodes
            if isinstance(node, ast.Dict)
            for key, value in zip(node.keys, node.values, strict=True)
            if isinstance(key, ast.Constant)
            and key.value == "max_tokens"
            # review_batch itself only hands the number through
            and file != "book/review_batch.py"
        ]
        for call in calls:
            profile = _profile(call)
            given = next((k.value for k in call.keywords if k.arg == "max_tokens"), None)
            name = _name(call.func)
            # `**request`: the number may come from a dict
            spread = any(k.arg is None and isinstance(k.value, ast.Name) for k in call.keywords)
            if profile and name in DEFAULTS:
                if given is not None:
                    values = [_number(given, module)]
                else:
                    values = (in_dicts if spread else []) or [DEFAULTS[name]]
                found.setdefault(profile, []).extend(values)
            elif profile and name == "answers":
                found.setdefault(profile, []).extend(in_dicts)
            elif name in DEFAULTS and file in INDIRECT and given is not None:
                for indirect in INDIRECT[file]:
                    found.setdefault(indirect, []).append(_number(given, module))
    return {name: min(values) for name, values in found.items() if values}


def test_the_table_matches_the_call_sites():
    declared = {name: limits.limit(name) for name in profiles.all_profiles()}

    assert _found() == declared
