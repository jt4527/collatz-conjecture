"""Model code parameterised by map: 3n+1 unchanged (golden), 3n-1 works."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from collatzlab import experiments as X  # noqa: E402
from collatzlab.engine import CollatzEngine  # noqa: E402
from collatzlab.maps import MINUS, STANDARD  # noqa: E402

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data",
                      "golden_models_3n+1.json")
SECTIONS = ("walk_validation", "class_walk_validation", "residue_spectrum")


def norm(obj):
    """JSON-safe form: dict keys -> str, tuples -> lists (floats exact)."""
    if isinstance(obj, dict):
        return {str(k): norm(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [norm(v) for v in obj]
    return obj


# Small settings keep the test fast while running every code path; the
# full-size DP (mod 256, k_max 300) takes minutes.
SMALL = {"walk_validation": {"k_max": 60},
         "class_walk_validation": {"k_max": 60, "mod": 16},
         "residue_spectrum": {"mod": 16, "k_max": 20}}


def build_golden(**kw):
    starts = list(range(2, 5001))
    return {name: norm(getattr(X, name)(CollatzEngine(), starts,
                                        **SMALL[name], **kw)["data"])
            for name in SECTIONS}


class TestExperimentsMaps(unittest.TestCase):
    def test_standard_matches_golden(self):
        with open(GOLDEN) as f:
            golden = json.load(f)
        for kw in ({}, {"amap": STANDARD}):
            got = json.loads(json.dumps(build_golden(**kw)))
            for name in SECTIONS:
                self.assertEqual(got[name], golden[name], (name, kw))

    def test_residue_chain_minus(self):
        self.assertEqual(X._residue_chain(3, amap=MINUS)[1], [(2, 1.0)])

    def test_class_prefix_minus(self):
        self.assertEqual(X._class_prefix(7, 4, amap=MINUS), ["U", "D", "D"])

    def test_minus_sections_finish(self):
        starts = list(range(2, 5001))
        r = X.class_walk_validation(CollatzEngine(amap=MINUS), starts,
                                    **SMALL["class_walk_validation"])
        self.assertGreater(r["data"]["sample"], 0)
        r = X.residue_spectrum(CollatzEngine(amap=MINUS), starts,
                               **SMALL["residue_spectrum"])
        self.assertTrue(r["data"])
        r = X.walk_validation(CollatzEngine(amap=MINUS), starts,
                              **SMALL["walk_validation"])
        self.assertTrue(r["data"])


if __name__ == "__main__":
    unittest.main()
