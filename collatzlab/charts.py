"""Chart generation via matplotlib (optional dependency).

All charts are written as PNG files with the same dark style as the original
prototype scripts. If matplotlib is unavailable, callers get
:class:`ChartsUnavailable` and can fall back to the text report.
"""
from __future__ import annotations

import math
import os
from typing import Dict, List


class ChartsUnavailable(RuntimeError):
    pass


def _plt():
    try:
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib import pyplot as plt
        return plt
    except ImportError as exc:  # pragma: no cover
        raise ChartsUnavailable(f"matplotlib not available: {exc}")


def generate_all(conn, results: List[Dict], outdir: str) -> List[str]:
    """Render every chart possible from the analysis results. Returns paths."""
    plt = _plt()
    os.makedirs(outdir, exist_ok=True)
    data = {r["name"]: r.get("data", {}) for r in results}
    plt.style.use("dark_background")
    written: List[str] = []
    for fn in (_histogram, _champions, _delay_records, _peak_ratio, _benford,
               _residue, _glide_residue, _terras, _glide_decay, _tail_decomp,
               _walk_val, _champ_ext, _syracuse, _scatter,
               _class_walk_val, _class_walk_pop,
               _res_autocorr, _res_profile):
        try:
            path = fn(plt, conn, data, outdir)
        except Exception:
            continue
        if path:
            written.append(path)
    return written


def _save(plt, fig, outdir: str, name: str) -> str:
    path = os.path.join(outdir, name)
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path
def _histogram(plt, conn, data, outdir):
    d = data.get("distribution", {})
    if not d.get("hist_counts"):
        return None
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.bar(d["hist_centers"], d["hist_counts"],
           width=d["hist_width"] * 0.92, color="cyan", alpha=0.8)
    ax.set_title("Distribution of total stopping times", fontsize=14)
    ax.set_xlabel("total steps to reach 1")
    ax.set_ylabel("number of starting values")
    return _save(plt, fig, outdir, "histogram_stopping_time.png")


def _champions(plt, conn, data, outdir):
    d = data.get("records", {})
    champs = d.get("stopping_time", [])
    if not champs:
        return None
    xs = [c[0] for c in champs]
    ys = [c[1] for c in champs]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(xs, ys, marker="o", color="gold", linewidth=1.5, markersize=5)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_title("Stopping-time champions (record setters)", fontsize=14)
    ax.set_xlabel("starting number n")
    ax.set_ylabel("total steps (new record)")
    return _save(plt, fig, outdir, "champions_stopping_time.png")


def _delay_records(plt, conn, data, outdir):
    d = data.get("delay_records", {})
    classes = d.get("classes", {})
    if not classes:
        return None
    ds = sorted(int(k) for k in classes)
    best = []
    for k in ds:
        entry = classes[str(k)] if str(k) in classes else classes[k]
        best.append(entry[0][1])  # champion steps
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(ds, best, marker="o", color="gold", linewidth=2)
    ax.set_yscale("log")
    ax.set_title("Hardest number per digit length (champion stopping time)",
                 fontsize=14)
    ax.set_xlabel("digits in starting number")
    ax.set_ylabel("total steps of the class champion (log scale)")
    ax.set_xticks(ds)
    return _save(plt, fig, outdir, "delay_records.png")


def _peak_ratio(plt, conn, data, outdir):
    d = data.get("distribution", {})
    if not d.get("ratio_counts"):
        return None
    labels = [f"{e / 10:.1f}" for e in d["ratio_edges"]]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.bar(labels, d["ratio_counts"], color="magenta", alpha=0.8)
    ax.set_title("Peak excursion ratio (peak / start)", fontsize=14)
    ax.set_xlabel("ratio (tenths; last bin is 6.0x+)")
    ax.set_ylabel("number of starting values")
    return _save(plt, fig, outdir, "peak_ratio.png")


def _benford(plt, conn, data, outdir):
    d = data.get("benford", {})
    if not d.get("observed"):
        return None
    digits = list(range(1, 10))
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.bar(digits, [o * 100 for o in d["observed"]],
           color="cyan", alpha=0.7, label="observed peaks")
    ax.plot(digits, [e * 100 for e in d["expected"]], color="gold",
            marker="o", linestyle="dashed", linewidth=2,
            label="Benford's law")
    ax.set_title("Leading digits of peak values vs Benford's law", fontsize=14)
    ax.set_xlabel("leading digit")
    ax.set_ylabel("frequency (%)")
    ax.set_xticks(digits)
    ax.legend()
    return _save(plt, fig, outdir, "benford_peaks.png")
def _residue(plt, conn, data, outdir):
    d = data.get("residue", {})
    moduli = d.get("moduli", [])
    if not moduli:
        return None
    pick = None
    for entry in moduli:
        if entry["modulus"] in (64, 16, 256, 8, 4):
            pick = entry
            if entry["modulus"] == 64:
                break
    if pick is None:
        return None
    residues = [c[0] for c in pick["classes"]]
    means = [c[2] for c in pick["classes"]]
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.bar([str(r) for r in residues], means, color="lime", alpha=0.8)
    ax.set_title(f"Mean stopping time by residue class n mod {pick['modulus']}",
                 fontsize=14)
    ax.set_xlabel(f"n mod {pick['modulus']}")
    ax.set_ylabel("mean total steps")
    return _save(plt, fig, outdir, f"residue_mod{pick['modulus']}.png")


def _terras(plt, conn, data, outdir):
    d = data.get("terras", {})
    fr = d.get("fractions", [])
    if not fr:
        return None
    ks = list(range(1, len(fr) + 1))
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(ks, fr, color="orange", linewidth=2)
    ax.set_title("Terras profile: fraction not yet dropped below start",
                 fontsize=14)
    ax.set_xlabel("step k")
    ax.set_ylabel("fraction with glide > k")
    return _save(plt, fig, outdir, "terras_profile.png")


def _glide_residue(plt, conn, data, outdir):
    d = data.get("glide_residue", {})
    moduli = d.get("moduli", [])
    if not moduli:
        return None
    pick = next((e for e in moduli if e["modulus"] == 64), moduli[-1])
    classes = sorted(pick["classes"].items(), key=lambda kv: kv[0])
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar([str(r) for r, _ in classes],
           [s["mean"] for _, s in classes], color="deepskyblue", alpha=0.85)
    ax.set_title(f"Mean glide by residue class (n mod {pick['modulus']}, "
                 f"R2={pick['r2']:.3f})", fontsize=14)
    ax.set_xlabel("residue class")
    ax.set_ylabel("mean glide tau (steps)")
    return _save(plt, fig, outdir, "glide_by_residue.png")


def _glide_decay(plt, conn, data, outdir):
    d = data.get("terras_decay", {})
    if not d.get("p_emp"):
        return None
    ks = d["ks"]
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(ks, [max(p, 1e-6) for p in d["p_emp"]], color="orange",
            linewidth=2, label="empirical (logged data)")
    ax.plot(ks, [max(p, 1e-6) for p in d["p_model"]], color="cyan",
            linewidth=2, linestyle="--", label="coin-flip model")
    ax.set_yscale("log")
    ax.set_title("Terras tail: P(glide > k) vs the coin-flip model", fontsize=14)
    ax.set_xlabel("k steps")
    ax.set_ylabel("fraction with glide > k (log scale)")
    ax.legend()
    return _save(plt, fig, outdir, "terras_decay.png")


def _tail_decomp(plt, conn, data, outdir):
    d = data.get("tail_decomposition", {})
    per_mod = d.get("per_mod") or []
    if not per_mod:
        return None
    entry = next((e for e in per_mod if e["modulus"] == 16), per_mod[0])
    classes = entry["classes"]
    fig, ax = plt.subplots(figsize=(10, 6))
    for i, (r, st) in enumerate(sorted(classes.items())):
        tail = st.get("tail") or []
        if not tail:
            continue
        ax.plot([k for k, _ in tail], [max(p, 1e-6) for _, p in tail],
                color=plt.cm.rainbow(i / max(1, len(classes) - 1)),
                linewidth=1, alpha=0.65)
    ks = d.get("ks") or []
    if ks:
        ax.plot(ks, [max(p, 1e-6) for p in d["p_emp"]], color="orange",
                linewidth=2.5, label="empirical aggregate")
        ax.plot(ks, [max(p, 1e-6) for p in d["p_model"]], color="cyan",
                linewidth=2, linestyle="--", label="coin-flip model")
    ax.set_yscale("log")
    ax.set_title(f"Glide tail by residue class (n mod {entry['modulus']}): "
                 "a mixture of geometrics around the model", fontsize=13)
    ax.set_xlabel("k steps")
    ax.set_ylabel("P(glide > k) (log scale)")
    ax.legend()
    return _save(plt, fig, outdir, "tail_decomposition.png")


def _walk_val(plt, conn, data, outdir):
    d = data.get("walk_validation", {})
    bands = d.get("bands") or []
    if not bands:
        return None
    fig, ax = plt.subplots(figsize=(10, 6))
    ku = d.get("k_use", 160)
    for i, e in enumerate(bands):
        ks = list(range(1, ku + 1))
        ax.plot(ks, [max(p, 1e-6) for p in e["tail"][:ku]],
                color=plt.cm.viridis(i / max(1, len(bands) - 1)),
                linewidth=1.2, alpha=0.8,
                label=f"empirical 1e{e['digits'] - 1}..1e{e['digits']}")
    ks = list(range(1, ku + 1))
    ax.plot(ks, [max(p, 1e-6) for p in d["m0"]["tail"][:ku]],
            color="cyan", linewidth=2, linestyle="--", label="M0 coin-flip")
    ax.plot(ks, [max(p, 1e-6) for p in d["m1"]["tail"][:ku]],
            color="gray", linewidth=2, linestyle=":", label="M1 iid measured")
    ax.plot(ks, [max(p, 1e-6) for p in d["m2"]["tail"][:ku]],
            color="white", linewidth=2.5, label="M2 correlated")
    ax.set_yscale("log")
    ax.set_title("Walk validation: glide tails vs the random-walk models",
                 fontsize=13)
    ax.set_xlabel("k steps")
    ax.set_ylabel("P(glide > k) (log scale)")
    ax.legend(fontsize=8)
    return _save(plt, fig, outdir, "walk_validation.png")


def _champ_ext(plt, conn, data, outdir):
    d = data.get("champion_extremes", {})
    champs = d.get("champs") or []
    if not champs:
        return None
    fit = d.get("fit", {})
    fig, ax = plt.subplots(figsize=(10, 6))
    xs = [math.log2(a) for a, _ in champs]
    ys = [t for _, t in champs]
    ax.scatter(xs, ys, color="orange", s=36, zorder=3,
               label="champions (record setters)")
    if fit.get("slope_pop"):
        line = [fit["slope_pop"] * x + fit["intercept"] for x in xs]
        ax.plot(xs, line, color="cyan", linewidth=1.5,
                label=f"population trend ({fit['slope_pop']:.2f}/doubling)")
    if fit.get("slope_model") and fit.get("slope_pop"):
        m = [fit["slope_model"] * x + fit["intercept"] for x in xs]
        ax.plot(xs, m, color="white", linewidth=1.2, linestyle="--",
                label=f"walk model ({fit['slope_model']:.2f}/doubling)")
    ax.set_title("Champions vs extreme-value predictions", fontsize=14)
    ax.set_xlabel("log2(start)")
    ax.set_ylabel("total stopping time T")
    ax.legend()
    return _save(plt, fig, outdir, "champion_extremes.png")


def _syracuse(plt, conn, data, outdir):
    d = data.get("syracuse", {})
    kc = d.get("k_counts", {})
    if not kc:
        return None
    ks = sorted(int(k) for k in kc)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.bar([str(k) for k in ks],
           [kc[str(k)] if str(k) in kc else kc[k] for k in ks],
           color="salmon", alpha=0.85)
    ax.set_title("Syracuse compression: halving-run length after each 3n+1",
                 fontsize=14)
    ax.set_xlabel("k (times divided by 2)")
    ax.set_ylabel("count")
    return _save(plt, fig, outdir, "syracuse_k.png")


def _scatter(plt, conn, data, outdir):
    d = data.get("overview", {})
    if not d.get("n"):
        return None
    q = max(1, int(4096 * min(1.0, 5000 / d["n"])))
    rows = conn.execute(
        f"SELECT start, steps FROM sequences WHERE guard_hit IS NULL"
        f" AND (start * 2654435761) % 4096 < {q} LIMIT 5000"
    ).fetchall()
    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.scatter([r["start"] for r in rows], [r["steps"] for r in rows],
               s=4, alpha=0.35, color="white")
    ax.set_xscale("log")
    ax.set_title("Stopping time vs starting number (sample)", fontsize=14)
    ax.set_xlabel("starting number n (log scale)")
    ax.set_ylabel("total steps to reach 1")
    return _save(plt, fig, outdir, "scatter_steps_vs_n.png")


def _class_walk_plot(plt, d, outdir, fname, title):
    """Aggregate M2/M3/M4 tails vs empirical + top-class panel."""
    emp = d.get("emp") or []
    if not emp:
        return None
    ku = d.get("k_use", 160)
    ks = list(range(1, ku + 1))
    rows = sorted(d.get("rows") or [], key=lambda x: -x["mean"])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 5.5))
    ax1.plot(ks, [max(p, 1e-9) for p in emp[:ku]], color="orange",
             linewidth=2.5, label="empirical")
    for model, color, style, label in (
            ("m2", "cyan", "--", "M2 correlated (flat)"),
            ("m3", "gray", ":", "M3 class mixture"),
            ("m4", "white", "-", "M4 residue automaton")):
        vals = d.get(model) or []
        if vals:
            ax1.plot(ks, [max(p, 1e-9) for p in vals[:ku]], color=color,
                     linestyle=style, linewidth=2, label=label)
    ax1.set_yscale("log")
    ax1.set_title(f"{title}: aggregate glide tail", fontsize=13)
    ax1.set_xlabel("k steps")
    ax1.set_ylabel("P(glide > k) (log scale)")
    ax1.legend()
    for x in rows[:3]:
        c = x["class"]
        ax2.plot(ks, [max(p, 1e-9) for p in x["emp"][:ku]],
                 linewidth=2, label=f"empirical class {c}")
        ax2.plot(ks, [max(p, 1e-9) for p in x["m4"][:ku]],
                 linestyle="--", linewidth=1.6,
                 label=f"M4 class {c}")
    ax2.set_yscale("log")
    ax2.set_title("heaviest classes: M4 vs empirical", fontsize=13)
    ax2.set_xlabel("k steps")
    ax2.set_ylabel("P(glide > k) (log scale)")
    ax2.legend()
    return _save(plt, fig, outdir, fname)


def _class_walk_val(plt, conn, data, outdir):
    d = data.get("class_walk_validation", {})
    return _class_walk_plot(plt, d, outdir, "class_walk_validation.png",
                            "Class-conditioned walk (M3+M4)")


def _class_walk_pop(plt, conn, data, outdir):
    d = data.get("class_walk_population", {})
    return _class_walk_plot(plt, d, outdir, "class_walk_population.png",
                            "Population walk validation (M3+M4)")


def _res_autocorr(plt, conn, data, outdir):
    d = data.get("residue_spectrum", {})
    auto = (d.get("chain") or {}).get("autocorr") or []
    if not auto:
        return None
    lad = d.get("ladder") or {}
    ks = list(range(len(auto)))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    law = lad.get("law") or [(-0.5) ** k for k in ks]
    ax.plot(ks, law, color="white", linewidth=2.5,
            label="(-1/2)^k (exact chain law)")
    ax.plot(ks, auto, color="cyan", linestyle="none", marker="o",
            markersize=5, label="chain a(k)")
    emp = lad.get("emp") or []
    if emp:
        ax.plot(ks[:len(emp)], emp, color="orange", linewidth=1.5,
                marker="s", markersize=4, label="empirical (3n+1)")
    ax.axhline(0.0, color="gray", linewidth=0.8)
    ax.set_title("Direction autocorrelation: the (-1/2)^k ladder",
                 fontsize=13)
    ax.set_xlabel("lag k")
    ax.set_ylabel("centered parity autocorrelation a(k)")
    ax.legend()
    return _save(plt, fig, outdir, "residue_autocorr.png")


def _res_profile(plt, conn, data, outdir):
    d = data.get("residue_spectrum", {})
    rows = sorted(d.get("rows") or [], key=lambda x: -x["mean"])
    if not rows:
        return None
    top = rows[:3]
    fig, axes = plt.subplots(1, len(top), figsize=(5 * len(top), 4.5),
                             sharey=True)
    if len(top) == 1:
        axes = [axes]
    for ax, x in zip(axes, top):
        ks = list(range(1, len(x["emp"]) + 1))
        ax.plot(ks, x["emp"], color="orange", linewidth=2,
                label="empirical")
        ax.plot(ks, x["flat"], color="gray", linestyle=":", linewidth=1.8,
                label="flat (prefix + p_up)")
        ax.plot(ks, x["m4"], color="white", linestyle="--", linewidth=1.6,
                label="M4 automaton")
        ax.set_title(f"class {x['class']}", fontsize=12)
        ax.set_xlabel("step k")
    axes[0].set_ylabel("P(up at step k | alive)")
    axes[0].legend()
    fig.suptitle("Surviving walk's up-fraction: flat law vs the M4 "
                 "automaton", fontsize=13)
    return _save(plt, fig, outdir, "residue_up_profile.png")


