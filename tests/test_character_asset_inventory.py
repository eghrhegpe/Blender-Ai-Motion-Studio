# test-suite: unit geometry order=48
"""Guard the character-asset inventory snapshot.

The snapshot answers "does this machine/project have a character head asset?".
These checks keep it honest: schema present, counts derived from `files[]`, the
R9 records in `r9-characters.json` agree byte-for-byte with what the scan found,
and the repo itself still tracks no character model.
"""
import hashlib
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence"
INV = EV / "character-assets" / "inventory.json"
R9 = EV / "r9-characters" / "r9-characters.json"


def _is_absolute_path(value):
    """Accept absolute paths from either Windows or POSIX inventory runs."""
    return PureWindowsPath(value).is_absolute() or PurePosixPath(value).is_absolute()


def _mtime_utc(path):
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _check_unchanged_hashes(case, entries):
    """Check eligible files; distinguish missing/changed paths from checked files.

    Retain the original bound of 120 files or 2 GiB. A present, unchanged
    file with a different digest always fails, rather than being skipped.
    """
    counts = dict(checked=0, missing=0, changed=0, unhashed=0)
    budget = 0
    for entry in entries:
        path = Path(entry["path"])
        if not entry.get("sha256"):
            counts["unhashed"] += 1
            continue
        if not path.is_file():
            counts["missing"] += 1
            continue
        if _mtime_utc(path) != entry["mtime_utc"]:
            counts["changed"] += 1
            continue
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
        case.assertEqual(digest.hexdigest(), entry["sha256"], entry["path"])
        counts["checked"] += 1
        budget += entry["bytes"]
        if counts["checked"] >= 120 or budget >= 2 * 1024 ** 3:
            break
    return counts


class CharacterAssetHashPortableTest(unittest.TestCase):
    """Exercise the actual hash verifier independently of the inventory machine."""

    def test_inventory_paths_may_be_absolute_on_either_platform(self):
        self.assertTrue(_is_absolute_path("C:/assets/head.vrm"))
        self.assertTrue(_is_absolute_path("/home/user/assets/head.vrm"))
        self.assertFalse(_is_absolute_path("build/head.vrm"))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.asset = Path(folder.name) / "test_asset.vrm"
        payload = b"portable asset digest fixture"
        self.asset.write_bytes(payload)
        self.stamp = 1_700_000_000
        os.utime(self.asset, (self.stamp, self.stamp))
        self.entry = {"path": str(self.asset), "bytes": len(payload),
                      "sha256": hashlib.sha256(payload).hexdigest(),
                      "mtime_utc": _mtime_utc(self.asset)}

    def test_matching_unchanged_file_is_checked(self):
        result = _check_unchanged_hashes(self, [self.entry])
        self.assertEqual(result, dict(checked=1, missing=0, changed=0, unhashed=0))

    def test_modified_bytes_with_original_mtime_fail(self):
        self.asset.write_bytes(b"changed content")
        os.utime(self.asset, (self.stamp, self.stamp))
        with self.assertRaisesRegex(AssertionError, "test_asset.vrm"):
            _check_unchanged_hashes(self, [self.entry])

    def test_newer_mtime_is_reported_without_hashing(self):
        self.asset.write_bytes(b"changed content")
        os.utime(self.asset, (self.stamp + 60, self.stamp + 60))
        result = _check_unchanged_hashes(self, [self.entry])
        self.assertEqual(result, dict(checked=0, missing=0, changed=1, unhashed=0))

    def test_missing_and_unhashed_entries_are_reported(self):
        self.asset.unlink()
        result = _check_unchanged_hashes(self, [self.entry, dict(self.entry, sha256=None)])
        self.assertEqual(result, dict(checked=0, missing=1, changed=0, unhashed=1))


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
            self.assertTrue(_is_absolute_path(entry["path"]), entry["path"])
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
        """Additional live check on machines that still have the scanned assets.

        A clean CI checkout cannot dereference the historic absolute paths.
        Report that as SKIP, not evidence that the live files were verified.
        Portable tests above always verify matching/mismatching hash behavior.
        """
        result = _check_unchanged_hashes(self, self.files)
        if not result["checked"]:
            self.skipTest(
                "Live inventory unavailable: no unchanged hashed files present "
                f"(missing={result['missing']}, changed={result['changed']}, "
                f"unhashed={result['unhashed']}); snapshot-only checks still run"
            )
        self.assertGreater(result["checked"], 0)


if __name__ == "__main__":
    unittest.main()
