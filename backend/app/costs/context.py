"""What a Claude call is for (project, chapter, action): a context variable that the
UsageMiddleware fills per HTTP request from the URL and code can refine with usage_context."""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from typing import Any

CONFIRM_HEADER = "x-bookforge-budget-confirmed"


@dataclass(frozen=True)
class UsageContext:
    project: str | None = None
    chapter: int | None = None
    action: str = "other"
    budget_confirmed: bool = False


_ctx: ContextVar[UsageContext] = ContextVar("bookforge_usage", default=UsageContext())  # noqa: B039


def current() -> UsageContext:
    return _ctx.get()


@contextmanager
def usage_context(ctx: UsageContext | None = None, **changes: Any) -> Iterator[UsageContext]:
    """Set the context (or change single fields of the current one) for a block."""
    new = replace(ctx or _ctx.get(), **changes)
    token = _ctx.set(new)
    try:
        yield new
    finally:
        _ctx.reset(token)


# URL segment -> action. Unknown routes use their last non-numeric segment. A generic last
# segment (GENERIC) says nothing by itself: it is looked up as "<previous>/<last>", and an
# unknown pair is booked to the previous segment (e.g. beta-readers/run -> beta_readers).
ACTIONS = {
    "beats": "beats",
    "draft": "draft",
    "extract-entities": "entities",
    "approve": "approval",
    "retranslate": "retranslation",
    "glossary": "glossary",
    "translation/start": "translation",
    "translation/job": "translation",
    "autofix/job": "autofix_propose",
    "craft/review": "craft",
    "craft/job": "craft_batch",
    "content-notes/job": "content_notes",
    "marketing/generate": "marketing",
    "review": "review",
    "guideline": "style",
    "neutralize": "style_model",
}
GENERIC = {"start", "job", "run", "status", "cancel"}

_PROJECT_PATH = re.compile(r"^/api/projects/(?P<slug>[^/]+)(?P<rest>/.*)?$")
_CHAPTER = re.compile(r"/chapters/(\d+)(?:/|$)")


def context_for_path(path: str) -> UsageContext:
    project = None
    chapter = None
    rest = path
    match = _PROJECT_PATH.match(path)
    if match:
        project = match["slug"]
        rest = match["rest"] or ""
        chapter_match = _CHAPTER.search(rest)
        if chapter_match:
            chapter = int(chapter_match[1])
    segments = [s for s in rest.split("/") if s and not s.isdigit()]
    action = "other"
    if segments:
        last = segments[-1]
        pair = "/".join(segments[-2:])
        if path.startswith("/api/style-model/"):
            last = "neutralize"
        elif pair in ACTIONS:
            last = ACTIONS[pair]
        elif last in GENERIC and len(segments) > 1:
            last = segments[-2]
        action = ACTIONS.get(last, last.replace("-", "_"))
    return UsageContext(project=project, chapter=chapter, action=action)


class UsageMiddleware:
    """Pure ASGI middleware, so the context reaches threadpool endpoints, streaming
    responses and background tasks."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        ctx = context_for_path(scope.get("path", ""))
        headers = dict(scope.get("headers") or [])
        confirmed = headers.get(CONFIRM_HEADER.encode(), b"").decode() in ("1", "true")
        token = _ctx.set(replace(ctx, budget_confirmed=confirmed))
        try:
            await self.app(scope, receive, send)
        finally:
            _ctx.reset(token)
