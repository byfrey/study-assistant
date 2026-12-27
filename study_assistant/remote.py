"""Optional second Raspberry Pi that you carry around in the break.

The first one offers its state on the local network, the second one asks for it and sends its steps.
"""

import hmac
import json
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def serve(session, lock, port, token, host="0.0.0.0"):
    if len(token) < 16:
        raise ValueError("a second Raspberry Pi needs a token with at least 16 characters")

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def allowed(self):
            given = self.headers.get("Authorization", "")
            return hmac.compare_digest(given.encode(), f"Bearer {token}".encode())

        def answer(self, code, data):
            body = json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.allowed():
                return self.answer(401, {"error": "wrong token"})
            with lock:
                self.answer(200, {"state": session.state})

        def do_POST(self):
            if not self.allowed():
                return self.answer(401, {"error": "wrong token"})
            try:
                size = int(self.headers.get("Content-Length", 0))
                steps = json.loads(self.rfile.read(size))["steps"] if 0 < size < 1000 else None
            except (ValueError, KeyError, TypeError):
                steps = None
            if type(steps) is not int or not 0 <= steps < 100_000:
                return self.answer(400, {"error": "steps must be a number"})
            with lock:
                if session.state == "break":
                    session.remote_steps = steps
                self.answer(200, {"state": session.state})

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer((host, port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def ask(url, token, steps=None):
    body = None if steps is None else json.dumps({"steps": steps}).encode()
    request = urllib.request.Request(url, body, {"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=5) as answer:
        return json.load(answer)["state"]


def follow(url, token, board, show=print, wait=time.sleep):
    """Runs on the second Raspberry Pi until Ctrl+C."""
    walking = False
    while True:
        try:
            state = ask(url, token, board.steps() if walking else None)
        except (OSError, ValueError, KeyError) as error:
            show(f"No connection: {error}")
            wait(5)
            continue
        if (state == "break") != walking:
            walking = not walking
            if walking:
                board.start_steps()
                show("Break: counting steps")
            else:
                show(f"Break over: {board.stop_steps()} steps")
        wait(1)
