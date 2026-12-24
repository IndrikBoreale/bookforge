"""The response of every route that streams server-sent events."""

from collections.abc import Generator

from anyio import CancelScope
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse


class EventStream(StreamingResponse):
    """Closes its generator when the response ends. Starlette only stops reading when the client
    goes away; the generator's `finally` blocks (free the chapter, close the connection to Claude,
    book the usage) would wait for Python's garbage collector (#438)."""

    def __init__(self, events: Generator[str]) -> None:
        super().__init__(
            events,
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
        self._events = events

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            # Shielded, so a cancelled request still waits for it; in a thread, as it books usage
            with CancelScope(shield=True):
                await run_in_threadpool(self._events.close)
