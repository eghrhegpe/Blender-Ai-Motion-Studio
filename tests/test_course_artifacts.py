# test-suite: unit order=7
"""Contract tests for course_artifacts.py: manifest schema, release-only staging, cache re-verification."""
from contextlib import redirect_stderr, redirect_stdout
import copy
import hashlib
from io import StringIO
import json
from pathlib import Path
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


def manifest_for(folder, course="goblet", version="V2", tag=None):
    return {
        "schema": 1,
        "artifacts": [{
            "course": course, "version": version,
            "source": {"kind": "github-release", "repo": course_artifacts.DEFAULT_REPO,
                       "tag": tag or f"course-{course}-{version}"},
            "assets": assets_meta(folder),
            "viewer": {"html": "index.html", "video": "lesson.mp4", "poster": "cover.jpg"},
        }],
    }


def release_from(source):
    """A fake `_download_release` that serves the fixture bytes, and nothing else."""
    def fake(repo, tag, name, timeout=120):
        path = Path(source) / name
        return path.read_bytes() if path.is_file() else None
    return fake


def source_package(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in {
        "index.html": b"<html>source viewer</html>",
        "park.html": b"<html>steps</html>",
        "source.json": (ROOT / "scripts/course_sources/opus-park.json").read_bytes(),
        "LICENSE.upstream": (ROOT / "workbench/benchmark-to-tutorial/LICENSE.upstream").read_bytes(),
        "course.json": json.dumps({"format": "source-viewer-v1", "pages": [
            {"title": "Voxel atlas", "file": "park.html", "steps": [{"title": "step"}]}
        ]}).encode(),
        "audit.json": b"{}",
    }.items():
        (folder / name).write_bytes(data)
    return source_manifest(folder)


def source_manifest(folder, regenerate=True):
    if regenerate:
        hashes = {p.name: course_artifacts._file_meta(p)["sha256"]
                  for p in folder.iterdir() if p.name != "checksums.json"}
        (folder / "checksums.json").write_text(json.dumps(hashes), encoding="utf-8")
    assets = {p.name: course_artifacts._file_meta(p) for p in folder.iterdir()}
    return {"schema": 1, "artifacts": [{
        "course": "opus-park", "version": "V1", "kind": "source-viewer-v1",
        "source": {"kind": "github-release", "repo": course_artifacts.DEFAULT_REPO,
                   "tag": "course-opus-park-V1"},
        "viewer": {"html": "index.html"}, "assets": assets,
        "attachments": sorted(set(assets) - {"index.html"}),
    }]}


class SharedMediaRoleTest(unittest.TestCase):
    def test_first_archive_body_has_two_roles_and_one_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, cache = Path(tmp) / "source", Path(tmp) / "cache"
            write_files(source)
            manifest = manifest_for(source)
            row = manifest["artifacts"][0]
            row["viewer"] = {"geometry": "lesson.mp4", **row["viewer"]}
            course_artifacts.validate_manifest(manifest)
            with unittest.mock.patch.object(course_artifacts, "_download_release",
                                            side_effect=release_from(source)) as download:
                report = course_artifacts.stage(ROOT, manifest, cache)["goblet"]
                self.assertEqual(report["state"], "ready")
                self.assertEqual(report["roles"]["geometry"], report["roles"]["video"])
                self.assertEqual(sum(c.args[2] == "lesson.mp4" for c in download.call_args_list), 1)
                self.assertEqual(download.call_count, len(FILES))
                download.reset_mock()
                course_artifacts.stage(ROOT, manifest, cache)
                self.assertEqual(download.call_count, 0)


class SourcePackageTest(unittest.TestCase):
    def test_prepare_source_release_requires_content_addressed_complete_package(self):
        from course_sources.prepare_release import prepare
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "generated"
            original = source_package(folder)["artifacts"][0]
            with self.assertRaisesRegex(ValueError, "checksums.json digest"):
                prepare("opus-park", "V1", folder, ROOT)
            addressed = folder.with_name(original["assets"]["checksums.json"]["sha256"])
            folder.rename(addressed)
            entry, course = prepare("opus-park", "V1", addressed, ROOT)
            self.assertEqual(entry, original)
            self.assertEqual(course["format"], "source-viewer-v1")
            (addressed / "unreviewed.html").write_text("not approved")
            with self.assertRaisesRegex(ValueError, "exactly"):
                prepare("opus-park", "V1", addressed, ROOT)

    def test_stage_complete_bundle_and_reject_missing_child(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            manifest = source_package(source)
            course_artifacts.validate_manifest(manifest)
            assets = Path(tmp) / "cache"
            with unittest.mock.patch.object(course_artifacts, "_download_release", release_from(source)):
                report = course_artifacts.stage(ROOT, manifest, assets)
                self.assertEqual(report["opus-park"]["state"], "ready")
                self.assertEqual(set(report["opus-park"]["actions"]), set(manifest["artifacts"][0]["assets"]))
                self.assertNotIn("video", report["opus-park"]["roles"])
                cached = assets / "course-opus-park-V1" / "park.html"
                cached.unlink()
                (source / "park.html").unlink()
                report = course_artifacts.stage(ROOT, manifest, assets)
                self.assertEqual(report["opus-park"]["state"], "unavailable")

    def test_contract_rejects_film_unknown_source_and_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = source_package(Path(tmp))
            for mutate in (
                lambda row: row["viewer"].update(video="park.html"),
                lambda row: row.update(course="unknown"),
                lambda row: row["assets"].pop("audit.json"),
                lambda row: row.update(cover_provenance={}),
                lambda row: row.update(kind="unknown"),
            ):
                broken = copy.deepcopy(manifest)
                mutate(broken["artifacts"][0])
                with self.assertRaises(ValueError):
                    course_artifacts.validate_manifest(broken)

    def test_package_checks_content_even_when_registry_hash_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "src"
            for name, payload, rehash, error in (
                ("source.json", b"{}", True, "reviewed pin"),
                ("LICENSE.upstream", b"wrong", True, "reviewed copy"),
                ("checksums.json", b"{}", False, "checksum inventory"),
                ("course.json", b'{"format":"source-viewer-v1","pages":[{"title":"Bad","file":"missing.html","steps":[1]}]}',
                 True, "page inventory"),
            ):
                source_package(folder)
                (folder / name).write_bytes(payload)
                row = source_manifest(folder, regenerate=rehash)["artifacts"][0]
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, error):
                    course_artifacts.verify_source_package(ROOT, row, folder)


class CourseArtifactsTest(unittest.TestCase):
    def test_cover_provenance_explicit_resize_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            write_files(folder)
            manifest=manifest_for(folder)
            row=manifest["artifacts"][0]
            row["viewer"].update(geometry="geometry.mp4",intro="intro.mp4")
            row["assets"].update({"geometry.mp4":{"sha256":"1"*64,"size":1},
                                  "intro.mp4":{"sha256":"2"*64,"size":1}})
            row.update(intro_frames=90,intro_source_sha256="1"*64)
            proof={"schema":"bams-film-frame-cover-v1","course":row["course"],"release":row["version"],
                   "frame":0,"width":1200,"height":675,"sourceVideoSha256":"2"*64,
                   "coverSha256":row["assets"]["cover.jpg"]["sha256"],"pixelSha256":"3"*64}
            row["cover_provenance"]=proof
            for resize in ("Pillow LANCZOS, RGB, 16:9 full-frame",
                           "Pillow LANCZOS, RGB, full-frame contain 16:9, pad RGB 14,20,24"):
                proof["resize"]=resize
                course_artifacts.validate_manifest(manifest)
            for resize in ("Pillow LANCZOS, RGB, centered 16:9 safe area","contain",None):
                proof["resize"]=resize
                with self.assertRaisesRegex(ValueError,"cover_provenance"):
                    course_artifacts.validate_manifest(manifest)

    def test_manifest_validation_and_latest_artifact_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "src"
            write_files(folder)
            manifest = manifest_for(folder)
            validated = course_artifacts.validate_manifest(copy.deepcopy(manifest))
            self.assertEqual(validated["schema"], 1)
            entries = course_artifacts.artifact_entries(manifest)
            self.assertEqual(entries["goblet"]["tag"], "course-goblet-V2")
            base = "https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases"
            self.assertEqual(entries["goblet"]["files"], {name: f"{base}/download/course-goblet-V2/{name}" for name in FILES})
            self.assertEqual(entries["goblet"]["release_url"], f"{base}/tag/course-goblet-V2")
            self.assertEqual(set(entries["goblet"]["assets"]), set(FILES))

            for unsafe in ("..\\escape.mp4", "folder\\video.mp4"):
                bad = copy.deepcopy(manifest)
                artifact = bad["artifacts"][0]
                artifact["assets"][unsafe] = artifact["assets"].pop("lesson.mp4")
                artifact["viewer"]["video"] = unsafe
                with self.assertRaisesRegex(ValueError, "unsafe file name"):
                    course_artifacts.validate_manifest(bad)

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

    def test_stage_from_release_reverifies_cache_and_degrades_when_release_lost(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            write_files(source)
            manifest = manifest_for(source)
            assets = Path(tmp) / "release-assets"
            logs = []
            with unittest.mock.patch.object(course_artifacts, "_download_release", release_from(source)):
                report = course_artifacts.stage(Path(tmp), manifest, assets, log=logs.append)
                self.assertEqual(report["goblet"]["state"], "ready")
                self.assertEqual(set(report["goblet"]["actions"].values()), {"fetched + verified"})
                self.assertEqual((assets / "course-goblet-V2" / "lesson.mp4").read_bytes(), FILES["lesson.mp4"])

                # second run re-hashes cached files instead of trusting the folder
                report = course_artifacts.stage(Path(tmp), manifest, assets)
                self.assertEqual(report["goblet"]["state"], "ready")
                self.assertEqual(set(report["goblet"]["actions"].values()), {"cached"})

                # tampered cache file is deleted and restored from the pinned release
                (assets / "course-goblet-V2" / "lesson.mp4").write_bytes(b"tampered")
                report = course_artifacts.stage(Path(tmp), manifest, assets)
                self.assertEqual(report["goblet"]["actions"]["lesson.mp4"], "fetched + verified")

            # once the release is gone, a tampered video becomes explicit video_missing (never ready)
            (assets / "course-goblet-V2" / "lesson.mp4").write_bytes(b"tampered")
            with unittest.mock.patch.object(course_artifacts, "_download_release",
                                            lambda *a, **k: None):
                report = course_artifacts.stage(Path(tmp), manifest, assets, log=logs.append)
            self.assertEqual(report["goblet"]["state"], "video_missing")
            self.assertEqual(report["goblet"]["reason"], "演示视频缺失")
            self.assertFalse((assets / "course-goblet-V2" / "lesson.mp4").exists())

    def test_checked_in_manifest_has_exactly_one_publishing_channel(self):
        manifest = course_artifacts.load_public_manifest(ROOT)
        for entry in manifest["artifacts"]:
            source = entry["source"]
            self.assertEqual(source["kind"], "github-release", entry["course"])
            self.assertEqual(source["tag"], f"course-{entry['course']}-{entry['version']}",
                             "每个 (course, version) 只能由一个固定 tag 提供")

    def test_a_branch_can_no_longer_be_a_publishing_source(self):
        # Two channels let one course be "released" twice and drift; the manifest
        # must refuse a branch outright instead of quietly staging from it.
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            write_files(source)
            manifest = manifest_for(source)
            manifest["artifacts"][0]["source"] = {"kind": "git-branch", "ref": "ci-artifacts",
                                                  "path": "course-goblet-V2"}
            with self.assertRaisesRegex(ValueError, "已停用"):
                course_artifacts.validate_manifest(manifest)

    def test_cli_stage_and_verify_json_strict(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "src"
            write_files(source)
            manifest = manifest_for(source)
            manifest_path = Path(tmp) / "artifacts.index.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            assets = Path(tmp) / "release-assets"
            buffer = StringIO()
            with unittest.mock.patch.object(course_artifacts, "_download_release", release_from(source)):
                with redirect_stdout(buffer), redirect_stderr(StringIO()):
                    code = course_artifacts.main(["stage", "--manifest", str(manifest_path),
                                                  "--assets-dir", str(assets), "--root", str(tmp), "--json"])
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
            first = course_artifacts.record(None, "goblet", "V2", folder)
            self.assertEqual(first["schema"], 1)
            entry = first["artifacts"][0]
            self.assertEqual(entry["source"], {"kind": "github-release",
                                               "repo": course_artifacts.DEFAULT_REPO,
                                               "tag": "course-goblet-V2"})
            self.assertEqual(entry["viewer"], {"html": "index.html", "video": "lesson.mp4", "poster": "cover.jpg"})
            self.assertEqual(set(entry["assets"]), set(FILES))
            self.assertEqual(entry["assets"], assets_meta(folder))

            # recording another course preserves goblet; re-recording replaces in place and sorts
            second_folder = Path(tmp) / "bow"
            write_files(second_folder)
            (second_folder / "cover.jpg").unlink()  # poster is optional
            second = course_artifacts.record(first, "bow", "V1", second_folder)
            self.assertEqual([(item["course"], item["version"]) for item in second["artifacts"]],
                             [("bow", "V1"), ("goblet", "V2")])
            self.assertEqual(second["artifacts"][0]["viewer"], {"html": "index.html", "video": "lesson.mp4"})
            third = course_artifacts.record(second, "goblet", "V2", second_folder)
            self.assertEqual(len(third["artifacts"]), 2)
            expected = {name: meta for name, meta in assets_meta(folder).items() if name != "cover.jpg"}
            self.assertEqual(course_artifacts.artifact_entries(third)["goblet"]["assets"], expected)

            # missing required viewer file, empty file, and bad identifiers fail loudly
            (second_folder / "lesson.mp4").unlink()
            with self.assertRaises(ValueError):
                course_artifacts.record(first, "bow", "V1", second_folder)
            (second_folder / "index.html").write_bytes(b"")
            with self.assertRaises(ValueError):
                course_artifacts.record(first, "bow", "V1", second_folder)
            with self.assertRaises(ValueError):
                course_artifacts.record(first, "Goblet!", "V1", folder, "ci-artifacts")
            with self.assertRaises(ValueError):
                course_artifacts.record(first, "goblet", "2.0", folder, "ci-artifacts")

    def test_record_proves_source_identity_only_from_matching_build_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "src"
            write_files(folder)
            legacy = course_artifacts.record(None, "goblet", "V2", folder)
            self.assertNotIn("course_sha256", legacy["artifacts"][0])
            self.assertNotIn("inputs", course_artifacts.artifact_entries(legacy)["goblet"])
            receipt = {"schema": 1, "course_sha256": "a"*64,
                       "artifacts": {name: meta["sha256"] for name, meta in assets_meta(folder).items()}}
            path = folder / "build-inputs.json"
            path.write_text(json.dumps(receipt))
            current = course_artifacts.record(None, "goblet", "V2", folder)
            self.assertEqual(current["artifacts"][0]["course_sha256"], "a"*64)
            self.assertEqual(course_artifacts.artifact_entries(current)["goblet"]["inputs"]["course_sha256"], "a"*64)
            for name in ("index.html", "lesson.mp4", "cover.jpg"):
                bad = copy.deepcopy(receipt)
                bad["artifacts"][name] = "b"*64
                path.write_text(json.dumps(bad))
                with self.assertRaisesRegex(ValueError, "viewer assets disagree"):
                    course_artifacts.record(None, "goblet", "V2", folder)
            for invalid in ("not-json", json.dumps({**receipt, "schema": True}),
                            json.dumps({**receipt, "course_sha256": "bad"})):
                path.write_text(invalid)
                with self.assertRaises(ValueError):
                    course_artifacts.record(None, "goblet", "V2", folder)


    def test_cli_record_rejected_and_obsolete_self_hosted_workflow_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "out"
            write_files(folder)
            manifest_path = Path(tmp) / "artifacts.index.json"
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                course_artifacts.main(["record", "--manifest", str(manifest_path), "--course", "goblet",
                                       "--version", "V2", "--folder", str(folder)])
            self.assertFalse(manifest_path.exists(), "retired branch CLI must not write a live manifest")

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
