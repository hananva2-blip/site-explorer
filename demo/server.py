"""A small shop with known problems. expected.json lists them."""

import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SITE = Path(__file__).parent / "site"
changes = []  # requests that a tester without permission must never send


class Shop(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/logout", "/cart/remove"):
            changes.append(path)
        file = SITE / f"{path.strip('/') or 'index'}.html"
        if path == "/start":
            self.send_response(302)
            self.send_header("Location", "/products")
            self.end_headers()
        elif path in ("/reports", "/api/stock"):
            self.answer(500, "error")
        elif file.parent == SITE and file.exists():
            self.answer(200, file.read_text(encoding="utf-8"))
        else:
            self.answer(404, "<h1>Not found</h1>")

    def do_POST(self):
        changes.append(self.path)
        self.answer(200, "{}")

    def answer(self, status, text):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(text.encode())

    def log_message(self, *args):
        pass


@contextmanager
def serve():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Shop)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
