"""A fake Home Assistant on 127.0.0.1 that answers like the real REST API."""

from __future__ import annotations

import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from PIL import Image

TOKEN = "eyJhbGciOiJIUzI1NiJ9.test-only-not-a-real-token.c2lnbmF0dXJl"
ENTITY = "image.mouflon_population_screen"


def png(size=(480, 800), colour=(30, 90, 60)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, colour).save(buffer, format="PNG")
    return buffer.getvalue()


class FakeHomeAssistant:
    def __init__(self) -> None:
        self.state = "2026-11-28T08:00:00+00:00"
        self.image = png()
        self.content_type = "image/png"
        self.status = 200
        self.redirect_to: str | None = None
        self.requests: list[tuple[str, str | None]] = []
        self.url = ""


@pytest.fixture
def fake_ha():
    fake = FakeHomeAssistant()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            auth = self.headers.get("Authorization")
            fake.requests.append((self.path, auth))
            if fake.redirect_to:
                self.send_response(302)
                self.send_header("Location", fake.redirect_to)
                self.end_headers()
                return
            if auth != f"Bearer {TOKEN}":
                self.send_response(401)
                self.end_headers()
                return
            if fake.status != 200:
                self.send_response(fake.status)
                self.end_headers()
                return
            if self.path == f"/api/states/{ENTITY}":
                body = json.dumps(
                    {"entity_id": ENTITY, "state": fake.state, "attributes": {}}
                ).encode()
                content_type = "application/json"
            elif self.path == f"/api/image_proxy/{ENTITY}":
                body, content_type = fake.image, fake.content_type
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    fake.url = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield fake
    server.shutdown()
    server.server_close()
