"""Tests for the GPU-first bulk pipeline (kernel, packing, import)."""
import contextlib
import io
import os
import random
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab import cli  # noqa: E402
from collatzlab.bulk import (PACKED, _sanitize_icd_vendors,  # noqa: E402
                             bulk_import, bulk_pipeline, bulk_scan,
                             kernel_row, opencl_probe)
from collatzlab.engine import CollatzEngine  # noqa: E402
from collatzlab.runner import run_range  # noqa: E402
from collatzlab.storage import open_db, schema_checksum  # noqa: E402


class TestKernel(unittest.TestCase):
    def test_matches_engine(self):
        e = CollatzEngine()
        rng = random.Random(20261103)
        starts = list(range(1, 301)) + [rng.randrange(1, 10 ** 7)
                                        for _ in range(40)]
        for n in starts:
            res = e.compute(n)
            k = kernel_row(n)
            self.assertEqual(k[0], n)
            self.assertEqual(k[1], res.peak, f"peak {n}")
            self.assertEqual(k[2], res.steps, f"steps {n}")
            self.assertEqual(k[3], res.peak_index, f"peak_index {n}")
            self.assertEqual(k[4], res.odd_steps, f"odd {n}")
            self.assertEqual(k[5], res.glide, f"glide {n}")
            self.assertEqual(k[6], 0, f"flags {n}")  # all resolved

    def test_guard_semantics(self):
        e = CollatzEngine(max_steps=10)
        res = e.compute(27)
        k = kernel_row(27, 10)
        self.assertFalse(res.resolved)
        self.assertEqual(k[6], 1)          # FLAG_GUARD
        self.assertEqual(k[2], 10)         # steps taken before the guard

    def test_n_equals_one(self):
        self.assertEqual(kernel_row(1), (1, 1, 0, 0, 0, 0, 0))

    def test_probe_shape(self):
        p = opencl_probe()
        self.assertIn("available", p)
        self.assertTrue(p["kernel_ready"])
        if p["available"]:
            self.assertIn("device", p)
            self.assertIn("units", p)
        else:
            self.assertIn("reason", p)


class TestPacked(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-test-")

    def test_pack_roundtrip(self):
        rows = [kernel_row(n) for n in range(1, 50)]
        blob = b"".join(PACKED.pack(*r) for r in rows)
        back = list(PACKED.iter_unpack(blob))
        self.assertEqual([tuple(r) for r in back], rows)

    def test_bulk_pipeline_checksum_matches_standard(self):
        packed = os.path.join(self.tmp, "scan.bin")
        bulk_scan(packed, 1, 3000, backend="cpu", chunk=500)
        bulk_db = os.path.join(self.tmp, "bulk.db")
        info = bulk_import(bulk_db, packed, batch_rows=700)
        self.assertEqual(info["rows"], 3000)

        std_db = os.path.join(self.tmp, "std.db")
        conn = open_db(std_db)
        run_range(conn, 1, 3000, progress=False)
        conn.close()
        self.assertEqual(schema_checksum(open_db(bulk_db)),
                         schema_checksum(open_db(std_db)))

    def test_bulk_import_guard_rows(self):
        packed = os.path.join(self.tmp, "guard.bin")
        bulk_scan(packed, 25, 30, backend="cpu", max_steps=5)
        db = os.path.join(self.tmp, "g.db")
        bulk_import(db, packed)
        row = open_db(db).execute(
            "SELECT steps, guard_hit FROM sequences WHERE start = 27").fetchone()
        self.assertIsNone(row["steps"])
        self.assertEqual(row["guard_hit"], 1)

    def test_unresolved_rows_carry_flags(self):
        packed = os.path.join(self.tmp, "g2.bin")
        bulk_scan(packed, 25, 32, backend="cpu", max_steps=5)
        with open(packed, "rb") as fh:
            data = fh.read()
        rows = {r[0]: r for r in PACKED.iter_unpack(data)}
        self.assertEqual(rows[27][6], 1)     # guard flag preserved in the file
        self.assertEqual(rows[25][6], 1)     # 25 needs 23 steps - guarded too
        self.assertEqual(rows[32][6], 0)     # 32 needs exactly 5 - resolved


class TestCLIBulk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="collatzlab-test-")

    def _run(self, argv):
        with contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(argv)
        return code, out.getvalue()

    def test_bulk_scan_import_cli(self):
        packed = os.path.join(self.tmp, "s.bin")
        code, out = self._run(["bulk-scan", "--start", "1", "--end", "1000",
                               "--out", packed, "--backend", "cpu"])
        self.assertEqual(code, 0)
        self.assertIn("1,000 rows", out)
        db = os.path.join(self.tmp, "b.db")
        code, out = self._run(["bulk-import", packed, "--db", db])
        self.assertEqual(code, 0)
        self.assertIn("rows/s", out)

    def test_bulk_bench_cli(self):
        code, out = self._run(["bulk-bench", "--start", "1", "--end", "2000"])
        self.assertEqual(code, 0)
        self.assertIn("checksums identical: True", out)
        self.assertIn("bulk-scan", out)

    def test_opencl_backend_refused_without_device(self):
        probe = opencl_probe()
        if probe["available"]:
            self.skipTest("OpenCL device present; refusal path not reachable")
        packed = os.path.join(self.tmp, "x.bin")
        with self.assertRaises(RuntimeError):
            __import__("collatzlab.bulk", fromlist=["bulk_scan"]).bulk_scan(
                packed, 1, 10, backend="opencl")


class TestICDSanitize(unittest.TestCase):
    def test_filters_stale_icd_registrations(self):
        saved = os.environ.pop("OCL_ICD_VENDORS", None)
        try:
            vdir = tempfile.mkdtemp(prefix="icd-test-")
            good = os.path.join(vdir, "good.icd")
            with open(good, "w") as fh:
                fh.write("/bin/sh\n")            # resolves
            with open(os.path.join(vdir, "bad.icd"), "w") as fh:
                fh.write("/nonexistent/libfoo.so\n")  # stale
            fixed = _sanitize_icd_vendors(vendor_dir=vdir)
            self.assertIsNotNone(fixed)
            self.assertEqual(os.environ.get("OCL_ICD_VENDORS"), fixed)
            self.assertEqual(os.listdir(fixed), ["good.icd"])
            # second call: env already set -> no-op
            self.assertIsNone(_sanitize_icd_vendors(vendor_dir=vdir))
        finally:
            if saved is None:
                os.environ.pop("OCL_ICD_VENDORS", None)
            else:
                os.environ["OCL_ICD_VENDORS"] = saved

    def test_all_good_icds_need_no_fix(self):
        saved = os.environ.pop("OCL_ICD_VENDORS", None)
        try:
            vdir = tempfile.mkdtemp(prefix="icd-test-")
            with open(os.path.join(vdir, "only.icd"), "w") as fh:
                fh.write("/bin/sh\n")
            self.assertIsNone(_sanitize_icd_vendors(vendor_dir=vdir))
            self.assertNotIn("OCL_ICD_VENDORS", os.environ)
        finally:
            if saved is not None:
                os.environ["OCL_ICD_VENDORS"] = saved


class TestPipeline(unittest.TestCase):
    def test_pipeline_matches_serial_reference(self):
        with tempfile.TemporaryDirectory() as td:
            # reference: the serial scan->import path
            ref = os.path.join(td, "ref.db")
            a = 2
            while a <= 1201:
                b = min(a + 399, 1201)
                p = os.path.join(td, f"ref_{a}.bin")
                bulk_scan(p, a, b, backend="cpu")
                bulk_import(ref, p)
                os.remove(p)
                a = b + 1
            # pipeline: same range/chunking with the stages overlapped
            pipe = os.path.join(td, "pipe.db")
            work = os.path.join(td, "work")
            info = bulk_pipeline(pipe, 2, 1201, chunk_rows=400,
                                 backend="cpu", workdir=work)
            self.assertEqual(info["rows"], 1200)
            self.assertEqual(len(info["chunks"]), 3)
            self.assertEqual([c["start"] for c in info["chunks"]],
                             [2, 402, 802])
            self.assertEqual(os.listdir(work), [])      # files cleaned up
            c_ref = open_db(ref)
            c_pipe = open_db(pipe)
            try:
                self.assertEqual(schema_checksum(c_ref),
                                 schema_checksum(c_pipe))
            finally:
                c_ref.close()
                c_pipe.close()

    def test_pipeline_empty_range(self):
        with tempfile.TemporaryDirectory() as td:
            db = os.path.join(td, "empty.db")
            info = bulk_pipeline(db, 5, 1, backend="cpu",
                                 workdir=td, chunk_rows=100)
            self.assertEqual(info["rows"], 0)
            self.assertEqual(info["chunks"], [])

    def test_pipeline_cli_subprocess(self):
        import subprocess
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as td:
            db = os.path.join(td, "cli.db")
            r = subprocess.run(
                [sys.executable, "-m", "collatzlab", "bulk-pipeline",
                 "--db", db, "--start", "2", "--end", "1001",
                 "--chunk-rows", "400", "--backend", "cpu"],
                capture_output=True, text=True, cwd=root)
            self.assertEqual(r.returncode, 0, r.stderr[-500:])
            self.assertIn("bulk-pipeline: 1,000 rows", r.stdout)


if __name__ == "__main__":
    unittest.main()
