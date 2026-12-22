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


if __name__ == "__main__":
    unittest.main()