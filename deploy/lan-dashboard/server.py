#!/usr/bin/env python3
"""Sprossa Statistik – LAN-Dashboard.

Kleine, abhängigkeitsfreie HTTP-Anwendung (nur Python-Standardbibliothek).

Aufgaben:
  * liefert die Dashboard-Oberflaeche unter / aus
  * holt die Statistik serverseitig ueber den bestehenden SSH-Tunnel
    (127.0.0.1:8080 -> Hetzner:8000) inklusive Basic-Auth
  * gibt sie als JSON unter /api/stats weiter

Der Browser im LAN braucht damit weder Passwort noch Tunnel.
"""

from __future__ import annotations

import base64
import json
import os
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

BASE_DIR = Path(__file__).resolve().parent
INDEX_FILE = BASE_DIR / "index.html"
AUTH_FILE = Path("/home/mrjaws/.sprossa-secrets/dashboard_auth")
UPSTREAM = "http://127.0.0.1:8090/api/v1/track/dashboard"
BIND_HOST = "0.0.0.0"
BIND_PORT = 3200
CACHE_TTL = 20  # Sekunden – schont Tunnel und Backend

_cache: dict[int, tuple[float, bytes]] = {}
_cache_lock = threading.Lock()


def _auth_header() -> str:
    raw = AUTH_FILE.read_text(encoding="utf-8").strip()
    token = base64.b64encode(raw.encode("utf-8")).decode("ascii")
    return f"Basic {token}"


def fetch_stats(days: int) -> bytes:
    now = time.time()
    with _cache_lock:
        hit = _cache.get(days)
        if hit and now - hit[0] < CACHE_TTL:
            return hit[1]

    req = urllib.request.Request(
        f"{UPSTREAM}?days={days}",
        headers={
            "Authorization": _auth_header(),
            "Accept": "application/json",
            "User-Agent": "sprossa-lan-dashboard/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        payload = resp.read()

    # Nur gueltiges JSON cachen
    json.loads(payload)
    with _cache_lock:
        _cache[days] = (time.time(), payload)
    return payload


class Handler(BaseHTTPRequestHandler):
    server_version = "SprossaStats/1.0"

    def log_message(self, fmt: str, *args) -> None:  # ruhigeres Log
        return

    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json_error(self, status: int, message: str) -> None:
        self._send(status, json.dumps({"error": message}).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        if path == "/healthz":
            self._send(200, b'{"status":"ok"}', "application/json; charset=utf-8")
            return

        if path == "/api/stats":
            params = parse_qs(parsed.query)
            try:
                days = int(params.get("days", ["14"])[0])
            except (TypeError, ValueError):
                days = 14
            days = max(1, min(days, 365))
            try:
                payload = fetch_stats(days)
            except urllib.error.HTTPError as exc:
                self._json_error(502, f"Upstream HTTP {exc.code}")
                return
            except Exception as exc:  # Netzwerk/Timeout/Tunnel aus
                self._json_error(502, f"Upstream nicht erreichbar: {exc}")
                return
            self._send(200, payload, "application/json; charset=utf-8")
            return

        if path in {"/", "/index.html"}:
            try:
                body = INDEX_FILE.read_bytes()
            except OSError:
                self._send(500, b"index.html fehlt", "text/plain; charset=utf-8")
                return
            self._send(200, body, "text/html; charset=utf-8")
            return

        self._send(404, b"Not found", "text/plain; charset=utf-8")


def main() -> None:
    os.chdir(BASE_DIR)
    httpd = ThreadingHTTPServer((BIND_HOST, BIND_PORT), Handler)
    print(f"Sprossa Statistik laeuft auf http://{BIND_HOST}:{BIND_PORT}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
