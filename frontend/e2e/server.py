"""The backend for the end-to-end tests: uvicorn, with Python's garbage collected every second.

Usage (e2e/backend.mjs runs it in backend/): uv run python ../frontend/e2e/server.py <port>

A stream the page cancels ends only when its garbage is collected (#438), after half a minute or
more in CI. A test that waits for that end would be slow or fail by chance. It must not hide the
bug itself: the test for #438 belongs to the backend.
"""

import gc
import os
import sys
import threading
import time

import uvicorn

sys.path.insert(0, os.getcwd())

from app.main import app


def collect() -> None:
    while True:
        time.sleep(1)
        gc.collect()


gc.freeze()  # what the start created stays anyway; without it a collection takes milliseconds
threading.Thread(target=collect, daemon=True).start()
uvicorn.run(app, port=int(sys.argv[1]))
