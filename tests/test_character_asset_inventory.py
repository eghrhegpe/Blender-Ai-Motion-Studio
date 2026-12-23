# test-suite: unit geometry order=48
"""Guard the character-asset inventory snapshot.

The snapshot answers "does this machine/project have a character head asset?".
These checks keep it honest: schema present, counts derived from `files[]`, the
R9 records in `r9-characters.json` agree byte-for-byte with what the scan found,
and the repo itself still tracks no character model.
"""
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence"
INV = EV / "character-assets" / "inventory.json"
R9 = EV / "r9-characters" / "r9-characters.json"


class CharacterAssetInventoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inv = json.loads(INV.read_text(encoding="utf-8"))
        cls.r9 = json.loads(R9.read_text(encoding="utf-8"))
        cls.files = cls.inv["files"]

    def test_snapshot_shape(self):
        self.assertEqual(self.inv["schema"], "character-asset-inventory/v1")
        self.assertIn("generated_at_utc", self.inv)
        self.assertTrue(self.inv["machine"]["roots"])
        for entry in self.files:
            self.assertTrue(Path(entry["path"]).is_absolute(), entry["path"])
            self.assertIn(entry["scope"], {"repo", "sibling_repo", "home", "external"})
            self.assertGreater(entry["bytes"], 0)
            digest = entry.get("sha256")
            if digest is not None:
                self.assertRegex(digest, r"^[0-9a-f]{64}$")

    def test_summary_matches_files(self):
        s = self.inv["summary"]
        self.assertEqual(s["total_files"], len(self.files))
        self.assertEqual(s["total_bytes"], sum(f["bytes"] for f in self.files))
        for kind, key in (("vrm", "vrm"), ("glb", "glb"), ("blend", "blend")):
            self.assertEqual(s[key], sum(1 for f in self.files if f.get("kind") == kind))
        self.assertEqual(s["with_face_morph_targets"], sum(1 for f in self.files if f.get("has_face_morphs")))
        self.assertEqual(sum(s["by_scope"].values()), len(self.files))

    def test_r9_outputs_agree_with_scan(self):
        """Two independent artifacts must agree: the R9 run log and the on-disk scan."""
        seen = 0
        for name, payload in self.r9["characters"].items():
            for filename, size in payload["outputs"].items():
                hits = [f for f in self.files if f["path"].endswith(f"/{name}/{filename}")]
                if not hits:
                    continue  # asset not present on this machine; nothing to compare
                self.assertEqual(hits[0]["bytes"], size, f"{name}/{filename}")
                seen += 1
        self.assertGreater(seen, 0, "no R9 output found on disk; do not silently pass")

    def test_r9_vrm_actually_carries_a_head(self):
        vrms = [f for f in self.files if f["path"].endswith(".vrm") and "/r9-characters/" in f["path"]]
        self.assertTrue(vrms, "no R9 VRM on disk")
        for entry in vrms:
            self.assertTrue(entry["has_head_mesh"], entry["path"])
            self.assertTrue(entry["has_face_morphs"], entry["path"])
            self.assertGreaterEqual(entry["joints"], 80)

    def test_repo_tracks_no_character_model(self):
        repo = self.inv["repo"]
        self.assertTrue(repo["available"])
        for name in repo["tracked_model_files"]:
            self.assertTrue(name.startswith(("courses/", "workbench/")), name)
            lowered = name.lower()
            for word in ("character", "avatar", "vrm", "head", "face"):
                self.assertNotIn(word, lowered, f"{name} looks like a character asset under version control")

    def test_unchanged_files_still_hash_the_same(self):
        """Files that have not been touched since the scan must hash identically.

        Several sibling repos are being written by other sessions on this machine,
        so a changed mtime means "legitimately moved on" and is skipped rather than
        turned into a false failure. The check is bounded so it stays a unit test.
        """
        from datetime import datetime, timezone

        checked, budget = 0, 0
        for entry in self.files:
            path = Path(entry["path"])
            if not entry.get("sha256") or not path.is_file():
                continue
            mtime = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            if mtime != entry["mtime_utc"]:
                continue
            digest = hashlib.sha256()
            with path.open("rb") as handle:
                for block in iter(lambda: handle.read(1 << 20), b""):
                    digest.update(block)
            self.assertEqual(digest.hexdigest(), entry["sha256"], entry["path"])
            checked += 1
            budget += entry["bytes"]
            if checked >= 120 or budget >= 2 * 1024 ** 3:
                break
        self.assertGreater(checked, 0)


if __name__ == "__main__":
    unittest.main()