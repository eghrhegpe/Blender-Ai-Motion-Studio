# test-suite: unit order=7
"""Contract tests for course_artifacts.py: manifest schema, git-branch staging, cache re-verification."""
from contextlib import redirect_stderr, redirect_stdout
import copy
import hashlib
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import course_artifacts  # noqa: E402

FILES = {"index.html": b"<html>viewer</html>", "lesson.mp4": b"video-bytes", "cover.jpg": b"cover"}


def write_files(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in FILES.items():
        (folder / name).write_bytes(data)


def assets_meta(folder):
    folder = Path(folder)
    return {name: {"sha256": hashlib.sha256((folder / name).read_bytes()).hexdigest(),
                   "size": (folder / name).stat().st_size}
            for name in FILES}


def manifest_for(folder, course="goblet", version="V2", ref="ci-artifacts", path="course-goblet-V2"):
    return {
        "schema": 1,
        "artifacts": [{
            "course": course, "version": version,
            "source": {"kind": "git-branch", "ref": ref, "path": path},
            "assets": assets_meta(folder),
            "viewer": {"html": "index.html", "video": "lesson.mp4", "poster": "cover.jpg"},
        }],
    }


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)


def init_repo_with_branch(tmp, ref="ci-artifacts", path="course-goblet-V2", remote=None):
    repo = Path(tmp) / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "Test")
    (repo / "README.md").write_text("# fixture\n", encoding="utf-8")
    git(repo, "add", "README.md")
    git(repo, "commit", "-q", "-m", "init")
    if remote is not None:
        git(repo, "remote", "add", "origin", str(remote))
    git(repo, "checkout", "-q", "--orphan", ref)
    git(repo, "rm", "-q", "-rf", ".")
    write_files(repo / path)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "artifact transfer")
    if remote is not None:
        git(repo, "push", "-q", "origin", f"{ref}:{ref}")
    git(repo, "checkout", "-q", "main")
    return repo


class CourseArtifactsTest(unittest.TestCase):
    def test_manifest_validation_and_latest_artifact_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "src"
            write_files(folder)
            manifest = manifest_for(folder)
            validated = course_artifacts.validate_manifest(copy.deepcopy(manifest))
            self.assertEqual(validated["schema"], 1)
            entries = course_artifacts.artifact_entries(manifest)
            self.assertEqual(entries["goblet"]["tag"], "course-goblet-V2")
            self.assertEqual(entries["goblet"]["files"], {})
            self.assertEqual(entries["goblet"]["release_url"], "")
            self.assertEqual(set(entries["goblet"]["assets"]), set(FILES))

            older = copy.deepcopy(manifest["artifacts"][0])
            older["version"] = "V1"
            manifest["artifacts"].append(older)
            self.assertEqual(course_artifacts.artifact_entries(manifest)["goblet"]["version"], "V2")

            def rejects(mutate):
                bad = copy.deepcopy(manifest)
                mutate(bad)
                with self.assertRaises(ValueError):
                    course_artifacts.validate_manifest(bad)

            rejects(lambda m: m.update(schema=2))
            rejects(lambda m: m.update(artifacts={}))
            rejects(lambda m: m["artifacts"][0]["assets"].pop("lesson.mp4"))
            rejects(lambda m: m["artifacts"][0]["assets"]["index.html"].update(sha256="not-hex"))
            rejects(lambda m: m["artifacts"][0]["assets"]["index.html"].update(size=-1))
            rejects(lambda m: m["artifacts"][0]["viewer"].pop("video"))
            rejects(lambda m: m["artifacts"][0]["source"].update(kind="ftp"))
            rejects(lambda m: m["artifacts"][0]["source"].update(ref="../bad"))
            rejects(lambda m: m["artifacts"][0]["source"].update(path="/abs"))
            rejects(lambda m: m["artifacts"].append(copy.deepcopy(m["artifacts"][0])))

    def test_stage_from_git_branch_reverifies_cache_and_degrades_when_source_lost(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = init_repo_with_branch(tmp)
            source = Path(tmp) / "src"
            write_files(source)
            manifest = manifest_for(source)
            assets = Path(tmp) / "release-assets"
            logs = []
            report = course_artifacts.stage(repo, manifest, assets, log=logs.append)
            self.assertEqual(report["goblet"]["state"], "ready")
            self.assertEqual(set(report["goblet"]["actions"].values()), {"fetched + verified"})
            self.assertEqual((assets / "course-goblet-V2" / "index.html").read_bytes(), FILES["index.html"])
            self.assertEqual((assets / "course-goblet-V2" / "lesson.mp4").read_bytes(), FILES["lesson.mp4"])

            # second run re-hashes cached files instead of trusting the folder
            report = course_artifacts.stage(repo, manifest, assets)
            self.assertEqual(report["goblet"]["state"], "ready")
            self.assertEqual(set(report["goblet"]["actions"].values()), {"cached"})

            # tampered cache file is deleted and restored from the declared branch source
            (assets / "course-goblet-V2" / "lesson.mp4").write_bytes(b"tampered")
            report = course_artifacts.stage(repo, manifest, assets)
            self.assertEqual(report["goblet"]["state"], "ready")
            self.assertEqual(report["goblet"]["actions"]["lesson.mp4"], "fetched + verified")

            # once the source is gone, a tampered video becomes explicit video_missing (never ready)
            git(repo, "branch", "-D", "ci-artifacts")
            (assets / "course-goblet-V2" / "lesson.mp4").write_bytes(b"tampered")
            report = course_artifacts.stage(repo, manifest, assets)
            self.assertEqual(report["goblet"]["state"], "video_missing")
            self.assertEqual(report["goblet"]["reason"], "演示视频缺失")
            self.assertFalse((assets / "course-goblet-V2" / "lesson.mp4").exists())

    def test_git_fetch_pulls_source_only_when_needed(self):
        with tempfile.TemporaryDirectory() as tmp:
            bare = Path(tmp) / "remote.git"
            subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
            repo = init_repo_with_branch(tmp, remote=bare)
            git(repo, "branch", "-D", "ci-artifacts")
            source = Path(tmp) / "src"
            write_files(source)
            manifest = manifest_for(source)
            assets = Path(tmp) / "release-assets"
            logs = []
            report = course_artifacts.stage(repo, manifest, assets, fetch_refs=True, log=logs.append)
            self.assertEqual(report["goblet"]["state"], "ready")
            self.assertTrue(any("git fetch origin ci-artifacts: ok" in line for line in logs))

            # all files verified in cache -> fetch is skipped; deleting the remote must not break it
            shutil.rmtree(bare)
            logs.clear()
            report = course_artifacts.stage(repo, manifest, assets, fetch_refs=True, log=logs.append)
            self.assertEqual(report["goblet"]["state"], "ready")
            self.assertEqual(logs, [])

            # missing file + unreachable remote (fresh runner has no fetched ref) -> degraded, not a crash
            git(repo, "update-ref", "-d", "refs/remotes/origin/ci-artifacts")
            (assets / "course-goblet-V2" / "lesson.mp4").unlink()
            report = course_artifacts.stage(repo, manifest, assets, fetch_refs=True, log=logs.append)
            self.assertEqual(report["goblet"]["state"], "video_missing")
            self.assertTrue(any("git fetch origin ci-artifacts: failed" in line for line in logs))

    def test_cli_stage_and_verify_json_strict(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = init_repo_with_branch(tmp)
            source = Path(tmp) / "src"
            write_files(source)
            manifest = manifest_for(source)
            manifest_path = Path(tmp) / "artifacts.index.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            assets = Path(tmp) / "release-assets"
            buffer = StringIO()
            with redirect_stdout(buffer), redirect_stderr(StringIO()):
                code = course_artifacts.main(["stage", "--manifest", str(manifest_path),
                                              "--assets-dir", str(assets), "--root", str(repo), "--json"])
            self.assertEqual(code, 0)
            payload = json.loads(buffer.getvalue())
            self.assertEqual(payload["goblet"]["state"], "ready")
            with redirect_stdout(StringIO()):
                code = course_artifacts.main(["verify", "--manifest", str(manifest_path),
                                              "--assets-dir", str(assets), "--strict"])
            self.assertEqual(code, 0)
            (assets / "course-goblet-V2" / "lesson.mp4").unlink()
            with redirect_stdout(StringIO()):
                code = course_artifacts.main(["verify", "--manifest", str(manifest_path),
                                              "--assets-dir", str(assets), "--strict"])
            self.assertEqual(code, 1)

    def test_record_updates_manifest_from_build_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "out"
            write_files(folder)
            (folder / "extra.txt").write_text("ignored", encoding="utf-8")
            first = course_artifacts.record(None, "goblet", "V2", folder, "ci-artifacts")
            self.assertEqual(first["schema"], 1)
            entry = first["artifacts"][0]
            self.assertEqual(entry["source"], {"kind": "git-branch", "ref": "ci-artifacts", "path": "course-goblet-V2"})
            self.assertEqual(entry["viewer"], {"html": "index.html", "video": "lesson.mp4", "poster": "cover.jpg"})
            self.assertEqual(set(entry["assets"]), set(FILES))
            self.assertEqual(entry["assets"], assets_meta(folder))

            # recording another course preserves goblet; re-recording replaces in place and sorts
            second_folder = Path(tmp) / "bow"
            write_files(second_folder)
            (second_folder / "cover.jpg").unlink()  # poster is optional
            second = course_artifacts.record(first, "bow", "V1", second_folder, "ci-artifacts")
            self.assertEqual([(item["course"], item["version"]) for item in second["artifacts"]],
                             [("bow", "V1"), ("goblet", "V2")])
            self.assertEqual(second["artifacts"][0]["viewer"], {"html": "index.html", "video": "lesson.mp4"})
            third = course_artifacts.record(second, "goblet", "V2", second_folder, "ci-artifacts")
            self.assertEqual(len(third["artifacts"]), 2)
            expected = {name: meta for name, meta in assets_meta(folder).items() if name != "cover.jpg"}
            self.assertEqual(course_artifacts.artifact_entries(third)["goblet"]["assets"], expected)

            # missing required viewer file, empty file, and bad identifiers fail loudly
            (second_folder / "lesson.mp4").unlink()
            with self.assertRaises(ValueError):
                course_artifacts.record(first, "bow", "V1", second_folder, "ci-artifacts")
            (second_folder / "index.html").write_bytes(b"")
            with self.assertRaises(ValueError):
                course_artifacts.record(first, "bow", "V1", second_folder, "ci-artifacts")
            with self.assertRaises(ValueError):
                course_artifacts.record(first, "Goblet!", "V1", folder, "ci-artifacts")
            with self.assertRaises(ValueError):
                course_artifacts.record(first, "goblet", "2.0", folder, "ci-artifacts")

    def test_record_proves_source_identity_only_from_matching_build_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "src"
            write_files(folder)
            legacy = course_artifacts.record(None, "goblet", "V2", folder, "ci-artifacts")
            self.assertNotIn("course_sha256", legacy["artifacts"][0])
            self.assertNotIn("inputs", course_artifacts.artifact_entries(legacy)["goblet"])
            receipt = {"schema": 1, "course_sha256": "a"*64,
                       "artifacts": {name: meta["sha256"] for name, meta in assets_meta(folder).items()}}
            path = folder / "build-inputs.json"
            path.write_text(json.dumps(receipt))
            current = course_artifacts.record(None, "goblet", "V2", folder, "ci-artifacts")
            self.assertEqual(current["artifacts"][0]["course_sha256"], "a"*64)
            self.assertEqual(course_artifacts.artifact_entries(current)["goblet"]["inputs"]["course_sha256"], "a"*64)
            for name in ("index.html", "lesson.mp4", "cover.jpg"):
                bad = copy.deepcopy(receipt)
                bad["artifacts"][name] = "b"*64
                path.write_text(json.dumps(bad))
                with self.assertRaisesRegex(ValueError, "viewer assets disagree"):
                    course_artifacts.record(None, "goblet", "V2", folder, "ci-artifacts")
            for invalid in ("not-json", json.dumps({**receipt, "schema": True}),
                            json.dumps({**receipt, "course_sha256": "bad"})):
                path.write_text(invalid)
                with self.assertRaises(ValueError):
                    course_artifacts.record(None, "goblet", "V2", folder, "ci-artifacts")


    def test_cli_record_roundtrip_and_obsolete_self_hosted_workflow_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "out"
            write_files(folder)
            manifest_path = Path(tmp) / "artifacts.index.json"
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = course_artifacts.main(["record", "--manifest", str(manifest_path), "--course", "goblet",
                                              "--version", "V2", "--folder", str(folder)])
            self.assertEqual(code, 0)
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(payload, course_artifacts.record(None, "goblet", "V2", folder, "ci-artifacts"))
            self.assertTrue(manifest_path.read_text(encoding="utf-8").endswith("\n"))
            # re-running with identical bytes leaves the file identical (idempotent)
            before = manifest_path.read_text(encoding="utf-8")
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                self.assertEqual(course_artifacts.main(["record", "--manifest", str(manifest_path), "--course", "goblet",
                                                        "--version", "V2", "--folder", str(folder)]), 0)
            self.assertEqual(manifest_path.read_text(encoding="utf-8"), before)

        self.assertFalse(
            (ROOT / ".github" / "workflows" / "course-artifacts.yml").exists(),
            "obsolete self-hosted Course artifacts workflow must stay removed from the Actions sidebar",
        )


if __name__ == "__main__":
    unittest.main()

class ReleaseSourceTest(unittest.TestCase):
    """A Pages artifact may come from a pinned GitHub Release instead of a git branch."""

    def release_manifest(self, folder, tag="course-quarry-procedural-V1"):
        return {
            "schema": 1,
            "artifacts": [{
                "course": "quarry-procedural", "version": "V1",
                "source": {"kind": "github-release", "repo": "eghrhegpe/Blender-Ai-Motion-Studio",
                           "tag": tag},
                "assets": {name: meta for name, meta in assets_meta(folder).items()
                           if name != "cover.jpg"},
                "viewer": {"html": "index.html", "video": "lesson.mp4"},
            }],
        }

    def test_validation_accepts_pinned_tag_and_refuses_movable_refs(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_files(tmp)
            data = self.release_manifest(tmp)
            course_artifacts.validate_manifest(data)
            for bad in ("latest", "course-quarry-procedural-latest", "master", "refs/heads/x",
                        "course-quarry-procedural-V2", ""):
                broken = copy.deepcopy(data)
                broken["artifacts"][0]["source"]["tag"] = bad
                with self.assertRaises(ValueError, msg=bad):
                    course_artifacts.validate_manifest(broken)
            broken = copy.deepcopy(data)
            broken["artifacts"][0]["source"]["repo"] = "no-slash"
            with self.assertRaises(ValueError):
                course_artifacts.validate_manifest(broken)

    def test_stage_downloads_from_release_then_trusts_verified_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "built"
            write_files(source)
            manifest = self.release_manifest(source)
            assets = Path(tmp) / "release-assets"
            calls = []

            def fake(repo, tag, name, timeout=120):
                calls.append((repo, tag, name))
                data = (source / name).read_bytes()
                return data if name != "cover.jpg" else None

            with unittest.mock.patch.object(course_artifacts, "_download_release", fake):
                report = course_artifacts.stage(Path(tmp), manifest, assets)
                self.assertEqual(report["quarry-procedural"]["state"], "ready")
                self.assertEqual(report["quarry-procedural"]["actions"],
                                 {"index.html": "fetched + verified", "lesson.mp4": "fetched + verified"})
                self.assertIn(("eghrhegpe/Blender-Ai-Motion-Studio", "course-quarry-procedural-V1",
                               "lesson.mp4"), calls)
                calls.clear()
                again = course_artifacts.stage(Path(tmp), manifest, assets)
                self.assertEqual(again["quarry-procedural"]["actions"],
                                 {"index.html": "cached", "lesson.mp4": "cached"})
                self.assertEqual(calls, [])

    def test_declared_geometry_role_is_staged_like_any_viewer_asset(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "built"
            write_files(source)
            (source / "lesson-geometry.mp4").write_bytes(b"panel-free")
            manifest = self.release_manifest(source)
            manifest["artifacts"][0]["assets"]["lesson-geometry.mp4"] = {
                "sha256": hashlib.sha256(b"panel-free").hexdigest(), "size": len(b"panel-free")}
            manifest["artifacts"][0]["viewer"]["geometry"] = "lesson-geometry.mp4"
            course_artifacts.validate_manifest(manifest)
            assets = Path(tmp) / "release-assets"
            with unittest.mock.patch.object(course_artifacts, "_download_release",
                                            lambda repo, tag, name, timeout=120: (source / name).read_bytes()):
                report = course_artifacts.stage(Path(tmp), manifest, assets)
            self.assertEqual(report["quarry-procedural"]["state"], "ready")
            self.assertEqual(report["quarry-procedural"]["actions"]["lesson-geometry.mp4"],
                             "fetched + verified")
            # Declaring the role but not listing its bytes is rejected outright.
            broken = copy.deepcopy(manifest)
            broken["artifacts"][0]["assets"].pop("lesson-geometry.mp4")
            with self.assertRaises(ValueError):
                course_artifacts.validate_manifest(broken)

    def test_missing_release_asset_fails_strict_release_but_still_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "built"
            write_files(source)
            manifest = self.release_manifest(source)
            index = Path(tmp) / "artifacts.index.json"
            course_artifacts.write_manifest(index, manifest)
            assets = Path(tmp) / "release-assets"
            with unittest.mock.patch.object(course_artifacts, "_download_release",
                                            lambda *a, **k: None):
                course_artifacts.stage(Path(tmp), manifest, assets)
                out, err = StringIO(), StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    code = course_artifacts.main(["verify", "--manifest", str(index),
                                                  "--assets-dir", str(assets), "--strict-release"])
            self.assertEqual(code, 1)
            self.assertIn("release asset missing or mismatched", err.getvalue())

    def test_mismatched_release_bytes_are_discarded(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "built"
            write_files(source)
            manifest = self.release_manifest(source)
            assets = Path(tmp) / "release-assets"
            with unittest.mock.patch.object(course_artifacts, "_download_release",
                                            lambda *a, **k: b"tampered"):
                report = course_artifacts.stage(Path(tmp), manifest, assets)
            self.assertNotEqual(report["quarry-procedural"]["state"], "ready")
            self.assertEqual(report["quarry-procedural"]["actions"]["lesson.mp4"], "mismatch")
            self.assertFalse((assets / "course-quarry-procedural-V1" / "lesson.mp4").exists())
