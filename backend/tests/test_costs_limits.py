"""`app/costs/limits.py` against the call sites, read with `ast`."""

import ast
import importlib
import inspect
from pathlib import Path

import pytest

from app.book import review_batch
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
    "autofix/propose.py": ("autofix_propose",),
    "autofix/queue.py": ("autofix_propose",),
    # Only hands on what its callers give; they are read at their `answers` calls
    "book/review_batch.py": (),
    # Only hands on what its callers give; they are read at their `plan_call.ask` calls
    "generation/plan_call.py": (),
    "generation/passage.py": ("autopilot_passage",),
}


def _name(node) -> str:
    return getattr(node, "attr", getattr(node, "id", ""))


def _profile(call: ast.Call) -> str | None:
    named = any(kw.arg == "profile" for kw in call.keywords)
    if _name(call.func) == "answers" and not named:
        return inspect.signature(review_batch.answers).parameters["profile"].default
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


def _plans(func: ast.expr) -> bool:
    """`plan_call.ask`, which goes on to `complete_model`."""
    return isinstance(func, ast.Attribute) and (_name(func.value), func.attr) == (
        "plan_call",
        "ask",
    )


def _is_claude_call(call: ast.Call) -> bool:
    """`llm.<function>`, `complete_model`, `plan_call.ask` or a Batch API run of
    `review_batch.answers`."""
    func = call.func
    if _plans(func):
        return True
    if isinstance(func, ast.Name):
        return func.id == "complete_model"
    receiver = _name(func.value) if isinstance(func, ast.Attribute) else ""
    return (receiver == "llm" and func.attr in DEFAULTS) or (
        receiver == "review_batch" and func.attr == "answers"
    )


def _unresolved(file: str, tree: ast.AST) -> list[str]:
    """Claude calls whose profile cannot be read, so the table is not held against them."""
    if file in INDIRECT:
        return []
    return [
        f"{file}:{node.lineno}"
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _is_claude_call(node) and _profile(node) is None
    ]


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
            name = "complete_model" if _plans(call.func) else _name(call.func)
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
            elif name in DEFAULTS and file in INDIRECT:
                value = DEFAULTS[name] if given is None else _number(given, module)
                for indirect in INDIRECT[file]:
                    found.setdefault(indirect, []).append(value)
    return {name: min(values) for name, values in found.items() if values}


@pytest.mark.parametrize(
    "source",
    [
        "llm.complete(system=s, **profiles.kwargs(p))",
        "args = profiles.kwargs('draft')\nllm.stream(system=s, **args)",
        "complete_model(Answer, profile=p, system=s)",
        "review_batch.answers(slug, requests, profile=p)",
        "plan_call.ask(Answer, project, 1, profile=p, prompt=s)",
    ],
)
def test_a_call_with_an_unreadable_profile_is_found(source):
    assert _unresolved("feature/service.py", ast.parse(source))


def test_every_claude_call_names_its_profile():
    found = []
    for path in sorted(APP.rglob("*.py")):
        file = path.relative_to(APP).as_posix()
        if not file.startswith("llm/"):
            found += _unresolved(file, ast.parse(path.read_text(encoding="utf-8")))

    assert found == []


def test_the_table_matches_the_call_sites():
    declared = {name: limits.limit(name) for name in profiles.all_profiles()}

    assert _found() == declared


def test_every_ceiling_carries_the_shipped_effort():
    tight = {
        name: (declared.effort, limits.limit(name))
        for name, declared in profiles.all_profiles().items()
        if limits.limit(name) < limits.NEEDED.get(declared.effort, 0)
    }

    assert tight == {}


@pytest.mark.parametrize("profile", ["book_review", "outline_derive", "outline_generate"])
def test_answers_about_the_whole_book_have_room(profile):
    """At the shipped effort 16,000 tokens cut the outline of 10 chapters and the review of 21.
    Deriving threads and setups reads the same book at the same effort."""
    assert _found()[profile] >= 64_000
