# test-suite: unit order=47
"""Native-operation integration contract (docs/NATIVE-OP-INTEGRATION-POINTS.md).

Locks the SPIN integration points that a bare "does it compile" test cannot see:
the presentation snapshot switch (lesson_ir) and the frame-morph classification (film),
plus the promise that the doc's integration-point table matches the real engine.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
DOC = ROOT / "docs" / "NATIVE-OP-INTEGRATION-POINTS.md"
COURSE = ROOT / "courses" / "tap" / "tap.json"


def load_ir():
    """Compile the faucet course in-process (no Blender) and return lesson_ir/film-free data."""
    sys.path.insert(0, str(ENGINE))
    sys.argv = [sys.argv[0], "--", str(COURSE)]
    import lesson_ir  # noqa: E402  (imports scene, which compiles the course from argv)
    return lesson_ir


class SpinPresentationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ir = load_ir()
        cls.k = next(i for i, s in enumerate(cls.ir.S) if s["op"] == "SPIN")

    def test_snapshot_keeps_profile_then_commits_sweep(self):
        snap = self.ir.snapshot
        self.assertEqual(snap(self.k, 0.0), self.k)      # starting profile stays on screen
        self.assertEqual(snap(self.k, 0.5), self.k)
        self.assertEqual(snap(self.k, 0.84), self.k)
        self.assertEqual(snap(self.k, 0.85), self.k + 1)  # swept result commits near the end
        self.assertEqual(snap(self.k, 1.5), self.k + 1)

    def test_spin_step_has_cue_timeline_covering_the_sweep(self):
        step = self.ir.S[self.k]
        keys = step["keys"].split(" → ")
        self.assertGreaterEqual(len(keys), 6)
        self.assertIn("关闭 Use Duplicates", keys)
        self.assertGreaterEqual(self.ir.duration("SPIN"), 4.0)


class SpinFrameClassificationTest(unittest.TestCase):
    def test_film_treats_spin_as_morph_free(self):
        src = (ENGINE / "film.py").read_text(encoding="utf-8")
        line = next(l for l in src.splitlines() if l.startswith("NO_MORPH_OPS="))
        self.assertIn("'SPIN'", line)


class IntegrationPointsDocTest(unittest.TestCase):
    def setUp(self):
        self.text = DOC.read_text(encoding="utf-8")

    def test_doc_lists_every_engine_file_that_mentions_spin(self):
        listed = set(re.findall(r"`engine/([a-z_]+\.py)`", self.text))
        for part in re.findall(r"`engine/([a-z_]+\.py)`", self.text):
            self.assertTrue((ENGINE / part).is_file(), part)
        actual = {p.name for p in ENGINE.glob("*.py") if "SPIN" in p.read_text(encoding="utf-8")}
        # lesson_ir.py holds the snapshot switch; every other file must be documented
        missing = {name for name in actual if name not in listed}
        self.assertEqual(missing, set(), f"undocumented SPIN integration points: {sorted(missing)}")
        self.assertIn("lesson_ir.py", listed)
        self.assertIn("mesh_ops.py", listed)

    def test_doc_keeps_no_framework_decision(self):
        self.assertIn("不引入 `OperationSpec`", self.text)
        self.assertIn("7 个接入点", self.text)


if __name__ == "__main__":
    unittest.main()