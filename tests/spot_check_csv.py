import csv
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab.engine import CollatzEngine  # noqa: E402

rows = {}
want = {1, 27, 97, 235, 871, 6171, 77031}
with open("collatz_data.csv", newline="") as fh:
    rd = csv.reader(fh)
    next(rd)
    for f in rd:
        n = int(f[0])
        if n in want:
            rows[n] = (int(f[1]), int(f[2]), int(f[3]), int(f[4]))
        if n > 80000:
            break

e = CollatzEngine()
ok = True
for n, exp in sorted(rows.items()):
    r = e.compute(n)
    got = (r.steps, r.peak, r.odd_steps, r.even_steps)
    match = got == exp
    ok = ok and match
    print("n=%6d: csv=%-22s engine=%-22s %s"
          % (n, exp, got, "MATCH" if match else "MISMATCH"))
print("ALL MATCH - engine agrees with legacy ground truth"
      if ok else "FAILURES FOUND")
