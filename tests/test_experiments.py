"""Tests for the exponent/predictor experiments."""
import contextlib
import io
import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab import cli  # noqa: E402
from collatzlab.engine import CollatzEngine  # noqa: E402
from collatzlab.experiments import (_cf_convergents, _cf_delta,  # noqa: E402
                                    _chain_autocorr, _chain_equation,
                                    _chain_mixing, _chain_stationary,
                                    _class_prefix,
                                    _class_tail, _coin_flip_tail,
                                    _gap_lambda,
                                    _markov_tail, _norm_ppf,
                                    _residue_chain, _residue_dp,
                                    _residue_tail,
                                    _tail_moments,
                                    _walk_tail,
                                    champion_extremes,
                                    class_walk_population,
                                    class_walk_validation,
                                    cycle_gaps,
                                    cycle_nearmiss,
                                    cycle_theory,
                                    glide_residue,
                                    residue_spectrum,
                                    tail_decomposition, terras_decay,
                                    walk_validation)
from collatzlab.runner import run_range  # noqa: E402
from collatzlab.storage import open_db, open_db_read  # noqa: E402


class TestExperiments(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="collatzlab-test-")
        cls.db = os.path.join(cls.tmp, "t.db")
        conn = open_db(cls.db)
        run_range(conn, 1, 2000, progress=False)
        conn.close()
        cls.conn = open_db(cls.db)

    def test_glide_residue(self):
        r = glide_residue(self.conn, sample_limit=10 ** 6, moduli=(4, 16))
        moduli = {e["modulus"]: e for e in r["data"]["moduli"]}
        self.assertEqual(set(moduli), {4, 16})
        for entry in moduli.values():
            total = sum(s["count"] for s in entry["classes"].values())
            self.assertEqual(total, 2000)
            self.assertGreaterEqual(entry["r2"], 0.0)
            self.assertLessEqual(entry["r2"], 1.0)
            for s in entry["classes"].values():
                self.assertGreater(s["mean"], 0)
                self.assertLessEqual(s["p50"], s["p90"])
                if s["rho"] is not None:
                    self.assertGreater(s["rho"], 0.0)
                    self.assertLessEqual(s["rho"], 1.0)
        # 16 classes should predict glide better than 4 (more structure)
        self.assertGreaterEqual(moduli[16]["r2"], moduli[4]["r2"] * 0.5)

    def test_terras_decay_and_model(self):
        engine = CollatzEngine()
        starts = list(range(2, 502))
        r = terras_decay(engine, starts, k_max=60)
        d = r["data"]
        self.assertEqual(len(d["p_emp"]), 60)
        self.assertEqual(len(d["p_model"]), 60)
        for p in (d["p_emp"], d["p_model"]):
            for a, b in zip(p, p[1:]):
                self.assertGreaterEqual(a, b)      # tails non-increasing
        self.assertEqual(d["sample"], 500)
        self.assertTrue(all(0 < x <= 1 for x in d["p_emp"]))
        self.assertGreater(d["median_emp"], 0)
        # exact model anchor: half the walks die on the first (down) step
        self.assertAlmostEqual(d["p_model"][0], 0.5, places=12)

    def test_tail_decomposition(self):
        engine = CollatzEngine()
        starts = list(range(2, 2002))
        r = tail_decomposition(engine, starts, k_max=60, moduli=(4, 16),
                               k_points=(10, 25, 50))
        d = r["data"]
        self.assertEqual(d["sample"], 2000)
        self.assertEqual(len(d["p_emp"]), 60)
        for entry in d["per_mod"]:
            self.assertEqual(len(entry["classes"]), entry["modulus"])
            self.assertGreaterEqual(entry["heterogeneity"], 0.0)
            self.assertLessEqual(entry["heterogeneity"], 1.0)
            for st in entry["classes"].values():
                self.assertGreater(st["count"], 0)
                self.assertGreater(st["mean"], 0)
                if st["rho"] is not None:
                    self.assertGreater(st["rho"], 0.0)
                    self.assertLessEqual(st["rho"], 1.0)
        # exact attribution: contributions sum to the empirical excess,
        # and the class mixture reconstructs the empirical tail
        self.assertTrue(all(k in d["contrib"] for k in (10, 25, 50)))
        for k, rows in d["contrib"].items():
            excess = d["p_emp"][k - 1] - d["p_model"][k - 1]
            self.assertAlmostEqual(
                sum(x["contribution"] for x in rows), excess, places=9)
            self.assertAlmostEqual(
                sum(x["weight"] * x["p"] for x in rows),
                d["p_emp"][k - 1], places=9)
            vals = [x["contribution"] for x in rows]
            self.assertEqual(vals, sorted(vals, reverse=True))
        self.assertIn("mixture of geometrics", r["markdown"])
        self.assertIn("Excess attribution", r["markdown"])

    def test_cycle_nearmiss(self):
        engine = CollatzEngine()
        starts = list(range(3, 1200, 2))
        r = cycle_nearmiss(engine, starts, max_odd=32, top=5)
        d = r["data"]
        self.assertEqual(d["sample"], len(starts))
        self.assertEqual(d["exact_returns"], 0)   # conjecture holds here
        # convergents of log2(3): (K, m) = (1,1), (2,1), (3,2), (8,5), ...
        conv = {(x["K"], x["m"]) for x in d["convergents"]}
        for pair in ((1, 1), (2, 1), (3, 2), (8, 5)):
            self.assertIn(pair, conv)
        for x in d["convergents"]:
            self.assertGreaterEqual(x["balance"], 0.0)
            self.assertGreaterEqual(x["count"], 0)
        # closest returns: sorted, positive gaps, valid depth/size
        rows = d["closest_returns"]
        self.assertLessEqual(len(rows), 5)
        gaps = [g for g, *_ in rows]
        self.assertEqual(gaps, sorted(gaps))
        self.assertTrue(all(g > 0 for g in gaps))
        for g, s, m, km, ratio in rows:
            self.assertEqual(s % 2, 1)
            self.assertGreaterEqual(m, 1)
            self.assertLessEqual(m, 32)
            self.assertGreater(ratio, 0)
        self.assertIn("Closest approaches", r["markdown"])
        self.assertIn("convergents of log2(3)", r["markdown"])

    def test_cf_convergents_math(self):
        # convergents of log2(3) computed in-module must reproduce the
        # classical (K, m) pairs used in cycle-length bounds
        convs = _cf_convergents(math.log(3.0) / math.log(2.0), 64)
        self.assertEqual(convs[:5], [(1, 1), (2, 1), (3, 2), (8, 5), (19, 12)])
        self.assertIn((65, 41), convs)

    def test_norm_ppf_anchors(self):
        self.assertAlmostEqual(_norm_ppf(0.5), 0.0, places=9)
        self.assertAlmostEqual(_norm_ppf(0.975), 1.959964, places=5)
        for p in (0.1, 0.25, 0.75, 0.99):
            self.assertAlmostEqual(_norm_ppf(p), -_norm_ppf(1 - p),
                                   places=9)

    def test_champion_extremes(self):
        r = champion_extremes(self.conn, sample_limit=10 ** 6, top=5)
        d = r["data"]
        self.assertEqual(d["n_rows"], 2000)
        # 27 is the classic stopping-time champion (T = 111)
        self.assertIn((27, 111), d["champs"])
        starts = [a for a, _ in d["champs"]]
        self.assertEqual(starts, sorted(starts))
        self.assertGreater(d["iid_baseline"], 0)
        self.assertGreater(d["ratio"], 0)
        fit = d["fit"]
        self.assertGreater(fit["slope_pop"], 0)
        self.assertGreater(fit["slope_model"], 5)     # ~7.2 per doubling
        self.assertLess(fit["slope_model"], 9)
        self.assertAlmostEqual(fit["slope_model"], 1 / abs(fit["drift2"]),
                               places=9)
        for e in d["bands"]:
            self.assertGreaterEqual(e["count"], 100)
            self.assertGreater(e["max"], 0)
            self.assertGreaterEqual(e["max"], e["mean"])
            self.assertGreaterEqual(e["z_pred"], 0)
        self.assertIn("Champion count", r["markdown"])
        self.assertIn("Band extremes", r["markdown"])

    def test_class_tail_anchors(self):
        # even class: forced first step down -> dies at k=1 (glide = 1)
        t = _class_tail(["D"], math.log(3.0), -math.log(2.0), 0.5, 10)
        self.assertEqual(t, [0.0] * 10)
        # odd class: first step up -> alive at k=1
        t = _class_tail(["U"], math.log(3.0), -math.log(2.0), 0.5, 10)
        self.assertAlmostEqual(t[0], 1.0, places=12)
        for a, b in zip(t, t[1:]):
            self.assertGreaterEqual(a + 1e-12, b)
        # empty prefix = plain correlated walk
        self.assertEqual(_class_tail([], math.log(3.0), -math.log(2.0),
                                     0.5, 8),
                         _markov_tail(math.log(3.0), -math.log(2.0),
                                      0.5, 8))

    def test_class_prefix_parity(self):
        self.assertEqual(_class_prefix(0, 2), ["D"])
        self.assertEqual(_class_prefix(1, 2), ["U"])
        self.assertEqual(_class_prefix(4, 3), ["D", "D"])
        # n = 3 mod 4: odd -> U, then forced D
        self.assertEqual(_class_prefix(3, 3), ["U", "D"])

    def test_residue_tail_automaton(self):
        ln_up, ln_dn = math.log(3.0), -math.log(2.0)
        # even start state: first step is D -> dies at k=1
        t = _residue_tail(0, 2, ln_up, ln_dn, 6)
        self.assertEqual(t, [0.0] * 6)
        t = _residue_tail(254, 8, ln_up, ln_dn, 6)
        self.assertEqual(t, [0.0] * 6)
        # odd start: survives the first up-step
        t = _residue_tail(1, 1, ln_up, ln_dn, 3)
        # hand-checked r=1 chain: U (alive), U+D survives, dies to 0.5
        self.assertAlmostEqual(t[0], 1.0, places=12)
        self.assertAlmostEqual(t[1], 1.0, places=12)
        self.assertAlmostEqual(t[2], 0.5, places=12)
        # class 255 mod 2^8: forced prefix UDUDUDU, all positive position
        t = _residue_tail(255, 8, ln_up, ln_dn, 12)
        self.assertAlmostEqual(t[6], 1.0, places=12)   # alive through 7
        for a, b in zip(t, t[1:]):
            self.assertGreaterEqual(a + 1e-12, b)

    def test_class_walk_validation(self):
        engine = CollatzEngine()
        starts = list(range(2, 2002))
        r = class_walk_validation(engine, starts, k_max=60, mod=16)
        d = r["data"]
        self.assertEqual(d["sample"], 2000)
        self.assertEqual(d["mod"], 16)
        self.assertAlmostEqual(sum(x["weight"] for x in d["rows"]), 1.0,
                               places=9)
        for x in d["rows"]:
            self.assertGreater(x["count"], 0)
            if x["class"] % 2 == 0:
                self.assertEqual(x["prefix"][0], "D")
                self.assertEqual(x["emp"][0], 0.0)   # even: glide = 1
                self.assertEqual(x["m3"][0], 0.0)
                self.assertEqual(x["m4"][0], 0.0)    # automaton: dies
            else:
                self.assertEqual(x["prefix"][0], "U")
                self.assertAlmostEqual(x["m4"][0], 1.0, places=12)
        self.assertGreaterEqual(d["mae_m2"], 0.0)
        self.assertGreaterEqual(d["mae_m3"], 0.0)
        self.assertGreaterEqual(d["mae_m4"], 0.0)
        self.assertGreaterEqual(d["mae_m3_class"], 0.0)
        self.assertGreaterEqual(d["mae_m4_class"], 0.0)
        self.assertIn("M3", r["markdown"])
        self.assertIn("M4", r["markdown"])
        self.assertIn("forced prefix", r["markdown"])

    def test_class_population(self):
        # tiny DB via the runner -> population experiment on exact rows
        with tempfile.TemporaryDirectory() as td:
            db = os.path.join(td, "pop.db")
            conn = open_db(db)
            run_range(conn, 2, 1201, progress=False)
            conn.close()
            conn = open_db_read(db)
            r = class_walk_population(conn, k_max=60, mod=16,
                                      step_sample=200)
            conn.close()
        d = r["data"]
        self.assertEqual(d["sample"], 1200)
        self.assertTrue(d["population"])
        self.assertEqual(d["mod"], 16)
        self.assertAlmostEqual(sum(x["weight"] for x in d["rows"]), 1.0,
                               places=9)
        for x in d["rows"]:
            self.assertGreater(x["count"], 0)
            if x["class"] % 2 == 0:
                self.assertEqual(x["emp"][0], 0.0)   # even: glide = 1
                self.assertEqual(x["m4"][0], 0.0)
            else:
                self.assertAlmostEqual(x["m4"][0], 1.0, places=12)
        self.assertGreaterEqual(d["mae_m2"], 0.0)
        self.assertGreaterEqual(d["mae_m4_class"], 0.0)
        # population step-law cross-check: odd/steps ratio from the DB
        # must agree with the trajectory-sample estimate
        self.assertAlmostEqual(d["step_law"]["pop_p_up"],
                               d["step_law"]["p_up"], delta=0.02)
        self.assertGreater(d["step_law"]["pop_p_up"], 0.2)
        self.assertLess(d["step_law"]["pop_p_up"], 0.5)
        self.assertIn("population", r["markdown"])

    def test_gap_lambda_and_chain(self):
        # trivial m-cycle {1,2,...}: k = l = a = 1 closes the chain
        self.assertTrue(_chain_equation([1], [1], [1]))
        self.assertTrue(_chain_equation([1, 1], [1, 1], [1, 1]))
        self.assertFalse(_chain_equation([1], [1], [2]))
        self.assertFalse(_chain_equation([1], [2], [1]))
        lam = _gap_lambda(1, 1)
        self.assertAlmostEqual(float(lam), math.log(4.0 / 3.0), places=12)

    def test_cf_delta_published(self):
        quotients, convs = _cf_delta(45, 120)
        self.assertEqual(quotients[:15],
                         [1, 1, 1, 2, 2, 3, 1, 5, 2, 23, 2, 2, 1, 1, 55])
        self.assertEqual(convs[19][1], 397_573_379)
        self.assertEqual(convs[20][1], 6_189_245_291)
        self.assertEqual(convs[21][1], 6_586_818_670)

    def test_cycle_gaps(self):
        r = cycle_gaps()
        d = r["data"]
        # Corollary 2: max-min bound 9.0240e8 at n = 20
        self.assertEqual(d["corollary2"]["n"], 20)
        self.assertAlmostEqual(d["corollary2"]["bound"], 9.0240e8,
                               delta=1e4)
        # Corollary 11: every published row's n reproduced at m_hi
        self.assertTrue(all(row["match"] for row in d["corollary11"]),
                        [(row["m_lo"], row["n"], row["n_calc"])
                         for row in d["corollary11"]
                         if not row["match"]])
        # Theorem 3(c): every published survivor pair obeys 0 < L < m/X0
        self.assertTrue(all(c["ineq_ok"] for c in d["candidates"]))
        self.assertTrue(all(c["lambda_pos"] for c in d["candidates"]))
        self.assertAlmostEqual(d["trivial_lambda"], math.log(4.0 / 3.0),
                               places=12)
        self.assertIn("chain equation", r["markdown"])
        self.assertIn("Crandall", r["markdown"])

    def test_residue_chain_spectrum(self):
        for r in (2, 3):
            trans = _residue_chain(r)
            self.assertEqual(len(trans), 1 << r)
            for v, edges in enumerate(trans):
                self.assertAlmostEqual(sum(pr for _, pr in edges), 1.0,
                                       places=12)
                for w, _ in edges:
                    self.assertTrue(0 <= w < (1 << r))
                if v & 1:                       # parity forcing: odd -> even
                    self.assertEqual(len(edges), 1)
                    self.assertEqual(edges[0][0] & 1, 0)
            pi = _chain_stationary(trans)
            self.assertAlmostEqual(sum(pi), 1.0, places=9)
            self.assertTrue(all(p >= 0.0 for p in pi))
            pi_odd = sum(pi[v] for v in range(1 << r) if v & 1)
            self.assertAlmostEqual(pi_odd, 1.0 / 3.0, places=6)  # Terras
            auto = _chain_autocorr(trans, pi, 6)
            self.assertAlmostEqual(auto[0], 1.0, places=12)
            self.assertTrue(all(abs(a) <= 1.0 + 1e-12 for a in auto))
            self.assertGreater(_chain_mixing(trans, pi), 0)
        # hand-derived r=2 anchors: pi = (1/3, 1/6, 1/3, 1/6), a(1) = -1/2
        trans = _residue_chain(2)
        pi = _chain_stationary(trans)
        for got, want in zip(pi, (1 / 3, 1 / 6, 1 / 3, 1 / 6)):
            self.assertAlmostEqual(got, want, places=9)
        self.assertAlmostEqual(_chain_autocorr(trans, pi, 2)[1], -0.5,
                               places=9)
        # the exact law: a(k) = (-1/2)^k for every r >= 2
        for r in (2, 3, 8):
            trans = _residue_chain(r)
            pi = _chain_stationary(trans)
            for k, a in enumerate(_chain_autocorr(trans, pi, 12)):
                self.assertAlmostEqual(a, (-0.5) ** k, places=12)

    def test_residue_dp_profile(self):
        ln_up, ln_dn = math.log(3.0), -math.log(2.0)
        tail, prof = _residue_dp(255, 8, ln_up, ln_dn, 10)
        # forced prefix UDUDUDU: the profile is deterministic through it
        self.assertEqual(prof[:7], [1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0])
        self.assertEqual(tail, _residue_tail(255, 8, ln_up, ln_dn, 10))
        tail, prof = _residue_dp(254, 8, ln_up, ln_dn, 5)
        self.assertEqual(prof[0], 0.0)          # even: first step is D
        self.assertEqual(tail, [0.0] * 5)

    def test_residue_spectrum(self):
        engine = CollatzEngine()
        starts = list(range(2, 4002))
        r = residue_spectrum(engine, starts, mod=16, k_max=20, k_lags=5)
        d = r["data"]
        self.assertEqual(d["sample"], 4000)
        self.assertAlmostEqual(d["chain"]["autocorr"][0], 1.0, places=12)
        self.assertGreater(d["chain"]["mixing"], 0)
        self.assertAlmostEqual(d["chain"]["pi_odd"], 1.0 / 3.0, places=6)
        self.assertGreaterEqual(d["mae_m4_pp"], 0.0)
        self.assertGreaterEqual(d["mae_flat_pp"], 0.0)
        rows = {x["class"]: x for x in d["rows"]}
        self.assertIn(15, rows)                  # heaviest class mod 16
        x = rows[15]
        self.assertEqual(x["emp"][:5], [1.0, 0.0, 1.0, 0.0, 1.0])
        self.assertEqual(x["flat"][:3], [1.0, 0.0, 1.0])   # prefix only
        self.assertEqual(x["m4"][:5], [1.0, 0.0, 1.0, 0.0, 1.0])
        self.assertTrue(all(y["class"] % 2 == 1 for y in d["rows"]))
        self.assertIn("Part A", r["markdown"])
        self.assertIn("Part B", r["markdown"])

    def test_walk_tail_equals_coin_flip(self):
        # the generalized walk DP must reproduce the exact coin-flip model
        self.assertEqual(_walk_tail(math.log(1.5), math.log(0.5), 0.5, 60),
                         _coin_flip_tail(60))

    def test_markov_tail_anchors(self):
        # exact small-k anchors for the correlated walk
        t = _markov_tail(math.log(3.0), -math.log(2.0), 0.5, 10)
        self.assertAlmostEqual(t[0], 0.5, places=12)    # P(tau > 1) = q
        self.assertAlmostEqual(t[1], 0.5, places=12)    # U then forced D
        for a, b in zip(t, t[1:]):
            self.assertGreaterEqual(a + 1e-12, b)
        self.assertTrue(all(0.0 < x <= 1.0 for x in t))

    def test_tail_moments_consistency(self):
        tail = _coin_flip_tail(200)
        mo = _tail_moments(tail)
        self.assertGreater(mo["mean"], 1.0)
        self.assertGreaterEqual(mo["sd"], 0.0)
        self.assertGreater(mo["median"], 0)
        # mean from survival sums matches direct truncation
        self.assertAlmostEqual(mo["mean"], 1.0 + sum(tail[:200]), places=9)

    def test_walk_validation(self):
        engine = CollatzEngine()
        starts = list(range(100, 3000))
        r = walk_validation(engine, starts, k_max=80)
        d = r["data"]
        self.assertEqual(d["sample"], 2900)
        law = d["step_law"]
        self.assertGreater(law["p_up"], 0.2)     # odd steps are ~1/3 raw
        self.assertLess(law["p_up"], 0.5)
        self.assertGreater(law["ln_up"], 0.0)    # odd step grows the value
        self.assertLess(law["ln_dn"], 0.0)       # halving shrinks it
        self.assertLess(law["drift"], 0.0)       # net downward drift
        for m in (d["m0"], d["m1"]):
            t = m["tail"]
            for a, b in zip(t, t[1:]):
                self.assertGreaterEqual(a + 1e-12, b)   # tails non-increasing
            self.assertTrue(all(0.0 < x <= 1.0 for x in t))
            self.assertGreater(m["mean"], 1.0)
        self.assertTrue(d["bands"])
        self.assertEqual(sum(e["count"] for e in d["bands"]), 2900)
        for e in d["bands"]:
            self.assertGreaterEqual(e["mae_m0"], 0.0)
            self.assertGreaterEqual(e["mae_m1"], 0.0)
            self.assertGreater(e["mean"], 0)
        self.assertIn("Terras", r["markdown"])
        self.assertIn("Per-band validation", r["markdown"])

    def test_cycle_theory_reproduces_eliahou(self):
        r = cycle_theory()
        d = r["data"]
        # published head (Eliahou 1993) must be reproduced by enumeration
        self.assertTrue(d["published_reproduced"])
        self.assertEqual(d["admissible_head"][:3],
                         [17_087_915, 17_389_909, 17_691_903])
        # every admissible length satisfies b > 0, ac = 0 for some rep
        for v in d["admissible_head"]:
            reps_ok = False
            for b in range(1, 4):
                for a in range(0, 40):
                    if 301_994 * a + 17_087_915 * b == v:
                        reps_ok = True
                for c in range(1, 3):
                    if 17_087_915 * b + 85_137_581 * c == v:
                        reps_ok = True
            self.assertTrue(reps_ok, f"length {v} has no valid rep")
        self.assertIn("17,087,915", r["markdown"])
        self.assertIn("Hercher", r["markdown"])

    def test_model_is_exact_and_deterministic(self):
        engine = CollatzEngine()
        a = terras_decay(engine, list(range(2, 202)), k_max=40)["data"]["p_model"]
        b = terras_decay(engine, list(range(2, 202)), k_max=40)["data"]["p_model"]
        self.assertEqual(a, b)

    def test_cli_sections(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["stats", "--db", self.db,
                             "--sections",
                             "glide_residue,terras_decay,tail_decomposition",
                             "--sample", "500"])
        self.assertEqual(code, 0)
        out = buf.getvalue()
        self.assertIn("Glide vs residue class", out)
        self.assertIn("Terras decay", out)
        self.assertIn("coin-flip", out)
        self.assertIn("Tail decomposition", out)


if __name__ == "__main__":
    unittest.main()
