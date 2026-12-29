"""A local stand-in for the Claude API: the real SDK talks to it over a real connection, so a
test sees what happens to that connection. Nothing leaves this computer."""

import json
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import anthropic

from app.llm import client as llm
from tests.helpers.threads import HOLD

MODEL = "claude-opus-5-6"
START = {
    "type": "message_start",
    "message": {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": MODEL,
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 1000, "output_tokens": 1},
    },
}


def text(*pieces: str) -> list[dict]:
    """The events of a text block."""
    block = {"type": "text", "text": ""}
    return [
        {"type": "content_block_start", "index": 0, "content_block": block},
        *(
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": piece},
            }
            for piece in pieces
        ),
        {"type": "content_block_stop", "index": 0},
    ]


def end(stop_reason: str) -> list[dict]:
    delta = {"stop_reason": stop_reason, "stop_sequence": None}
    return [
        {"type": "message_delta", "delta": delta, "usage": {"output_tokens": 50}},
        {"type": "message_stop"},
    ]


class ClaudeServer(ThreadingHTTPServer):
    """Answers every call with `events`, then says nothing more until the caller hangs up, unless
    the events end the message or `ends_early`: then the answer just stops, without an error.
    `silent` counts the calls that wait, `hung_up` those that ended. Clearing `answering` holds
    back even the response headers, `starting` what follows them."""

    daemon_threads = True

    def __init__(self, events: Sequence[dict], ends_early: bool = False) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.events = events
        self.ends_early = ends_early
        self.answering = threading.Event()
        self.answering.set()
        self.starting = threading.Event()
        self.starting.set()
        self.silent = threading.Semaphore(0)
        self.hung_up = threading.Semaphore(0)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: ClaudeServer

    def log_message(self, *args) -> None:
        pass

    def _send(self, data: bytes) -> None:
        self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers["Content-Length"]))
        if not self.server.answering.is_set():
            self.server.silent.release()
            self.server.answering.wait(HOLD)
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            if not self.server.starting.is_set():
                self.server.silent.release()
                self.server.starting.wait(HOLD)
            for event in self.server.events:
                self._send(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())
            last = self.server.events[-1]["type"] if self.server.events else ""
            if self.server.ends_early or last in ("message_stop", "error"):
                self._send(b"")
                return
            self.server.silent.release()
            self.connection.settimeout(HOLD)
            while self.connection.recv(1024):
                pass
        except TimeoutError:
            return  # Still connected: not counted as hung up
        except OSError:
            pass  # A reset connection has ended, too
        self.close_connection = True
        self.server.hung_up.release()


@contextmanager
def claude_server(
    monkeypatch, events: Sequence[dict], ends_early: bool = False
) -> Iterator[ClaudeServer]:
    """Every call goes through the real client code and SDK to a local server."""
    with ClaudeServer(events, ends_early) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        sdk = anthropic.Anthropic(api_key="offline", base_url=server.url)
        monkeypatch.setattr(llm, "_client", lambda: sdk)
        llm.set_llm(lambda **kwargs: llm.anthropic_llm(**kwargs))
        llm.set_stream_llm(lambda **kwargs: llm.anthropic_stream_llm(**kwargs))
        try:
            yield server
        finally:
            server.answering.set()
            server.starting.set()
            server.shutdown()
