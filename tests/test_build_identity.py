# test-suite: unit order=9
"""Contract tests for build_identity.py: BuildID inputs, receipt stamping, release verification."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import build_identity  # noqa: E402

SCRIPT = SCRIPTS / "build_identity.py"
COMMIT = "a" * 40


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    return path


def make_root(tmp, engine_text="print('engine')\n"):
    root = Path(tmp) / "repo"
    write(root / "courses/goblet/goblet.json", '{"title": "goblet"}\n')
    write(root / "studio.py", "print('studio')\n")
    write(root / "engine/a.py", engine_text)
    return root


class IdentityInputsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = make_root(self.temp.name)
        self.regular = write(Path(self.temp.name) / "regular.ttc", b"regular-bytes")
        self.bold = write(Path(self.temp.name) / "bold.ttc", b"bold-bytes")

    def identity(self, **overrides):
        kwargs = dict(source_commit=COMMIT, blender="5.2.5 LTS", ffmpeg="4.4.2",
                      share="none", font_regular=self.regular, font_bold=self.bold)
        kwargs.update(overrides)
        return build_identity.compute_identity(self.root, "goblet", **kwargs)

    def test_deterministic_and_changes_with_every_product_input(self):
        base = self.identity()
        self.assertEqual(base, self.identity())
        self.assertEqual(len(base["build_id"]), 64)
        self.assertEqual(base["theme"]["id"], "studio")
        variants = {
            "source_commit": self.identity(source_commit="b" * 40),
            "blender": self.identity(blender="5.2.4 LTS"),
            "ffmpeg": self.identity(ffmpeg="4.4.3"),
            "share": self.identity(share="all"),
            "theme": self.identity(theme="classroom"),
            "font_regular": self.identity(font_regular=write(Path(self.temp.name) / "r2.ttc", b"other")),
            "font_bold": self.identity(font_bold=write(Path(self.temp.name) / "b2.ttc", b"other")),
        }
        for label, variant in variants.items():
            with self.subTest(changed=label):
                self.assertNotEqual(base["build_id"], variant["build_id"])
        write(self.root / "engine/a.py", "print('engine v2')\n")
        self.assertNotEqual(base["build_id"], self.identity()["build_id"])
        write(self.root / "courses/goblet/goblet.json", '{"title": "goblet v2"}\n')
        self.assertNotEqual(base["build_id"], self.identity()["build_id"])
        write(self.root / "studio.py", "print('studio v2')\n")
        self.assertNotEqual(base["build_id"], self.identity()["build_id"])

    def test_rejects_invalid_commit_and_missing_font(self):
        with self.assertRaisesRegex(ValueError, "40 lowercase hex"):
            self.identity(source_commit="HEAD")
        with self.assertRaisesRegex(ValueError, "font file not found"):
            self.identity(font_regular=Path(self.temp.name) / "missing.ttf")

    def test_cli_compute_writes_build_id_matching_python_api(self):
        out = Path(self.temp.name) / "identity.json"
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "compute", "goblet", "--root", str(self.root),
             "--source-commit", COMMIT, "--blender-version", "5.2.5 LTS",
             "--ffmpeg-version", "4.4.2", "--font-regular", str(self.regular),
             "--font-bold", str(self.bold), "--out", str(out)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        from_file = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(from_file["build_id"], self.identity()["build_id"])


class ReceiptAndReleaseTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = make_root(self.temp.name)
        self.identity = build_identity.compute_identity(
            self.root, "goblet", source_commit=COMMIT, blender="5.2.5 LTS", ffmpeg="4.4.2",
            share="none",
            font_regular=write(Path(self.temp.name) / "r.ttc", b"r"),
            font_bold=write(Path(self.temp.name) / "b.ttc", b"b"),
        )
        self.identity_path = write(Path(self.temp.name) / "identity.json",
                                   json.dumps(self.identity))
        self.output = self.root / "build/goblet/output/goblet"
        files = {"index.html": b"<html>viewer</html>", "lesson.mp4": b"video"}
        for name, data in files.items():
            write(self.output / name, data)
        write(self.root / "build/goblet/silent.mp4", b"silent-video")
        self.receipt = {
            "schema": 1,
            "course_sha256": self.identity["course_sha256"],
            "engine": self.identity["engine"],
            "pipeline_sha256": self.identity["pipeline_sha256"],
            "artifacts": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
            "silent_sha256": hashlib.sha256(b"silent-video").hexdigest(),
        }
        write(self.output / "build-inputs.json", json.dumps(self.receipt))

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)

    def test_stamp_reuse_build_and_verify_release(self):
        stamped = self.run_cli("stamp", "goblet", "--root", str(self.root),
                               "--identity", str(self.identity_path))
        self.assertEqual(stamped.returncode, 0, stamped.stdout + stamped.stderr)
        receipt = json.loads((self.output / "build-inputs.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["build_identity"]["build_id"], self.identity["build_id"])
        reused = self.run_cli("reuse", "goblet", "--version", "V3", "--root", str(self.root),
                              "--identity", str(self.identity_path), "--check", "build")
        self.assertEqual(reused.returncode, 0, reused.stdout + reused.stderr)
        self.assertTrue(json.loads(reused.stdout)["build_ready"])
        self.assertFalse(json.loads(reused.stdout)["pack_ready"])

        release = self.root / "releases/goblet-V3"
        release.mkdir(parents=True)
        for name in ("index.html", "lesson.mp4", "build-inputs.json"):
            (release / name).write_bytes((self.output / name).read_bytes())
        write(release / "goblet-V3-offline.zip", b"zip-bytes")
        lines = []
        for path in sorted(release.iterdir()):
            if path.name == "SHA256SUMS.txt":
                continue
            lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}")
        write(release / "SHA256SUMS.txt", "\n".join(lines) + "\n")
        verified = self.run_cli("verify", "goblet", "--version", "V3", "--root", str(self.root),
                                "--identity", str(self.identity_path))
        self.assertEqual(verified.returncode, 0, verified.stdout + verified.stderr)
        packed = self.run_cli("reuse", "goblet", "--version", "V3", "--root", str(self.root),
                              "--identity", str(self.identity_path), "--check", "pack")
        self.assertEqual(packed.returncode, 0, packed.stdout + packed.stderr)
        self.assertTrue(json.loads(packed.stdout)["pack_ready"])

        # tampering invalidates the packed release but not the separate build output
        (release / "lesson.mp4").write_bytes(b"tampered")
        broken = self.run_cli("verify", "goblet", "--version", "V3", "--root", str(self.root),
                              "--identity", str(self.identity_path))
        self.assertEqual(broken.returncode, 1)
        self.assertIn("SHA256SUMS mismatch", broken.stdout)
        packed = self.run_cli("reuse", "goblet", "--version", "V3", "--root", str(self.root),
                              "--identity", str(self.identity_path), "--check", "pack")
        self.assertEqual(packed.returncode, 1)

    def test_compare_receipt_distinguishes_same_and_different_builds(self):
        self.run_cli("stamp", "goblet", "--root", str(self.root), "--identity", str(self.identity_path))
        receipt = self.output / "build-inputs.json"
        same = self.run_cli("compare", "--identity", str(self.identity_path), "--receipt", str(receipt))
        self.assertEqual(same.returncode, 0, same.stdout)
        self.assertTrue(json.loads(same.stdout)["ok"])
        other = dict(self.identity, source_commit="c" * 40)
        other_path = write(Path(self.temp.name) / "other.json", json.dumps(other))
        diff = self.run_cli("compare", "--identity", str(other_path), "--receipt", str(receipt))
        self.assertEqual(diff.returncode, 1)
        self.assertIn("differs", json.loads(diff.stdout)["message"])

    def test_release_workflow_runs_on_hosted_runner_and_dispatches_pages(self):
        workflow = (ROOT / ".github/workflows/course-release.yml").read_text(encoding="utf-8")
        self.assertIn("runs-on: ubuntu-24.04", workflow)
        self.assertIn("actions: write", workflow)
        self.assertIn("actions/workflows/pages.yml/dispatches", workflow)
        self.assertIn("gh release create", workflow)
        self.assertIn("blender-5.2.5-linux-x64", workflow)
        self.assertIn("actions/cache/restore@v4", workflow)
        self.assertIn("actions/cache/save@v4", workflow)
        self.assertIn("course-release-state-v1-${{ steps.identity.outputs.build_id }}", workflow)
        self.assertIn("fonts-noto-cjk-20220127-v1", workflow)
        self.assertIn("dpkg-query -W -f='${Status}'", workflow)
        self.assertIn("installing missing packages:", workflow)
        self.assertNotIn("import gpu", workflow)  # build itself validates GL; no extra preflight
        warm = (ROOT / ".github/workflows/warm-course-cache.yml").read_text(encoding="utf-8")
        self.assertIn("branches: [master]", warm)
        self.assertIn("blender-5.2.5-linux-x64-${{ runner.os }}-v1", warm)
        self.assertIn("cache: \"pip\"", warm)
        self.assertIn("cache: \"pip\"", workflow)
        self.assertIn("fonts-noto-cjk-20220127-v1", warm)
        self.assertIn("apt-get download fonts-noto-cjk", warm)
        self.assertNotIn('".github/workflows/ci.yml"', warm)
        self.assertIn("group: warm-course-cache", warm)
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertIn("fonts-noto-cjk-20220127-v1", ci)
        self.assertIn("motion-studio-fonts", ci)
        self.assertIn("using cached Noto CJK fonts", ci)
        self.assertNotIn("sudo apt-get update -qq\nsudo apt-get install", ci)

    def test_legacy_receipt_without_identity_is_not_idempotent(self):
        result = self.run_cli("compare", "--identity", str(self.identity_path),
                              "--receipt", str(self.output / "build-inputs.json"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("no build_identity", json.loads(result.stdout)["message"])


if __name__ == "__main__":
    unittest.main()