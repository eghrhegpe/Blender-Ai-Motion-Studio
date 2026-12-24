"""Fast, offline contracts for the external Arachne runtime trust boundary.

These exercise the installer helpers with tiny local fixtures and mocked
subprocess/download responses. They do not execute or download Windows
binaries, and are safe on Linux as well as Windows.
"""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import arachne_runtime as runtime


class ArachneRuntimeTest(unittest.TestCase):
    def test_safe_extract_rejects_unsafe_paths_and_aliases(self):
        symlink = zipfile.ZipInfo("sym")
        symlink.create_system = 3
        symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
        for label, members in (
            ("traversal", ["../escape"]),
            ("absolute", ["/absolute"]),
            ("windows drive", ["C:/escape"]),
            ("alternate stream", ["file:stream"]),
            ("case alias", ["Case", "case"]),
            ("backslash traversal", ["a\\..\\escape"]),
            ("symlink", [symlink]),
        ):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                archive = root / "fixture.zip"
                dest = root / "payload"
                dest.mkdir()
                with zipfile.ZipFile(archive, "w") as z:
                    for member in members:
                        z.writestr(member, b"fixture")
                with self.assertRaises(runtime.RuntimeError_):
                    runtime._safe_extract(archive, dest)
                self.assertFalse((root / "escape").exists())

    def test_extract_ordinary_unicode_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "fixture.zip"
            dest = root / "payload"
            dest.mkdir()
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("Arachne 阿拉克涅/resources/", b"")
                z.writestr("Arachne 阿拉克涅/resources/build-info.json", b"{}")
            runtime._safe_extract(archive, dest)
            self.assertEqual((dest / "Arachne 阿拉克涅/resources/build-info.json").read_bytes(), b"{}")

    def test_manifest_rejects_wrong_duplicate_or_missing_pinned_digest(self):
        digest = runtime.WINDOWS_SHA256
        filename = runtime.WINDOWS_ASSET
        row = f"{digest}  {filename}\n"
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / runtime.MANIFEST
            p.write_text(row, encoding="ascii")
            self.assertEqual(runtime._manifest_hash(p), digest)
            for bad in (row + row, "0" * 64 + f"  {filename}\n", f"{digest}  other.zip\n"):
                p.write_text(bad, encoding="ascii")
                with self.assertRaisesRegex(runtime.RuntimeError_, "unique expected"):
                    runtime._manifest_hash(p)

    def test_download_checks_hash_and_origin_before_accepting_bytes(self):
        class Response(BytesIO):
            def geturl(self):
                return "https://release-assets.githubusercontent.com/test"

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            asset = b"fixture manifest"
            digest = sha256(asset).hexdigest()

            def fake_opener():
                opener = Mock()
                opener.open.return_value = Response(asset)
                return opener

            with self.subTest("correct digest"), patch.object(runtime.urllib.request, "build_opener", return_value=fake_opener()):
                runtime._download(runtime.RELEASE_URL + "/fixture", p / "good", digest, 100)
                self.assertEqual((p / "good").read_bytes(), asset)
            with self.subTest("bad digest"), patch.object(runtime.urllib.request, "build_opener", return_value=fake_opener()):
                with self.assertRaisesRegex(runtime.RuntimeError_, "SHA-256 mismatch"):
                    runtime._download(runtime.RELEASE_URL + "/fixture", p / "bad", "0" * 64, 100)
            with self.subTest("not official"), patch.object(runtime.urllib.request, "build_opener") as opener:
                with self.assertRaisesRegex(runtime.RuntimeError_, "official"):
                    runtime._download("https://example.org/release", p / "outside", digest, 100)
                opener.assert_not_called()
                self.assertFalse((p / "outside").exists())

    def make_layout(self, tmp, system="Windows", **build_overrides):
        """Minimal mock official directory structure, never executable."""
        resources = Path(tmp) / "Arachne 阿拉克涅" / "resources"
        console = resources / "workspace/workbench/console"
        for rel in ("server.mjs", "render-browser.mjs", "public/paint.html", "public/viewport3d.mjs"):
            f = console / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"fixture")
        cli = console / ("arachne.exe" if system == "Windows" else "arachne")
        cli.write_bytes(b"fixture")
        browser = resources / "runtime/browser" / ("chrome-headless-shell.exe" if system == "Windows" else "chrome-headless-shell")
        browser.parent.mkdir(parents=True)
        browser.write_bytes(b"fixture")
        if system == "Linux":
            node = resources / "runtime/node/bin/node"
            node.parent.mkdir(parents=True)
        else:
            node = Path(tmp) / "external-node.exe"
        node.write_bytes(b"fixture")
        build = {"version": runtime.VERSION, "packageVersion": runtime.VERSION,
                 "sourceCommit": runtime.WINDOWS_SOURCE_COMMIT, "sourceDirty": False,
                 "platform": "windows-x64" if system == "Windows" else "linux-x64"}
        build.update(build_overrides)
        (resources / "build-info.json").write_text(json.dumps(build), encoding="utf-8")
        return resources, node

    def test_windows_package_requires_external_node_and_resolves_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            resources, node = self.make_layout(tmp)
            with patch.object(runtime.shutil, "which", return_value=None):
                with self.assertRaisesRegex(runtime.RuntimeError_, "explicit --node"):
                    runtime._resolve_layout(Path(tmp), "Windows")
            result = runtime._resolve_layout(Path(tmp), "Windows", node)
            self.assertEqual(result["sourceCommit"], runtime.WINDOWS_SOURCE_COMMIT)
            self.assertEqual(result["resources"], str(resources.resolve()))
            self.assertEqual(result["node"], str(node.resolve()))
            self.assertEqual(result["nodeSource"], "external")
            self.assertEqual(Path(result["cli"]).name, "arachne.exe")
            self.assertEqual(Path(result["browser"]).name, "chrome-headless-shell.exe")

    def test_rejects_wrong_version_commit_platform_or_dirty_build(self):
        for bad in ({"version": "0.4.1"}, {"sourceCommit": "a" * 40},
                    {"packageVersion": "0.3.4"}, {"platform": "linux-x64"},
                    {"sourceDirty": True}):
            with self.subTest(metadata=bad), tempfile.TemporaryDirectory() as tmp:
                resources, node = self.make_layout(tmp, **bad)
                with self.assertRaises(runtime.RuntimeError_):
                    runtime._resolve_layout(resources, "Windows", node)

    def test_node_and_cli_version_probes_fail_closed(self):
        def result(text):
            return subprocess.CompletedProcess([], 0, text, "")
        desc = {"node": "mock-node", "cli": "mock-cli", "console": "."}
        with patch.object(runtime.subprocess, "run",
                          side_effect=[result(f"v{runtime.NODE_VERSION}\n"), result(f"arachne {runtime.VERSION}\n")]) as run:
            runtime._probe(desc)
            self.assertEqual(run.call_count, 2)
        with patch.object(runtime.subprocess, "run", return_value=result("v22.0.0\n")) as run:
            with self.assertRaisesRegex(runtime.RuntimeError_, "pinned Node"):
                runtime._probe(desc)
            self.assertEqual(run.call_count, 1)
        with patch.object(runtime.subprocess, "run",
                          side_effect=[result(f"v{runtime.NODE_VERSION}\n"), result("arachne 0.4.1\n")]):
            with self.assertRaisesRegex(runtime.RuntimeError_, "from CLI"):
                runtime._probe(desc)

    def test_linux_resolves_bundled_node_without_windows_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            resources, node = self.make_layout(tmp, system="Linux")
            result = runtime._resolve_layout(resources, "Linux")
            self.assertEqual(result["node"], str(node.resolve()))
            self.assertEqual(result["nodeSource"], "bundled")
            with patch.object(runtime.platform, "system", return_value="Linux"), patch.object(runtime, "_download") as download:
                with self.assertRaisesRegex(runtime.RuntimeError_, "only available"):
                    runtime.install_windows(Path(tmp) / "out")
                download.assert_not_called()


if __name__ == "__main__":
    unittest.main()
