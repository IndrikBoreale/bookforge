"""Base packages import no features, and the import cycle only gets shorter.

A unit is a package or module directly below `app`. The files are read with `ast`: nothing is
imported, and imports inside functions or under TYPE_CHECKING count too. Imports through
`importlib` (the registries) are not seen.
"""

import ast
from functools import cache
from pathlib import Path

APP = Path(__file__).parents[1] / "app"
BASE_NAMES = "errors clock config db table jsonfile migrations prompts hooks busy instance"
BASE = set(f"{BASE_NAMES} story_data llm costs jobs projects".split())
# (file below app, feature it imports): why. Remove an entry together with its last import.
EXCEPTIONS = {
    ("costs/estimate.py", "book"): "estimates what a book review costs",
    ("costs/estimate.py", "chapters"): "reads chapter texts to size estimates",
    ("costs/estimate.py", "generation"): "builds the draft prompts to count their tokens",
    ("costs/estimate.py", "translation"): "builds the translation prompts to count their tokens",
    ("jobs/server.py", "book"): "the book review job kinds are defined here",
    ("jobs/server.py", "chapters"): "picks the chapters a job works on",
    ("jobs/server.py", "craft"): "the craft review job kind is defined here",
    ("jobs/server.py", "generation"): "the scene plan job kind is defined here",
    ("llm/fake.py", "style"): "the fake mode also replaces the embedding model",
    ("projects/store.py", "genres"): "validates the genre settings on save",
    ("projects/store.py", "ingest"): "extracts the text of uploaded documents",
    ("projects/store.py", "series"): "a volume takes shared settings from its series",
}
TOP = {"api", "main"}  # they load everything, so their own imports are no part of a cycle
# Units in an import cycle, direct or through others. One that leaves it must leave this list too.
CYCLE_NAMES = """\
    activity appendix audiobook autofix backup batch_jobs beta_readers bible book book_import
    chapters checks clarify content_notes costs craft editor_import export generation genres hooks
    jobs learning library llm marketing outline prefill projects relations script_review series
    style sync table timeline translation variants"""
CYCLE = set(CYCLE_NAMES.split())


@cache
def imports():
    """(file, line, importing unit, imported unit, imported name) across units."""
    files = sorted(APP.rglob("*.py"))
    units = {f.relative_to(APP).parts[0].removesuffix(".py") for f in files} - {"__init__"}
    found = []
    for path in files:
        file = path.relative_to(APP).as_posix()
        parts = ("app", *file.removesuffix(".py").split("/"))
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                prefix = parts[: -node.level] if node.level else ()
                module = ".".join([*prefix, *filter(None, [node.module])])
                names = [f"{module}.{alias.name}" for alias in node.names]
            else:
                continue
            for name in names:
                root, target, *_ = [*name.split("."), ""]
                if root == "app" and target in units and target != parts[1]:
                    found.append((file, node.lineno, parts[1], target, name))
    return found


def test_base_packages_import_no_features():
    wrong = [i for i in imports() if i[2] in BASE and i[3] not in BASE]
    new = [f"app/{f}:{n} imports {name}" for f, n, _, t, name in wrong if (f, t) not in EXCEPTIONS]
    assert not new, (
        "A base package must not import a feature. Let the feature register itself (app/hooks.py "
        "or a registry) or move the code into the feature:\n" + "\n".join(new)
    )
    stale = EXCEPTIONS.keys() - {(f, t) for f, _, _, t, _ in wrong}
    assert not stale, f"No longer needed, remove from EXCEPTIONS: {sorted(stale)}"


def test_the_import_cycle_only_gets_shorter():
    graph = {}
    for _, _, source, target, _ in imports():
        if source not in TOP:
            graph.setdefault(source, set()).add(target)

    def in_cycle(start):
        seen, todo = set(), [start]
        while todo:
            fresh = graph.get(todo.pop(), set()) - seen
            seen |= fresh
            todo += fresh
        return start in seen

    cyclic = {unit for unit in graph if in_cycle(unit)}
    new = cyclic - CYCLE
    links = [
        f"app/{f}:{n} imports {name}"
        for f, n, source, target, name in imports()
        if {source, target} <= cyclic and {source, target} & new
    ]
    assert not new, (
        f"New in an import cycle: {sorted(new)}. Remove one direction, for example with a hook "
        "or registry, instead of extending CYCLE. The imports that close it:\n" + "\n".join(links)
    )
    stale = CYCLE - cyclic
    assert not stale, f"No longer in an import cycle, remove from CYCLE_NAMES: {sorted(stale)}"
