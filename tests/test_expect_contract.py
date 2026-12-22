# test-suite: unit order=74
"""Declarative expect contract export: browser-supported vs build-delegated checks."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
sys.path.insert(0, str(ENGINE))
import expect_contract  # noqa: E402


class ExpectContractTests(unittest.TestCase):
    def test_export_marks_browser_and_build_checks_without_dropping_any(self):
        chapters = [
            {"title": "起形", "steps": [{"cmd": "ADD"}, {"cmd": "S"}],
             "expect": {"花器": {
                 "size": [0.6, 0.6, 1.36], "center": [0, 0, 0.68], "tol": 0.02,
                 "symmetric": ["X", "Y"], "about": [0, 0, 0],
                 "modifiers": [], "rays": [{"from": [1, 0, 0.5], "dir": [-1, 0, 0], "hits": [0.6]}]}}},
            {"title": "塑形", "steps": [{"cmd": "E"}],
             "expect": {"花器": {"size": [0.6, 0.6, 1.4], "frame": {"origin": [0, 0, 0], "axes": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]}}}},
            {"title": "无验收", "steps": [{"cmd": "TAB"}]},
        ]
        contract = expect_contract.export_contract(chapters)
        self.assertEqual(contract["schema"], 1)
        self.assertEqual(contract["supportedTypes"], ["size", "center", "symmetric"])
        self.assertEqual([c["chapter"] for c in contract["chapters"]], [0, 1])
        first = contract["chapters"][0]
        self.assertEqual((first["firstStep"], first["lastStep"]), (0, 1))
        checks = first["targets"][0]["checks"]
        by_type = {}
        for check in checks:
            by_type.setdefault(check["type"], []).append(check)
        self.assertEqual(set(by_type), {"size", "center", "symmetric", "modifiers", "rays"})
        self.assertTrue(all(c["support"] == "browser" for c in by_type["size"] + by_type["center"] + by_type["symmetric"]))
        self.assertEqual(by_type["size"][0]["tol"], 0.02)
        self.assertEqual(by_type["symmetric"][0]["tol"], 0.005)
        self.assertEqual(by_type["symmetric"][0]["axes"], ["X", "Y"])
        self.assertTrue(all(c["support"] == "build" for c in by_type["modifiers"] + by_type["rays"]))
        # Framed specs are left to the authoritative build checker rather than partially reapplied.
        second = contract["chapters"][1]
        self.assertTrue(all(c["support"] == "build" for c in second["targets"][0]["checks"]))
        json.dumps(contract, ensure_ascii=False, allow_nan=False)

    def test_course_contracts_cover_all_authored_chapter_expects(self):
        for course in ("goblet", "chair", "cup", "desk", "bow"):
            data = json.loads((ROOT / "courses" / course / f"{course}.json").read_text(encoding="utf8"))
            contract = expect_contract.export_contract(data["chapters"])
            authored = [i for i, ch in enumerate(data["chapters"]) if ch.get("expect")]
            self.assertEqual([c["chapter"] for c in contract["chapters"]], authored, course)
            for item in contract["chapters"]:
                expected_objects = set(data["chapters"][item["chapter"]]["expect"])
                self.assertEqual({t["object"] for t in item["targets"]}, expected_objects, course)
                self.assertTrue(all(t["checks"] for t in item["targets"]), course)

    def test_goblet_chapter_zero_exposes_size_center_symmetry_to_browser(self):
        data = json.loads((ROOT / "courses/goblet/goblet.json").read_text(encoding="utf8"))
        contract = expect_contract.export_contract(data["chapters"])
        first = contract["chapters"][0]
        checks = first["targets"][0]["checks"]
        browser = [c["type"] for c in checks if c["support"] == "browser"]
        self.assertEqual(browser, ["size", "center", "symmetric"])
        self.assertEqual(first["lastStep"], 8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
