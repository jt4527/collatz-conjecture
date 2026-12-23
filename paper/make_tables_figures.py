"""Rebuild every table and figure of the paper from the block counts.

Inputs:  data/blocks_3n-1.csv.gz, data/blocks_3n+5.csv.gz
         (one row per block of 10,000 consecutive starts; block k holds
         n = 10000k+1 .. 10000(k+1); columns cycle_<m> count the starts
         whose orbit reaches the cycle with minimum m)
Outputs: tables/*.tex, figures/local_share.pdf, figures/fade.pdf

Usage:   python3 make_tables_figures.py      (needs numpy, pandas, scipy, matplotlib)
"""
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import fsolve
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
(HERE / "tables").mkdir(exist_ok=True)
(HERE / "figures").mkdir(exist_ok=True)

ALPHA = math.log2(1.5)
TMAX = math.log2(1e9)
OCTS = np.arange(23, 30)          # doublings 2^23 .. 2^29 (last one partial)
KS = (12, 41, 53, 94, 106, 147)   # frequencies, cycles per doubling


def load(name):
    df = pd.read_csv(HERE / "data" / f"blocks_{name}.csv.gz")
    return {int(c.split("_")[1]): df[c].to_numpy(float) for c in df.columns if c.startswith("cycle_")}


M, P = load("3n-1"), load("3n+5")
K = len(M[1])
t = np.log2(np.arange(K) * 1e4 + 5000.5)   # log2 of each block's centre


def logbins(c, dt, t0, t1):
    """Share (0..1) of a basin in windows of width dt in log2 n."""
    edges = np.arange(t0, t1 + 1e-12, dt)
    idx = np.digitize(t, edges) - 1
    ok = (idx >= 0) & (idx < len(edges) - 1)
    n = np.bincount(idx[ok], minlength=len(edges) - 1)
    s = np.bincount(idx[ok], weights=c[ok], minlength=len(edges) - 1) / np.maximum(n, 1) / 1e4
    g = n > 0
    return (edges[:-1] + dt / 2)[g], s[g]


def amp(c, k, o, dt):
    """Fourier amplitude (percentage points) at k cycles per doubling in [2^o, 2^(o+1))."""
    tc, f = logbins(c, dt, o, min(o + 1, TMAX))
    d = f - f.mean()
    return 100 * abs(np.mean(d * np.exp(-2j * np.pi * k * tc)) * 2)


def root(k):
    """Root of 1 = e^{-s}/2 + e^{alpha s}/2 nearest 2 pi i k."""
    def F(v):
        s = v[0] + 1j * v[1]
        z = 0.5 * np.exp(-s) + 0.5 * np.exp(ALPHA * s) - 1
        return [z.real, z.imag]
    om = 2 * np.pi * k
    best = None
    for s0 in (-1, -0.5, -0.2, 0, 0.2):
        r, _, ier, _ = fsolve(F, [s0, om], full_output=True)
        if ier == 1 and abs(r[1] - om) < 4 and r[0] < 0.05 and (best is None or abs(r[1] - om) < abs(best[1] - om)):
            best = r
    return best


def merging(c):
    tc, f = logbins(c, 1 / 128, 21.5, TMAX)
    sel = (tc - 1 >= tc[0]) & (tc + ALPHA <= tc[-1])
    pred = 0.5 * np.interp(tc[sel] - 1, tc, f) + 0.5 * np.interp(tc[sel] + ALPHA, tc, f)
    return 100 * f[sel].std(), 100 * (f[sel] - pred).std(), np.corrcoef(f[sel], pred)[0, 1]


def fade(series):
    return 100 * (math.exp(np.polyfit(OCTS, np.log(series), 1)[0]) - 1)


def write(name, rows):
    (HERE / "tables" / f"{name}.tex").write_text("\n".join(rows) + "\n")


roots = {k: root(k) for k in KS}
model = {k: 100 * (math.exp(roots[k][0]) - 1) for k in KS}

write("modes", [f"$1/{k}$ & {k*ALPHA:.3f} & {roots[k][1]:.2f} & {roots[k][0]:+.4f} & {model[k]:+.1f}\\% \\\\" for k in KS])

am = {k: [amp(M[1], k, o, 1 / 512) for o in OCTS] for k in (12, 53, 106)}
rows = [f"$2^{{{o}}}$" + ("$^*$" if o == 29 else "") + " & " + " & ".join(f"{am[k][i]:.2f}" for k in (12, 53, 106)) + " \\\\"
        for i, o in enumerate(OCTS)]
rows += ["\\midrule",
         "measured fade & " + " & ".join(f"{fade(am[k]):+.1f}\\%" for k in (12, 53, 106)) + " \\\\",
         "model fade & " + " & ".join(f"{model[k]:+.1f}\\%" for k in (12, 53, 106)) + " \\\\"]
write("minus_amps", rows)

OSC5 = (1, 19, 23, 187, 347)
a5 = {c: {k: [amp(P[c], k, o, 1 / 1024) for o in OCTS] for k in KS} for c in OSC5}
summed = {k: [sum(a5[c][k][i] for c in OSC5) for i in range(len(OCTS))] for k in KS}
rows = ["model & " + " & ".join(f"{model[k]:+.1f}" for k in KS) + " \\\\", "\\midrule"]
rows += [f"basin {c} & " + " & ".join(f"{fade(a5[c][k]):+.1f}" for k in KS) + " \\\\" for c in OSC5]
rows += ["\\midrule", "combined & " + " & ".join(f"{fade(summed[k]):+.1f}" for k in KS) + " \\\\"]
write("plus5_fades", rows)

rows = []
for name, C, cs in (("$3n-1$", M, (1, 5, 17)), ("$3n+5$", P, OSC5)):
    for c in cs:
        sp, res, r = merging(C[c])
        rows.append(f"{name} & {c} & {sp:.2f} & {res:.2f} & {r:.3f} \\\\")
write("merging", rows)

rows = [f"$3n-1$ & {c} & {int(M[c].sum()):,} & {100*M[c].sum()/1e9:.3f}\\% \\\\".replace(",", "{,}") for c in (1, 5, 17)]
rows += ["\\midrule"]
rows += [f"$3n+5$ & {c} & {int(P[c].sum()):,} & {100*P[c].sum()/1e9:.3f}\\% \\\\".replace(",", "{,}") for c in (1, 5, 19, 23, 187, 347)]
write("shares", rows)

plt.rcParams.update({"font.size": 9, "axes.labelsize": 9, "axes.titlesize": 9, "legend.fontsize": 7,
                     "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.spines.top": False,
                     "axes.spines.right": False, "pdf.fonttype": 42, "savefig.bbox": "tight"})

# Figure 1: local share of the 3n-1 basin of 1 over two doublings
fig, ax = plt.subplots(figsize=(7.08, 2.8), layout="constrained")
tc, f = logbins(M[1], 1 / 512, 26, 28)
ax.plot(tc, 100 * f, lw=0.6, color="#3b5b92", label="share in each window of 1/512 doubling")
ax.axhline(100 * M[1].sum() / 1e9, color="0.35", lw=0.9, ls="--", label=r"share of all starts up to $10^9$")
ax.set_xlabel(r"$\log_2 n$"); ax.set_ylabel("ends in cycle 1 (%)"); ax.set_xlim(26, 28); ax.margins(y=0.04)
fig.legend(loc="outside lower center", ncols=2)
fig.savefig(HERE / "figures" / "local_share.pdf"); plt.close(fig)

# Figure 2: amplitude per doubling against the model's decay rate
fig, axs = plt.subplots(1, 2, figsize=(7.2, 2.7))
cols = {12: "#c0392b", 53: "#2c7fb8", 106: "#1b7f3b"}
mk = {12: "o", 53: "s", 106: "^"}
for k in (12, 53, 106):
    for a_, yy in ((axs[0], np.array(am[k])), (axs[1], np.array(summed[k]))):
        a_.semilogy(OCTS, yy, mk[k], ms=4, color=cols[k], label=f"period 1/{k}")
        a_.semilogy(OCTS, yy[0] * np.exp(roots[k][0] * (OCTS - OCTS[0])), "-", lw=0.8, color=cols[k])
for a_, ttl, letter in zip(axs, (r"$3n-1$, cycle 1", r"$3n+5$, five basins summed"), "ab"):
    a_.set_title(ttl, loc="left"); a_.set_xlabel(r"doubling $2^j$, $j$"); a_.margins(0.06)
    a_.text(-0.18, 1.02, letter, transform=a_.transAxes, fontweight="bold", fontsize=10)
axs[0].set_ylabel("amplitude (pp)")
axs[1].legend(loc="center left", bbox_to_anchor=(1.0, 0.5), frameon=False)
fig.savefig(HERE / "figures" / "fade.pdf"); plt.close(fig)

print("tables and figures written to", HERE)
