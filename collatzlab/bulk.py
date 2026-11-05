"""GPU-first bulk scanning pipeline with a CPU fallback.

The pipeline mirrors what a GPU run does end to end:

    kernel work-items (one per start) -> packed binary records -> bulk import

* ``kernel_row``   - the CPU fallback: one work item, *identical semantics*
  to the OpenCL kernel below (u64 arithmetic, explicit overflow/guard flags).
* ``OPENCL_KERNEL`` - the OpenCL C kernel, ready for when a device is
  available (probe with :func:`opencl_probe`).
* ``bulk_scan``    - compute a range into a packed binary file.
* ``bulk_import``  - stream a packed file into a collatzlab database.

Packed record layout (little-endian, 36 bytes):

    start u64 | peak u64 | steps u32 | peak_index u32 | odd u32 | glide u32 | flags u32

flags: 0 = resolved, 1 = max-steps guard hit, 2 = u64 peak overflow.
glide: 0xFFFFFFFF = never dropped below start (unresolved rows).
"""
from __future__ import annotations

import os
import struct
import time
from typing import Dict, Iterable, Iterator, List, Optional, Tuple

PACKED = struct.Struct("<QQIIIII")
RECORD_BYTES = PACKED.size
GLIDE_NONE = 0xFFFFFFFF
U64 = (1 << 64) - 1

FLAG_RESOLVED = 0
FLAG_GUARD = 1
FLAG_OVERFLOW = 2

# Domain note: peaks are stored in u64. For starts below 2^32 observed peaks
# stay far below 2^64 (record ~1.4e18); beyond that the kernel flags overflow
# rather than silently wrapping - rows are still logged, marked unresolved.
OPENCL_KERNEL = """
__kernel void collatz_scan(ulong n_start, ulong n_count, uint max_steps,
                           __global ulong *out_peak,
                           __global uint *out_steps,
                           __global uint *out_peakidx,
                           __global uint *out_odd,
                           __global uint *out_glide,
                           __global uint *out_flags) {
    size_t i = get_global_id(0);
    if (i >= n_count) return;
    ulong n = n_start + (ulong)i;
    ulong v = n, peak = n;
    uint steps = 0, odd = 0, peak_idx = 0, flags = 0;
    uint glide = 0xFFFFFFFFu;
    if (n == 1) {
        out_peak[i] = 1; out_steps[i] = 0; out_peakidx[i] = 0;
        out_odd[i] = 0; out_glide[i] = 0; out_flags[i] = 0;
        return;
    }
    int resolved = 0;
    while (steps < max_steps) {
        if (v & 1UL) {
            if (v > (0xFFFFFFFFFFFFFFFEUL - 1UL) / 3UL) { flags = 2; break; }
            v = 3UL * v + 1UL; odd++;
        } else {
            v >>= 1;
        }
        steps++;
        if (v > peak) { peak = v; peak_idx = steps; }
        if (glide == 0xFFFFFFFFu && v < n) glide = steps;
        if (v == 1UL) { resolved = 1; break; }
    }
    if (!resolved && flags == 0) flags = 1;
    out_peak[i] = peak; out_steps[i] = steps; out_peakidx[i] = peak_idx;
    out_odd[i] = odd; out_glide[i] = glide; out_flags[i] = flags;
}
"""
def kernel_row(n: int, max_steps: Optional[int] = None) -> Tuple[int, ...]:
    """One work item - CPU fallback with identical semantics to the kernel.

    Returns (start, peak, steps, peak_index, odd_steps, glide, flags) with
    u64-style overflow detection, exactly as the OpenCL kernel would.
    """
    if n == 1:
        return (1, 1, 0, 0, 0, 0, FLAG_RESOLVED)
    v = n
    peak = n
    steps = 0
    odd = 0
    peak_idx = 0
    glide = GLIDE_NONE
    flags = FLAG_RESOLVED
    limit = max_steps if max_steps is not None else 1 << 31
    resolved = False
    while steps < limit:
        if v & 1:
            if v > (U64 - 1) // 3:      # 3v+1 would overflow u64
                flags = FLAG_OVERFLOW
                break
            v = 3 * v + 1
            odd += 1
        else:
            v >>= 1
        steps += 1
        if v > peak:
            peak, peak_idx = v, steps
        if glide == GLIDE_NONE and v < n:
            glide = steps
        if v == 1:
            resolved = True
            break
    if not resolved and flags == FLAG_RESOLVED:
        flags = FLAG_GUARD
    return (n, peak, steps, peak_idx, odd, glide, flags)


def _sanitize_icd_vendors(vendor_dir: str = "/etc/OpenCL/vendors"):
    """Return a vendor dir free of stale ICD registrations (or None).

    A leftover vendor ``.icd`` pointing at a missing library (e.g. from a
    removed AUR opencl-amd package) can abort the whole OpenCL stack at
    platform enumeration.  If OCL_ICD_VENDORS is not already set and any
    registered ICD's library does not resolve, point the loader at a temp
    directory containing only the working registrations instead.  Sets
    os.environ["OCL_ICD_VENDORS"] and returns the directory used, or None
    when nothing needed fixing.
    """
    if os.environ.get("OCL_ICD_VENDORS"):
        return None
    try:
        entries = sorted(f for f in os.listdir(vendor_dir)
                         if f.endswith(".icd"))
    except OSError:
        return None
    good = []
    for f in entries:
        try:
            with open(os.path.join(vendor_dir, f)) as fh:
                lib = fh.read().strip()
        except OSError:
            continue
        if (os.path.exists(lib) if lib.startswith("/") else
                any(os.path.exists(os.path.join(d, lib))
                    for d in ("/usr/lib", "/usr/lib64", "/lib"))):
            good.append(f)
    if not good or len(good) == len(entries):
        return None
    import tempfile
    d = tempfile.mkdtemp(prefix="collatzlab-icd-")
    for f in good:
        try:
            os.symlink(os.path.join(vendor_dir, f), os.path.join(d, f))
        except OSError:
            pass
    os.environ["OCL_ICD_VENDORS"] = d
    return d


def opencl_probe() -> Dict:
    """Report OpenCL GPU availability without requiring it."""
    _sanitize_icd_vendors()
    try:
        import pyopencl as cl  # type: ignore
    except ImportError as exc:
        return {"available": False,
                "reason": f"pyopencl not installed ({exc})",
                "kernel_ready": True}
    try:
        gpus = [d for p in cl.get_platforms()
                for d in p.get_devices(cl.device_type.GPU)]
        if not gpus:
            return {"available": False,
                    "reason": "no OpenCL GPU devices found",
                    "kernel_ready": True}
        d = gpus[0]
        return {"available": True, "device": d.name.strip(),
                "units": d.max_compute_units, "kernel_ready": True}
    except Exception as exc:  # broken driver / empty platform
        return {"available": False, "reason": str(exc), "kernel_ready": True}


def opencl_scan(n_start: int, n_count: int, max_steps: int = 1 << 24,
                chunk: int = 1 << 20) -> Iterator[Tuple[Tuple[int, ...], ...]]:
    """Run the OpenCL kernel over a range, yielding packed tuples in chunks.

    Requires pyopencl + a GPU device (see opencl_probe). Buffers are reused
    per launch so host memory stays constant regardless of range size.
    """
    import numpy as np  # type: ignore
    import pyopencl as cl  # type: ignore
    _sanitize_icd_vendors()
    dev = [d for p in cl.get_platforms()
           for d in p.get_devices(cl.device_type.GPU)][0]
    ctx = cl.Context([dev])
    queue = cl.CommandQueue(ctx)
    prog = cl.Program(ctx, OPENCL_KERNEL).build()
    knl = cl.Kernel(prog, "collatz_scan")   # reused; no per-launch retrieval
    done = 0
    while done < n_count:
        m = min(chunk, n_count - done)
        out = {k: np.zeros(m, dtype) for k, dtype in
               (("peak", np.uint64), ("steps", np.uint32),
                ("peakidx", np.uint32), ("odd", np.uint32),
                ("glide", np.uint32), ("flags", np.uint32))}
        bufs = {k: cl.Buffer(ctx, cl.mem_flags.WRITE_ONLY, a.nbytes)
                for k, a in out.items()}
        knl(queue, (m,), None,
            np.uint64(n_start + done), np.uint64(m),
            np.uint32(max_steps),
            bufs["peak"], bufs["steps"], bufs["peakidx"],
            bufs["odd"], bufs["glide"], bufs["flags"])
        for k, a in out.items():
            cl.enqueue_copy(queue, a, bufs[k])
        queue.finish()
        yield tuple(
            (int(n_start + done + i), int(out["peak"][i]), int(out["steps"][i]),
             int(out["peakidx"][i]), int(out["odd"][i]), int(out["glide"][i]),
             int(out["flags"][i]))
            for i in range(m))
        done += m
def bulk_scan(out_path: str, n_start: int, n_end: int, *,
              backend: str = "auto", max_steps: Optional[int] = None,
              chunk: int = 1 << 20) -> Dict:
    """Compute every start in [n_start, n_end] into a packed binary file.

    backend: 'cpu' (reference fallback), 'opencl' (GPU), or 'auto'.
    """
    probe = opencl_probe()
    use_gpu = backend == "opencl" or (backend == "auto" and probe["available"])
    if backend == "opencl" and not probe["available"]:
        raise RuntimeError(f"OpenCL unavailable: {probe['reason']}")
    guard = max_steps if max_steps is not None else (1 << 24)
    t0 = time.time()
    rows = 0
    with open(out_path, "wb") as fh:
        if use_gpu:
            chunks = opencl_scan(n_start, n_end - n_start + 1,
                                 max_steps=guard, chunk=chunk)
        else:
            def _cpu_chunks():  # CPU: mirror the kernel's chunking
                done = 0
                total = n_end - n_start + 1
                while done < total:
                    m = min(chunk, total - done)
                    yield tuple(kernel_row(n_start + done + i, guard)
                                for i in range(m))
                    done += m
            chunks = _cpu_chunks()
        for batch in chunks:
            fh.write(b"".join(PACKED.pack(*row) for row in batch))
            rows += len(batch)
    elapsed = time.time() - t0
    return {"rows": rows, "path": out_path,
            "size": os.path.getsize(out_path),
            "backend": "opencl" if use_gpu else "cpu",
            "device": probe.get("device") if use_gpu else None,
            "elapsed": elapsed,
            "rate": rows / elapsed if elapsed else 0.0}


def _pipeline_scanner(queue, n_start: int, n_end: int, chunk_rows: int,
                      backend: str, workdir: str) -> None:
    """Child process: scan chunk files and hand them to the importer."""
    try:
        a = n_start
        while a <= n_end:
            b = min(a + chunk_rows - 1, n_end)
            out = os.path.join(workdir, f"scan_{a}_{b}.bin")
            info = bulk_scan(out, a, b, backend=backend)
            queue.put(("chunk", a, b, out, info))
            a = b + 1
        queue.put(("done",))
    except Exception as exc:
        queue.put(("error", repr(exc)))


def bulk_pipeline(db_path: str, n_start: int, n_end: int, *,
                  chunk_rows: int = 250_000_000, backend: str = "auto",
                  workdir: Optional[str] = None,
                  batch_rows: int = 250_000) -> Dict:
    """Scan and import a range with the two stages overlapped.

    While chunk i is imported into the database, chunk i+1 is scanned to
    a packed file - the serial alternation of separate bulk-scan /
    bulk-import commands leaves the GPU idle during every import, while
    overlapped the pipeline rate approaches max(scan, import) instead of
    their harmonic bound.  At most one packed file waits on disk (bounded
    queue); files are deleted after import.  The scanner runs in a child
    process so its OpenCL context never shares the parent's address
    space.  Chunk imports use INSERT OR REPLACE, so overlap order is
    irrelevant to correctness.  Callers running from a script under
    forkserver/spawn need the standard ``if __name__ == "__main__":``
    guard (the ``python -m collatzlab`` entry point already has one).
    """
    import multiprocessing as mp
    from queue import Empty
    workdir = workdir or (os.path.dirname(os.path.abspath(db_path)) or ".")
    os.makedirs(workdir, exist_ok=True)
    queue = mp.Queue(maxsize=1)
    scanner = mp.Process(target=_pipeline_scanner,
                         args=(queue, n_start, n_end, chunk_rows,
                               backend, workdir))
    scanner.start()
    chunks: List[Dict] = []
    t0 = time.time()
    try:
        while True:
            try:
                msg = queue.get(timeout=1.0)
            except Empty:
                if not scanner.is_alive():
                    raise RuntimeError(
                        "pipeline scanner died unexpectedly")
                continue
            if msg[0] == "done":
                break
            if msg[0] == "error":
                raise RuntimeError(f"pipeline scanner failed: {msg[1]}")
            _, a, b, path, sinfo = msg
            iinfo = bulk_import(db_path, path, batch_rows=batch_rows)
            os.remove(path)
            chunks.append({"start": a, "end": b, "scan": sinfo,
                           "import": iinfo})
    finally:
        scanner.join()
    rows = sum(c["import"]["rows"] for c in chunks)
    elapsed = time.time() - t0
    return {"rows": rows, "chunks": chunks, "elapsed": elapsed,
            "rate": rows / elapsed if elapsed else 0.0, "db": db_path}


def _to_db_row(rec: Tuple[int, ...]) -> Tuple:
    start, peak, steps, peak_idx, odd, glide, flags = rec
    resolved = flags == FLAG_RESOLVED
    return (start,
            steps if resolved else None,
            peak, peak_idx, odd,
            (None if glide == GLIDE_NONE else glide),
            None if resolved else flags)


def bulk_import(db_path: str, packed_path: str, *,
                batch_rows: int = 250_000, replace: bool = True) -> Dict:
    """Stream a packed binary file into a collatzlab database.

    Rows are written in large single-transaction batches - the bulk path
    that avoids per-row overhead. ``replace=False`` uses INSERT OR IGNORE.
    """
    from .storage import open_db
    conn = open_db(db_path)
    stmt = ("INSERT OR REPLACE INTO sequences"
            " (start, steps, peak, peak_index, odd_steps, glide, guard_hit)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)") if replace else (
        "INSERT OR IGNORE INTO sequences"
        " (start, steps, peak, peak_index, odd_steps, glide, guard_hit)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)")
    t0 = time.time()
    rows = 0
    read = batch_rows * RECORD_BYTES
    with open(packed_path, "rb") as fh:
        while True:
            data = fh.read(read)
            if not data:
                break
            batch = [_to_db_row(r) for r in PACKED.iter_unpack(data)]
            conn.executemany(stmt, batch)
            conn.commit()
            rows += len(batch)
    conn.close()
    elapsed = time.time() - t0
    return {"rows": rows, "elapsed": elapsed,
            "rate": rows / elapsed if elapsed else 0.0,
            "db": db_path}
