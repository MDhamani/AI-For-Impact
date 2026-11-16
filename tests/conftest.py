"""Shared test fixtures: a fake local OpenAI-compatible server standing in for the model."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

GOOD = {"label": "typo", "reason": "One letter differs, so it looks like a typing slip."}


def chat_body(content, model="fake-gemma") -> dict:
    return {"model": model, "choices": [{"message": {"content": content}}]}


class Fake:
    """Settings for one fake server; tests change these before calling annotate_d7."""

    def __init__(self):
        self.requests: list[dict] = []  # {"path", "body"} for every request seen
        self.chat = (200, chat_body(json.dumps(GOOD)))  # (status, json body or raw str)
        self.version = (200, {"version": "0.11.0"})
        self.chat_delay = 0.0
        self.redirect_to = None  # when set, POSTs get a 307 to this URL


@pytest.fixture
def fake():
    state = Fake()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, payload):
            raw = payload if isinstance(payload, str) else json.dumps(payload)
            data = raw.encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            state.requests.append({"path": self.path, "body": None})
            self._send(*state.version)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length))
            state.requests.append({"path": self.path, "body": body})
            if state.redirect_to:
                self.send_response(307)
                self.send_header("Location", state.redirect_to)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            time.sleep(state.chat_delay)
            try:
                self._send(*state.chat)
            except OSError:
                pass  # the client gave up (timeout test)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state.url = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    yield state
    server.shutdown()
    server.server_close()
