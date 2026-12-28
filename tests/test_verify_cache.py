"""Contract for tools/verify_cache.py: content-keyed L3 preview evidence cache."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import verify_cache as vc  # noqa: E402


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tree(root):
    root = Path(root)
    for folder in ("input/nested", "render", "v8"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    (root / "script.py").write_text("print('verify')\n", encoding="utf-8")
    (root / "input" / "camera-plan.json").write_text('{"fps":24}', encoding="utf-8")
    (root / "input" / "nested" / "proof.json").write_text('{"ok":1}', encoding="utf-8")
    (root / "render" / "frame.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (root / "v8" / "hud.js").write_text("export const x=1;\n", encoding="utf-8")
    return root


def make_evidence(folder, status="passed"):
    folder = Path(folder)
    (folder / "samples").mkdir(parents=True, exist_ok=True)
    (folder / "video.mp4").write_bytes(b"fake-mp4")
    (folder / "samples" / "000001.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    proof = {"schema": "arachne-directed-preview-proof-v1", "status": status,
             "encodedFrames": 12, "verifiedAnchorFrames": 5, "video": "video.mp4"}
    (folder / "preview-proof.json").write_text(json.dumps(proof), encoding="utf-8")
    files = sorted(p for p in folder.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    (folder / "SHA256SUMS").write_text(
        "".join(f"{sha(p)}  {p.relative_to(folder).as_posix()}\n" for p in files), encoding="utf-8")
    return folder


class ContentKeyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tree(Path(tmp.name) / "src")
        self.key = lambda: vc.content_key(self.dir / "script.py", self.dir / "input",
                                          self.dir / "render", self.dir / "v8")

    def test_key_is_stable_and_hex(self):
        key = self.key()
        self.assertRegex(key, r"^[0-9a-f]{64}$")
        self.assertEqual(key, self.key())

    def test_same_content_elsewhere_and_other_mtime_gives_same_key(self):
        other = tree(Path(self.dir.parent) / "copy")
        for path in other.rglob("*"):
            if path.is_file():
                os.utime(path, (1_000_000, 1_000_000))
        self.assertEqual(self.key(), vc.content_key(other / "script.py", other / "input",
                                                    other / "render", other / "v8"))

    def test_any_byte_change_invalidates_and_restore_returns_key(self):
        base = self.key()
        targets = [self.dir / "script.py", self.dir / "input" / "camera-plan.json",
                   self.dir / "input" / "nested" / "proof.json",
                   self.dir / "render" / "frame.png", self.dir / "v8" / "hud.js"]
        for path in targets:
            original = path.read_bytes()
            path.write_bytes(original[:-1] + bytes([original[-1] ^ 0x01]))  # same size, new byte
            self.assertNotEqual(base, self.key(), path)
            path.write_bytes(original)
        self.assertEqual(base, self.key())

    def test_added_removed_or_renamed_file_invalidates(self):
        base = self.key()
        extra = self.dir / "input" / "extra.bin"
        extra.write_bytes(b"")
        after_add = self.key()
        self.assertNotEqual(base, after_add)
        extra.unlink()
        self.assertEqual(base, self.key())
        plan = self.dir / "input" / "camera-plan.json"
        moved = self.dir / "input" / "camera_plan.json"
        plan.rename(moved)
        self.assertNotEqual(base, self.key())
        moved.rename(plan)
        self.assertEqual(base, self.key())

    def test_v8_is_optional_and_extra_flags_count(self):
        args = (self.dir / "script.py", self.dir / "input", self.dir / "render")
        absent = vc.content_key(*args)
        self.assertEqual(absent, vc.content_key(*args, v8_dir=None))
        with_v8 = vc.content_key(*args, self.dir / "v8")
        with_extra = vc.content_key(*args, self.dir / "v8", extra=["--require-transition"])
        self.assertNotEqual(absent, with_v8)
        self.assertNotEqual(with_v8, with_extra)

    def test_missing_paths_raise_file_not_found(self):
        with self.assertRaises(FileNotFoundError):
            vc.content_key(self.dir / "script.py", self.dir / "missing", self.dir / "render")
        with self.assertRaises(FileNotFoundError):
            vc.content_key(self.dir / "missing.py", self.dir / "input", self.dir / "render")
        with self.assertRaises(FileNotFoundError):
            vc.content_key(self.dir / "script.py", self.dir / "input", self.dir / "render",
                           self.dir / "missing-v8")

    def test_linked_input_root_is_rejected(self):
        if os.name != "nt" or not hasattr(Path, "is_junction"):
            self.skipTest("directory junctions are Windows-only")
        link = self.dir.parent / "linked-input"
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(self.dir / "input")],
                              capture_output=True)
        if made.returncode != 0 or not link.is_junction():
            self.skipTest("cannot create a directory junction")
        self.addCleanup(lambda: link.rmdir() if link.exists() else None)
        with self.assertRaises(ValueError):
            vc.content_key(self.dir / "script.py", link, self.dir / "render")

    def test_module_runs_without_site_packages_or_project_imports(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import verify_cache as v; "
                "print(v.content_key(sys.argv[2], sys.argv[3], sys.argv[4]))")
        p = subprocess.run([sys.executable, "-I", "-S", "-c", code, str(ROOT / "tools"),
                            str(self.dir / "script.py"), str(self.dir / "input"), str(self.dir / "render")],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        expected = vc.content_key(self.dir / "script.py", self.dir / "input", self.dir / "render")
        self.assertEqual(p.stdout.strip(), expected)


class EvidenceCacheTest(unittest.TestCase):
    KEY = "a" * 64

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cache = self.root / "cache"
        self.evidence = make_evidence(self.root / "run" / "evidence" / "preview")

    def files(self, folder):
        folder = Path(folder)
        return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}

    def test_roundtrip_restores_passed_receipt(self):
        dest = self.root / "next" / "evidence" / "preview"
        self.assertIsNone(vc.reuse(self.cache, self.KEY, dest))
        self.assertFalse(dest.exists())
        self.assertTrue(vc.store(self.cache, self.KEY, self.evidence))
        proof = vc.reuse(self.cache, self.KEY, dest)
        self.assertEqual(proof["status"], "passed")
        for field in ("encodedFrames", "verifiedAnchorFrames", "video"):
            self.assertIn(field, proof)
        self.assertEqual(self.files(dest), self.files(self.evidence))
        self.assertEqual([p.name for p in dest.parent.iterdir()], ["preview"])
        self.assertEqual(vc.reuse(self.cache, self.KEY, self.root / "again")["status"], "passed")

    def test_failed_or_missing_receipt_is_not_stored(self):
        self.assertFalse(vc.store(self.cache, self.KEY, make_evidence(self.root / "bad", status="failed")))
        self.assertFalse((self.cache / self.KEY).exists())
        self.assertFalse(vc.store(self.cache, self.KEY, self.root / "empty"))
        no_sums = make_evidence(self.root / "nosums")
        (no_sums / "SHA256SUMS").unlink()
        self.assertFalse(vc.store(self.cache, self.KEY, no_sums))
        self.assertFalse((self.cache / self.KEY).exists())

    def test_tampered_cache_entry_is_not_reused(self):
        vc.store(self.cache, self.KEY, self.evidence)
        video = self.cache / self.KEY / "video.mp4"
        video.write_bytes(video.read_bytes() + b"x")
        dest = self.root / "dest"
        self.assertIsNone(vc.reuse(self.cache, self.KEY, dest))
        self.assertFalse(dest.exists())

    def test_unlisted_extra_file_in_cache_blocks_reuse(self):
        vc.store(self.cache, self.KEY, self.evidence)
        (self.cache / self.KEY / "samples" / "injected.png").write_bytes(b"x")
        self.assertIsNone(vc.reuse(self.cache, self.KEY, self.root / "dest"))
        self.assertFalse((self.root / "dest").exists())

    def test_missing_everything_but_listed_file_blocks_reuse(self):
        vc.store(self.cache, self.KEY, self.evidence)
        (self.cache / self.KEY / "samples" / "000001.png").unlink()
        self.assertIsNone(vc.reuse(self.cache, self.KEY, self.root / "dest"))

    def test_escaping_or_malformed_sums_block_reuse(self):
        vc.store(self.cache, self.KEY, self.evidence)
        entry = self.cache / self.KEY
        outside = self.root / "outside.txt"
        outside.write_text("secret")
        rows = [f"{sha(entry / 'preview-proof.json')}  preview-proof.json",
                f"{sha(entry / 'video.mp4')}  video.mp4",
                f"{sha(entry / 'samples' / '000001.png')}  samples/000001.png"]
        for bad in (f"{sha(outside)}  ../outside.txt", "malformed-line",
                    f"{sha(outside)}  {outside.as_posix()}", f"{'0' * 64}  video.mp4",
                    "00  preview-proof.json"):
            (entry / "SHA256SUMS").write_text("\n".join([*rows, bad]) + "\n", encoding="utf-8")
            self.assertIsNone(vc.reuse(self.cache, self.KEY, self.root / "dest"), bad)
            self.assertFalse((self.root / "dest").exists())

    def test_reuse_replaces_stale_destination(self):
        vc.store(self.cache, self.KEY, self.evidence)
        dest = self.root / "dest"
        (dest / "old").mkdir(parents=True)
        (dest / "old" / "stale.txt").write_text("stale")
        self.assertIsNotNone(vc.reuse(self.cache, self.KEY, dest))
        self.assertFalse((dest / "old").exists())
        self.assertEqual(self.files(dest), self.files(self.evidence))

    def test_absolute_manifest_path_inside_entry_is_rejected(self):
        folder = make_evidence(self.root / "absolute")
        files = sorted(p for p in folder.rglob("*") if p.is_file() and p.name != vc.SUMS)
        (folder / vc.SUMS).write_text(
            "".join(f"{sha(p)}  {p.resolve().as_posix()}\n" for p in files), encoding="utf-8")
        self.assertFalse(vc.store(self.cache, self.KEY, folder))
        self.assertFalse((self.cache / self.KEY).exists())

    def test_junction_in_cache_entry_blocks_reuse(self):
        if os.name != "nt" or not hasattr(Path, "is_junction"):
            self.skipTest("directory junctions are Windows-only")
        vc.store(self.cache, self.KEY, self.evidence)
        entry = self.cache / self.KEY
        link = entry / "alias"
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(entry / "samples")],
                              capture_output=True)
        if made.returncode != 0 or not link.is_junction():
            self.skipTest("cannot create a directory junction")
        self.addCleanup(lambda: link.rmdir() if link.exists() else None)
        dest = self.root / "dest"
        self.assertIsNone(vc.reuse(self.cache, self.KEY, dest))
        self.assertFalse(dest.exists())

    def test_keys_are_isolated(self):
        vc.store(self.cache, self.KEY, self.evidence)
        self.assertIsNone(vc.reuse(self.cache, "b" * 64, self.root / "dest"))
        self.assertFalse((self.root / "dest").exists())

    def test_invalid_keys_are_rejected(self):
        for key in ("", "a" * 63, "A" * 64, "g" * 64, "../escape", "a" * 64 + "/x"):
            with self.assertRaises(ValueError, msg=key):
                vc.reuse(self.cache, key, self.root / "dest")
            with self.assertRaises(ValueError, msg=key):
                vc.store(self.cache, key, self.evidence)
        self.assertFalse((self.root / "escape").exists())


if __name__ == "__main__":
    unittest.main()