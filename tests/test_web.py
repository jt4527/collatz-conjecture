"""Tests for the local web UI (collatzlab serve)."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab.runner import run_range  # noqa: E402
from collatzlab.storage import open_db  # noqa: E402
from collatzlab.web import make_server  # noqa: E402


class TestWeb(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="collatzlab-test-")
        cls.db = os.path.join(cls.tmp, "t.db")
        conn = open_db(cls.db)
        run_range(conn, 1, 300, progress=False)
        conn.close()
        cls.charts = os.path.join(cls.tmp, "charts")
        os.makedirs(cls.charts, exist_ok=True)
        with open(os.path.join(cls.charts, "demo.png"), "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\nfake")
        cls.httpd = make_server(cls.db, port=0, charts_dir=cls.charts)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _get(self, path):
        url = f"http://127.0.0.1:{self.port}{path}"
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, r.read()

    def _get_json(self, path):
        status, body = self._get(path)
        return status, json.loads(body)

    def _get_json_ready(self, path, timeout=15.0):
        """Poll past the 202 'computing' state until the result is ready."""
        import time as _time
        deadline = _time.time() + timeout
        while True:
            status, body = self._get(path)
            d = json.loads(body)
            if status != 202 or d.get("status") != "computing":
                return status, d
            if _time.time() > deadline:
                raise AssertionError(f"{path} still computing after {timeout}s")
            _time.sleep(0.05)

    def test_index_page(self):
        status, body = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"collatz", body)
        self.assertIn(b"trajectory explorer", body)

    def test_trajectory_page(self):
        status, body = self._get("/trajectory")
        self.assertEqual(status, 200)
        self.assertIn(b"traj-canvas", body)

    def test_static_assets(self):
        for path, marker in (("/style.css", b"--gold"),
                             ("/app.js", b"drawTrajectory")):
            status, body = self._get(path)
            self.assertEqual(status, 200, path)
            self.assertIn(marker, body)

    def test_api_status(self):
        status, d = self._get_json("/api/status")
        self.assertEqual(status, 200)
        self.assertEqual(d["rows"], 300)
        self.assertEqual(d["min_start"], 1)
        self.assertEqual(d["max_start"], 300)
        self.assertEqual(d["guard_hits"], 0)

    def test_api_overview(self):
        _, d = self._get_json_ready("/api/overview")
        self.assertEqual(d["n"], 300)
        self.assertEqual(d["max_steps"], 127)  # 231/235 in 1..300

    def test_api_delay_records(self):
        _, d = self._get_json_ready("/api/delay-records")
        classes = d["classes"]
        two = classes["2"] if "2" in classes else classes[2]
        self.assertEqual(two[0][0], 97)         # hardest 2-digit start
        self.assertEqual(two[0][1], 118)

    def test_api_records_cached_then_ready(self):
        # first hit may answer 202 'computing' while it computes in background
        status, d = self._get_json_ready("/api/records?top=5")
        self.assertEqual(status, 200)
        self.assertTrue(d["stopping_time"])

    def test_api_trajectory(self):
        _, d = self._get_json("/api/trajectory?n=27")
        self.assertEqual(d["steps"], 111)
        self.assertEqual(d["peak"], 9232)
        self.assertEqual(d["values"][-1], 1)
        self.assertEqual(len(d["values"]), 112)
        self.assertEqual(d["values"][0], 27)
        self.assertEqual(d["logged"]["steps"], 111)  # cross-checked vs DB

    def test_api_trajectory_errors(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get("/api/trajectory?n=abc")
        self.assertEqual(ctx.exception.code, 400)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get("/api/trajectory?n=0")
        self.assertEqual(ctx.exception.code, 400)

    def test_chart_serving_and_404(self):
        status, body = self._get("/charts/demo.png")
        self.assertEqual(status, 200)
        self.assertTrue(body.startswith(b"\x89PNG"))
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get("/charts/missing.png")
        self.assertEqual(ctx.exception.code, 404)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get("/no-such-page")
        self.assertEqual(ctx.exception.code, 404)

    def test_api_charts_listing(self):
        _, d = self._get_json("/api/charts")
        self.assertIn("demo.png", d["charts"])


if __name__ == "__main__":
    unittest.main()
