"""Local web UI for collatzlab.

A dependency-free web application (stdlib ``http.server``) that visualises
the logged data:

* ``/``            - dashboard: status cards, champions, delay records,
                     chart gallery
* ``/trajectory``  - interactive hailstone explorer with a canvas chart
* ``/api/*``       - JSON endpoints (status, overview, records,
                     delay-records, trajectory, charts)
* ``/charts/*.png``- charts rendered by ``collatzlab report``

All database access is read-only; trajectory computation is guarded by a
lock because the engine's tail cache is shared state.
"""
from __future__ import annotations

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional
from urllib.parse import parse_qs, urlparse

from . import stats as statsmod
from .engine import CollatzEngine, walk
from .storage import open_db_read, start_bounds

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
MAX_TRAJECTORY_VALUES = 5000


class AppState:
    #: expensive aggregates are computed once and cached for this long
    CACHE_TTL = 600.0

    def __init__(self, db_path: str, charts_dir: str | None = None):
        self.db_path = db_path
        self.charts_dir = charts_dir
        self._local = threading.local()
        self.engine = CollatzEngine()
        self.engine_lock = threading.Lock()
        self._cache: dict = {}
        self._cache_lock = threading.Lock()

    def conn(self):
        c = getattr(self._local, "conn", None)
        if c is None:
            c = open_db_read(self.db_path)
            self._local.conn = c
        return c

    def cached(self, key: str, compute):
        """Compute `compute()` once per TTL, in the background on first use.

        Returns (payload, http_code): 202 {"status": "computing"} while the
        background computation runs, then the cached payload with 200.
        """
        with self._cache_lock:
            entry = self._cache.get(key)
            if entry == "computing":
                return {"status": "computing"}, 202
            if entry is not None and time.time() - entry[0] < self.CACHE_TTL:
                return entry[1], 200
            self._cache[key] = "computing"

        def work():
            try:
                payload = compute()
            except Exception as exc:  # surface the error to clients
                payload = {"error": str(exc)}
            with self._cache_lock:
                self._cache[key] = (time.time(), payload)

        threading.Thread(target=work, daemon=True).start()
        return {"status": "computing"}, 202


def _trajectory_payload(state: AppState, n: int) -> dict:
    if n < 1:
        raise ValueError("n must be >= 1")
    with state.engine_lock:
        res = state.engine.compute(n)
    values = []
    truncated = False
    for i, v in enumerate(walk(n)):
        if len(values) >= MAX_TRAJECTORY_VALUES:
            truncated = True
            break
        values.append(v)
    payload = {
        "n": n, "steps": res.steps, "peak": res.peak,
        "peak_index": res.peak_index, "odd_steps": res.odd_steps,
        "even_steps": res.even_steps, "glide": res.glide,
        "resolved": res.resolved, "values": values,
        "truncated": truncated,
    }
    row = state.conn().execute(
        "SELECT steps, peak, odd_steps, glide FROM sequences WHERE start = ?",
        (n,)).fetchone()
    if row is not None:
        payload["logged"] = {
            "steps": row["steps"], "peak": row["peak"],
            "odd_steps": row["odd_steps"], "glide": row["glide"],
        }
    return payload


def _api_payload(state: AppState, name: str, query: dict):
    if name == "status":
        conn = state.conn()
        lo, hi = start_bounds(conn)
        guard = conn.execute(
            "SELECT COUNT(*) FROM sequences WHERE guard_hit IS NOT NULL"
        ).fetchone()[0]
        n = (hi - lo + 1) if hi is not None else 0
        return {"rows": n, "min_start": lo, "max_start": hi,
                "guard_hits": guard,
                "db_bytes": os.path.getsize(state.db_path)
                if os.path.exists(state.db_path) else 0}
    if name == "overview":
        return statsmod.overview(state.conn())["data"]
    if name == "records":
        top = int(query.get("top", ["15"])[0])
        return statsmod.record_setters(state.conn(), top=top)["data"]
    if name == "delay-records":
        return statsmod.delay_records(state.conn())["data"]
    if name == "charts":
        names = []
        if state.charts_dir and os.path.isdir(state.charts_dir):
            names = sorted(f for f in os.listdir(state.charts_dir)
                           if f.endswith(".png"))
        return {"charts": names}
    raise KeyError(name)


class Handler(BaseHTTPRequestHandler):
    state: AppState  # set by make_server

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def _send(self, code: int, ctype: str, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, "application/json; charset=utf-8",
                   json.dumps(obj).encode())

    def _static(self, rel: str) -> None:
        path = os.path.normpath(os.path.join(WEB_DIR, rel))
        if not path.startswith(WEB_DIR) or not os.path.isfile(path):
            self._send(404, "text/plain", b"not found")
            return
        ctype = ("text/html; charset=utf-8" if rel.endswith(".html")
                 else "text/css; charset=utf-8" if rel.endswith(".css")
                 else "application/javascript; charset=utf-8"
                 if rel.endswith(".js") else "application/octet-stream")
        with open(path, "rb") as fh:
            self._send(200, ctype, fh.read())

    def _chart(self, name: str) -> None:
        d = self.state.charts_dir
        path = os.path.normpath(os.path.join(d or "", os.path.basename(name)))
        if (not d or not path.startswith(os.path.abspath(d))
                or not os.path.isfile(path)):
            self._send(404, "text/plain", b"chart not found")
            return
        with open(path, "rb") as fh:
            self._send(200, "image/png", fh.read())

    def do_GET(self) -> None:
        url = urlparse(self.path)
        route, query = url.path, parse_qs(url.query)
        try:
            if route in ("/", "/index.html"):
                self._static("index.html")
            elif route == "/trajectory":
                self._static("trajectory.html")
            elif route in ("/style.css", "/app.js"):
                self._static(route.lstrip("/"))
            elif route.startswith("/charts/"):
                self._chart(route[len("/charts/"):])
            elif route.startswith("/api/"):
                name = route[len("/api/"):]
                if name == "trajectory":
                    try:
                        n = int(query.get("n", ["0"])[0])
                    except ValueError:
                        self._json({"error": "n must be an integer"}, 400)
                        return
                    try:
                        self._json(_trajectory_payload(self.state, n))
                    except ValueError as exc:
                        self._json({"error": str(exc)}, 400)
                else:
                    if name in ("overview", "records", "delay-records"):
                        key = f"{name}:{query.get('top', ['15'])[0]}"
                        payload, code = self.state.cached(
                            key, lambda: _api_payload(self.state, name, query))
                        self._json(payload, code)
                    else:
                        self._json(_api_payload(self.state, name, query))
            else:
                self._send(404, "text/plain", b"not found")
        except KeyError:
            self._json({"error": f"unknown api: {route}"}, 404)
        except Exception as exc:  # keep the server alive
            self._json({"error": str(exc)}, 500)


def make_server(db_path: str, host: str = "127.0.0.1", port: int = 8172,
                charts_dir: Optional[str] = None) -> ThreadingHTTPServer:
    """Create (but do not start) the web server - used by tests too."""
    state = AppState(db_path, charts_dir)
    handler = type("BoundHandler", (Handler,), {"state": state})
    return ThreadingHTTPServer((host, port), handler)


def serve(db_path: str, host: str = "127.0.0.1", port: int = 8172,
          charts_dir: Optional[str] = None) -> None:
    httpd = make_server(db_path, host, port, charts_dir)
    real_host, real_port = httpd.server_address[:2]
    print(f"collatzlab web UI: http://{real_host}:{real_port}/")
    print("Ctrl+C to stop.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nserver stopped.")
    finally:
        httpd.server_close()
