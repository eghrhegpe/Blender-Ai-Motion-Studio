# test-suite: audit strict_perf module order=5
"""Test fail-closed performance verdicts without Blender, GL or timers."""
import copy
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "perf"))

import perf_probe as pp


class PerfVerdictTest(unittest.TestCase):
    def setUp(self):
        self.contracts = pp.load_contracts()
        saved = json.loads((pp.ROOT / "perf/baseline.json").read_text())
        self.observed = saved["l0"]["payload"]["l0"]
        # The historical report is sparse; new workers must explicitly report measured zeros.
        for name in pp.L0_FRAMES:
            for group in pp.L0_GROUPS[name]:
                for key in pp.COUNTER_KEYS:
                    self.observed[name][group].setdefault(key, 0)

    def test_no_contract_or_empty_scenarios_cannot_pass(self):
        for broken in (None, {}, {"schema": 1, "scenarios": {}}):
            with self.subTest(broken=broken):
                self.assertTrue(pp.check_l0(self.observed, broken))

    def test_missing_counter_is_not_an_observed_zero(self):
        self.assertEqual(pp.check_l0(self.observed, self.contracts), [])
        for name, group, key in [("camera_only", "counters", "gpu.mesh_upload"),
                                  ("static_shot", "rest", "gpu.render")]:
            broken = copy.deepcopy(self.observed)
            del broken[name][group][key]
            self.assertTrue(any(key in issue for issue in pp.check_l0(broken, self.contracts)))

    def test_missing_section_scenario_or_execution_cannot_pass(self):
        for path in [("camera_only",), ("static_shot", "rest"),
                     ("static_shot", "rest", "cut.shot")]:
            broken = copy.deepcopy(self.observed)
            node = broken
            for part in path[:-1]:
                node = node[part]
            del node[path[-1]]
            self.assertTrue(pp.check_l0(broken, self.contracts), path)
        self.observed["camera_only"]["counters"]["gpu.render"] = 0
        self.assertTrue(pp.check_l0(self.observed, self.contracts))

    def test_missing_explicit_contract_and_wrong_count_type(self):
        broken = copy.deepcopy(self.contracts)
        del broken["scenarios"]["camera_only"]
        self.assertTrue(pp.check_l0(self.observed, broken))
        for value in (True, -1, 1.5, "0"):
            self.observed["camera_only"]["counters"]["gpu.mesh_upload"] = value
            self.assertTrue(pp.check_l0(self.observed, self.contracts), value)

    def test_init_does_not_raise_or_drop_prior_ceiling(self):
        with tempfile.TemporaryDirectory() as tmp:
            contract = Path(tmp) / "contracts.json"
            contract.write_text(json.dumps(self.contracts))
            original = contract.read_bytes()
            report = {"l0": {"status": "ok", "payload": {"l0": self.observed}}}
            with patch.object(pp, "CONTRACTS", contract):
                self.observed["camera_only"]["counters"]["gpu.mesh_upload"] = 2
                with self.assertRaises(SystemExit):
                    pp.init_contracts(report)
                self.assertEqual(contract.read_bytes(), original)
                # A count within the tightened ceiling can be re-measured and lowers the ratchet.
                self.observed["camera_only"]["counters"]["gpu.mesh_upload"] = 1
                self.observed["static_shot"]["first"]["font.load"] = 9
                updated = pp.init_contracts(report)
                self.assertEqual(updated["camera_only"]["ceilings"]["counters/gpu.mesh_upload"], 1)
                self.assertEqual(updated["static_shot"]["ceilings"]["first/font.load"], 9)
                self.assertEqual(updated["static_shot"]["ceilings"]["rest/gpu.render"], 0)

    def test_failed_worker_with_success_payload_is_not_success(self):
        def fake(cmd, **kwargs):
            Path(cmd[-1]).write_text(json.dumps({"status": "ok", "kind": "L0", "l0": self.observed}))
            return subprocess.CompletedProcess(cmd, 7)
        with patch.object(pp.subprocess, "run", side_effect=fake):
            self.assertNotEqual(pp.build_report(Path("."), "L0")["l0"]["status"], "ok")

    def test_bootstrap_only_if_file_is_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            contract = Path(tmp) / "contracts.json"
            report = {"l0": {"status": "ok", "payload": {"l0": self.observed}}}
            with patch.object(pp, "CONTRACTS", contract):
                pp.init_contracts(report)
                self.assertTrue(contract.is_file())
                contract.write_text("null")
                with self.assertRaises(SystemExit):
                    pp.init_contracts(report)
                self.assertEqual(contract.read_text(), "null")

    def test_zero_exit_with_missing_or_malformed_result_is_error(self):
        for content in (None, "{not json", "null", '{"status":"ok","kind":"P02","probe":{}}'):
            def fake(cmd, **kwargs):
                if content is not None:
                    Path(cmd[-1]).write_text(content)
                return subprocess.CompletedProcess(cmd, 0)
            with self.subTest(content=content), patch.object(pp.subprocess, "run", side_effect=fake):
                self.assertEqual(pp.run_worker("P01", Path("."), 3)["status"], "error")

    def test_probe_timeout_returns_failure_and_uses_budget(self):
        def fake(cmd, **kwargs):
            self.assertEqual(kwargs["timeout"], pp.PROBE_BUDGET["P01"])
            raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])
        with patch.object(pp.subprocess, "run", side_effect=fake), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(pp.main(["--probe", "P01"]), 1)
        self.assertEqual(json.loads(out.getvalue())["status"], "timeout")

    def test_l1_success_requires_the_named_measurements_and_samples(self):
        cases = [
            ("P01", {"unused": 1}), ("P01", {"fixed_ms": 1, "samples_ms": []}),
            ("P05", {"tris_ms": {"100": 1}, "floor_ms": 0}),
            ("P07", {"render_ms": 1, "overlay_ms": True}),
            ("P08", {"steps": [1, 4, 8, 12], "import_ms": {"1": 1}}),
        ]
        for kind, measurement in cases:
            def fake(cmd, **kwargs):
                Path(cmd[-1]).write_text(json.dumps({"status": "ok", "kind": kind, "probe": measurement}))
                return subprocess.CompletedProcess(cmd, 0)
            with self.subTest(kind=kind, measurement=measurement), patch.object(pp.subprocess, "run", side_effect=fake):
                run = pp.run_worker(kind, Path("."), 8)
                self.assertEqual(run["status"], "error")
                self.assertIn("measurement", run["error"])

    def test_l1_failed_run_retains_report_and_exits_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "probe.json"
            fake = {"l0": None, "l1": [{"status": "timeout"}]}
            with patch.object(pp, "build_report", return_value=fake), patch.object(pp, "print_report"):
                self.assertEqual(pp.main(["--level", "L1", "--json", str(report)]), 1)
            self.assertEqual(json.loads(report.read_text())["l1"][0]["status"], "timeout")


if __name__ == "__main__":
    unittest.main()
