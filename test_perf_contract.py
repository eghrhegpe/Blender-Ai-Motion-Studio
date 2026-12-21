"""L0 performance contracts + fault-injection TDD for the performance microscope.

    python test_perf_contract.py        # ~5 s, no Blender, no browser

Part 1 verifies that the deterministic operation-count ceilings in perf/contracts.json
hold on the real render pipeline (synthetic fixture, no Blender needed).

Part 2 proves the sentinel actually catches architecture regressions: we inject five
deliberate performance faults and require check_l0() to report the affected scenario:

  1. dropped viewport cache     -> a static frame re-renders and re-uploads the mesh
  2. duplicated full-screen pass -> every frame pays an extra scene render
  3. per-frame history rescan   -> every frame re-scans data()/camera() over all steps
  4. font cache cleared per draw -> fonts are reloaded over and over
  5. snapshot re-parsed per frame-> mesh.json is read and json.loads()'d every frame

Part 3 keeps the budget envelope honest: L0 + L1 hard budgets must stay inside 60 s.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))

import perf_probe as pp  # noqa: E402


class PerfContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="perf-contract-")
        cls.fixture = Path(cls._tmp.name)
        pp.write_fixture(cls.fixture)
        cls.cut, cls.perf = pp.load_cut(cls.fixture)
        import gpu
        import film
        cls.gpu = gpu
        cls.film = film
        cls.contracts = pp.load_contracts()
        cls.baseline = None

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def baseline_results(self):
        if type(self).baseline is None:
            type(self).baseline = pp.run_l0(str(self.fixture))
        return type(self).baseline

    def violations(self, scenario, measured):
        results = {k: v for k, v in self.baseline_results().items() if k != scenario}
        results[scenario] = measured
        return pp.check_l0(results, self.contracts)

    # ---- Part 1: baseline contracts -------------------------------------------------

    def test_baseline_contracts_hold(self):
        self.assertIsNotNone(self.contracts, "perf/contracts.json is missing; run perf_probe --init-contracts")
        results = self.baseline_results()
        violations = pp.check_l0(results, self.contracts)
        self.assertEqual(violations, [], "baseline violates its own op-count ceilings")
        # the fixture must actually exercise the paths we think it does
        self.assertEqual(results["_import"]["snapshot.file_parse"], 1)
        self.assertGreater(results["distinct_frames"]["counters"]["history.scan_steps"], 0)
        self.assertEqual(results["magnifier_frame"]["counters"]["film.magnifier"], 1)

    def test_contracts_cover_all_scenarios_with_targets(self):
        names = set(self.contracts["scenarios"])
        self.assertTrue({"static_shot", "camera_only", "distinct_frames", "hero_frame",
                         "magnifier_frame", "font_warm", "snapshot_frames"} <= names)
        for name, spec in self.contracts["scenarios"].items():
            self.assertIn("targets", spec, name)
            self.assertIn("ceilings", spec, name)

    # ---- Part 2: fault injection ----------------------------------------------------

    def test_fault_reupload_static_mesh_caught(self):
        """Dropping the viewport cache makes a static frame render + upload every time."""
        cut = self.cut
        original = cut.viewport
        cut.viewport = original.__wrapped__  # bypass lru_cache: the injected regression
        try:
            measured = pp.scenario_static_shot(cut, self.perf, frames=5)
        finally:
            cut.viewport = original
        violations = self.violations("static_shot", measured)
        self.assertTrue(any(v.startswith("static_shot") and "gpu.render" in v for v in violations),
                        violations)
        self.assertTrue(any(v.startswith("static_shot") and "gpu.mesh_upload" in v for v in violations),
                        violations)

    def test_fault_extra_fullscreen_draw_caught(self):
        """Drawing the scene twice per frame (extra full-screen shading pass) must trip the gate."""
        gpu = self.gpu
        original = gpu.render

        def doubled(*args, **kwargs):
            original(*args, **kwargs)
            return original(*args, **kwargs)

        gpu.render = doubled
        try:
            measured = pp.scenario_camera_only(self.perf, gpu, self.fixture, frames=5)
        finally:
            gpu.render = original
        violations = self.violations("camera_only", measured)
        self.assertTrue(any(v.startswith("camera_only") and "gpu.fullscreen_draw" in v
                            for v in violations), violations)

    def test_fault_history_rescan_caught(self):
        """Re-scanning all history steps on every frame must trip the gate."""
        cut, film = self.cut, self.film
        original = cut.frame

        def rescanning_frame(t, view=None):
            film.data(t)       # extra full-history scan
            film.camera(t)     # extra full-history scan
            return original(t, view)

        cut.frame = rescanning_frame
        try:
            measured = pp.scenario_distinct_frames(cut, self.perf, frames=5)
        finally:
            cut.frame = original
        violations = self.violations("distinct_frames", measured)
        self.assertTrue(any(v.startswith("distinct_frames") and "history.scan_steps" in v
                            for v in violations), violations)

    def test_fault_font_reload_caught(self):
        """Clearing the font cache on every text draw must be caught on warm frames."""
        cut, film = self.cut, self.film
        import typeface
        original_cut, original_film = cut.font, film.font

        def reloading_font(size, bold=True):
            typeface.font.cache_clear()  # injected regression: reload typeface every draw
            return original_film(size, bold)

        cut.font = reloading_font
        film.font = reloading_font
        try:
            measured = pp.scenario_static_shot(cut, self.perf, frames=5)
        finally:
            cut.font, film.font = original_cut, original_film
        violations = self.violations("static_shot", measured)
        self.assertTrue(any(v.startswith("static_shot") and "font.load" in v for v in violations),
                        violations)

    def test_fault_snapshot_reparse_caught(self):
        """Re-reading and parsing mesh.json on every frame must trip the gate."""
        cut, film = self.cut, self.film
        original = cut.frame
        mesh_path = Path(film.out) / "mesh.json"

        def reparsing_frame(t, view=None):
            json.loads(mesh_path.read_text(encoding="utf8"))  # injected regression
            self.perf.inc("snapshot.file_parse")
            return original(t, view)

        cut.frame = reparsing_frame
        try:
            measured = pp.scenario_distinct_frames(cut, self.perf, frames=5)
        finally:
            cut.frame = original
        violations = self.violations("distinct_frames", measured)
        self.assertTrue(any(v.startswith("distinct_frames") and "snapshot.file_parse" in v
                            for v in violations), violations)

    # ---- Part 3: budget envelope ----------------------------------------------------

    def test_budget_envelope_within_60s(self):
        total = pp.L0_BUDGET_S + sum(pp.PROBE_BUDGET.values())
        self.assertLessEqual(total, 60.0, f"L0 + L1 hard budgets = {total}s > 60s")
        self.assertEqual(len(pp.L1_PROBES), 8)


if __name__ == "__main__":
    unittest.main(verbosity=2)