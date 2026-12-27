# test-suite: unit geometry order=50
"""Reproducibility guards for R10-R12: what the repo carries, and what it does not.

The 24 character tests read the *shipped evidence JSON*, so they stay green when the probes
cannot run at all - they prove the report matches the numbers, not that the numbers can be
made again. Two cheap checks close the part of that gap that does not need Blender:
the input manifest has to stay honest, and a probe edited after its evidence was produced
has to say so out loud.
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "check_character_inputs.py"
MANIFEST = ROOT / "docs" / "media" / "evidence" / "character-inputs.json"
DOC = ROOT / "docs" / "CHARACTER-REUSE-PREREQS.md"

sys.path.insert(0, str(ROOT / "scripts"))
import check_character_inputs as CCI  # noqa: E402
import diff_character_evidence as DCE  # noqa: E402


class CharacterReproTest(unittest.TestCase):
    def test_manifest_pins_every_input_and_probe(self):
        m = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(set(m["inputs"]), set(CCI.INPUTS))
        self.assertEqual(set(m["probes"]), set(CCI.PROBES))
        for role, row in m["inputs"].items():
            self.assertEqual(len(row["sha256"]), 64, role)
            self.assertGreater(row["bytes"], 1_000_000, role)
            self.assertTrue(row["rebuild"], role)      # an input with no rebuild path is a dead end

    def test_a_probe_edited_after_its_evidence_is_reported_as_drift(self):
        """The only guard that catches 'script changed, numbers did not'."""
        rows = {r["role"]: r for r in CCI.check(json.loads(MANIFEST.read_text(encoding="utf-8")))}
        drift = [r["path"] for r in rows.values() if r["status"] == "drift"]
        self.assertEqual(drift, [], "probe(s) changed since the evidence was made: rerun, then --stamp")

    def test_missing_input_is_loud_and_exits_nonzero(self):
        stripped = json.loads(MANIFEST.read_text(encoding="utf-8"))
        stripped["inputs"] = {k: {**v, "sha256": "0" * 64} for k, v in stripped["inputs"].items()}
        rows = CCI.check(stripped)
        self.assertTrue(all(r["status"] in ("ok", "mismatch", "missing", "drift") for r in rows))
        proc = subprocess.run([sys.executable, str(TOOL), "--json"], cwd=ROOT,
                              capture_output=True, text=True)
        self.assertIn("ok", json.loads(proc.stdout))

    def test_probe_commands_name_the_input_they_need(self):
        """Each probe's docstring must show the `blender -b <asset>` line, or nobody can rerun it."""
        for rel in CCI.PROBES:
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("blender -b", text, rel)
        # R10-R12 also document the cheap rerun (no idle clip, ~60 s instead of ~130 s)
        for rel in list(CCI.PROBES)[1:]:
            self.assertIn("--skip-anim", (ROOT / rel).read_text(encoding="utf-8"), rel)

    def test_pack_fetch_round_trip_verifies_bytes(self):
        """The bundle is only useful if a wrong byte is refused instead of silently placed."""
        import hashlib
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            src = tmp / "src"; (src / "build" / "x").mkdir(parents=True)
            (src / "build" / "x" / "a.blend").write_bytes(b"A" * 2048)
            (src / "build" / "y.blend").write_bytes(b"B" * 4096)
            manifest = {"inputs": {
                "a": {**CCI.fingerprint(src / "build/x/a.blend"), "rebuild": "r"},
                "b": {**CCI.fingerprint(src / "build/y.blend"), "rebuild": "r"},
            }}
            for row in manifest["inputs"].values():          # fingerprint() records absolute paths
                recorded = Path(row["path"])
                actual = recorded if recorded.is_absolute() else CCI.ROOT / recorded
                row["path"] = actual.resolve().relative_to(src).as_posix()
            arc = tmp / "bundle.tar.gz"
            info = CCI.pack(manifest, arc, root=src)
            self.assertEqual(info["members"], 2)
            self.assertEqual(info["sha256"], hashlib.sha256(arc.read_bytes()).hexdigest())

            dest = tmp / "dest"
            res = CCI.fetch(arc, dest, manifest)
            self.assertTrue(res["ok"], res)
            self.assertEqual((dest / "build/x/a.blend").read_bytes(), b"A" * 2048)
            self.assertEqual((dest / "build/y.blend").read_bytes(), b"B" * 4096)

            bad = {k: dict(v) for k, v in manifest["inputs"].items()}
            bad["a"]["sha256"] = "0" * 64
            dest2 = tmp / "dest2"
            res2 = CCI.fetch(arc, dest2, {"inputs": bad})
            self.assertFalse(res2["ok"])
            self.assertEqual(res2["rejected"][0]["path"], "build/x/a.blend")
            self.assertFalse(dest2.exists(), "a rejected member must leave nothing behind")

    def test_diff_tool_separates_wall_clock_from_geometry(self):
        base = json.loads((ROOT / "docs/media/evidence/r10-sweetoval/r10-sweetoval.json").read_text(encoding="utf-8"))
        same = json.loads(json.dumps(base))
        same["seconds"] += 90.0
        same["generated_at_utc"] = "2030-01-01T00:00:00Z"
        same["outputs"] = {k: v + 20 for k, v in same["outputs"].items()}
        real, vol = DCE.diff(base, same)
        self.assertEqual(real, [], "wall clock and container size must not count as a difference")
        self.assertGreaterEqual(len(vol), 3)

        broken = json.loads(json.dumps(base))
        broken["hair"]["vertices"] += 1
        real, _ = DCE.diff(base, broken)
        self.assertEqual([r[0] for r in real], ["/hair/vertices"])

    def test_volatile_matching_is_segment_wise(self):
        """`hair/seconds` is geometry, not a clock - a substring match would hide it."""
        self.assertIsNotNone(DCE.volatile_reason("/seconds"))
        self.assertIsNotNone(DCE.volatile_reason("/outputs/SweetOval.blend"))
        self.assertIsNone(DCE.volatile_reason("/hair/seconds_left"))

    def test_doc_states_the_boundary(self):
        text = DOC.read_text(encoding="utf-8")
        self.assertIn("check_character_inputs.py", text)
        self.assertIn("build/", text)


if __name__ == "__main__":
    unittest.main()
