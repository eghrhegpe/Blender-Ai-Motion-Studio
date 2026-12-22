"""TDD checks for inset plan provenance: bind plans to actual current build files."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "tools"))
import detail_inset  # noqa: E402
import inset_course_preview as icp  # noqa: E402
import inset_production_preview as ipp  # noqa: E402
import inset_preview_shared as ips  # noqa: E402
import inset_provenance as ip  # noqa: E402
import share  # noqa: E402


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def make_course(root, *, name="demo", files=None, engine=None, pipeline="c" * 64,
                course_sha="a" * 64, receipt=True):
    course_dir = Path(root) / "output" / name
    course_dir.mkdir(parents=True)
    files = dict(files or {
        "lesson.meta.json": b'{"title": "demo", "steps": []}',
        "lesson.ir.json": b'{"steps": []}',
        "mesh.json": b"[[], []]",
        "topology.json": b"[]",
        "lesson.mp4": b"video-bytes",
    })
    for fn, data in files.items():
        (course_dir / fn).write_bytes(data)
    if receipt:
        rec = {
            "schema": 1,
            "course_sha256": course_sha,
            "engine": engine or {"render.py": "b" * 64},
            "pipeline_sha256": pipeline,
            "artifacts": {"lesson.mp4": _sha(files["lesson.mp4"])},
        }
        (course_dir / "build-inputs.json").write_text(json.dumps(rec), encoding="utf8")
    return course_dir


class InsetProvenanceTests(unittest.TestCase):
    def test_build_provenance_collects_actual_file_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            cdir = make_course(tmp)
            prov = ip.build_provenance(cdir)
            self.assertEqual(prov["schema"], "inset-provenance-v2")
            self.assertEqual(prov["course_sha256"], "a" * 64)
            self.assertEqual(prov["pipeline_sha256"], "c" * 64)
            self.assertEqual(set(prov["files"]), {
                "lesson.meta.json", "lesson.ir.json", "mesh.json", "topology.json", "lesson.mp4"})
            for fn, digest in prov["files"].items():
                self.assertEqual(digest, _sha((cdir / fn).read_bytes()))

    def test_every_tracked_file_change_rejects_stale_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            cdir = make_course(tmp)
            report = {"provenance": ip.build_provenance(cdir)}
            self.assertTrue(ip.validate_provenance(report, ip.build_provenance(cdir)))
            for fn in ("lesson.meta.json", "lesson.ir.json", "mesh.json", "topology.json"):
                with self.subTest(changed=fn):
                    original = (cdir / fn).read_bytes()
                    try:
                        (cdir / fn).write_bytes(original + b" ")
                        with self.assertRaises(ValueError):
                            ip.validate_provenance(report, ip.build_provenance(cdir))
                    finally:
                        (cdir / fn).write_bytes(original)

    def test_lesson_mp4_change_rejected_by_receipt_and_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            cdir = make_course(tmp)
            report = {"provenance": ip.build_provenance(cdir)}
            (cdir / "lesson.mp4").write_bytes(b"changed-video")
            with self.assertRaisesRegex(ValueError, "lesson.mp4"):
                ip.build_provenance(cdir)
            # Even if build-inputs is edited to match the new video, the old report is stale.
            rec = json.loads((cdir / "build-inputs.json").read_text())
            rec["artifacts"]["lesson.mp4"] = _sha(b"changed-video")
            (cdir / "build-inputs.json").write_text(json.dumps(rec))
            with self.assertRaisesRegex(ValueError, "stale"):
                ip.validate_provenance(report, ip.build_provenance(cdir))

    def test_build_inputs_mismatch_and_missing_receipt_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            cdir = make_course(tmp)
            rec = json.loads((cdir / "build-inputs.json").read_text())
            rec["artifacts"]["lesson.mp4"] = "d" * 64
            (cdir / "build-inputs.json").write_text(json.dumps(rec))
            with self.assertRaisesRegex(ValueError, "lesson.mp4"):
                ip.build_provenance(cdir)
        with tempfile.TemporaryDirectory() as tmp:
            cdir = make_course(tmp, receipt=False)
            with self.assertRaisesRegex(ValueError, "build-inputs.json"):
                ip.build_provenance(cdir)

    def test_missing_or_malformed_provenance_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            cdir = make_course(tmp)
            current = ip.build_provenance(cdir)
            no_planner = dict(current)
            no_planner.pop("planner_sha256")
            for report in ({}, {"provenance": None}, {"provenance": {}},
                           {"provenance": {"schema": "wrong"}},
                           {"provenance": dict(current, schema="wrong")},
                           {"provenance": no_planner},
                           {"provenance": dict(current, planner_sha256="0" * 64)}):
                with self.subTest(report=report):
                    with self.assertRaises(ValueError):
                        ip.validate_provenance(report, current)

    def test_old_report_same_title_different_build_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = make_course(Path(tmp) / "a", course_sha="a" * 64)
            b = make_course(Path(tmp) / "b", files={
                "lesson.meta.json": b'{"title": "demo", "steps": []}',
                "lesson.ir.json": b'{"steps": [1]}',
                "mesh.json": b"[[], []]",
                "topology.json": b"[]",
                "lesson.mp4": b"video-bytes",
            }, course_sha="e" * 64)
            old = {"title": "demo", "course": "demo", "provenance": ip.build_provenance(a)}
            with self.assertRaisesRegex(ValueError, "stale"):
                ip.validate_provenance(old, ip.build_provenance(b))

    def test_runtime_engine_and_pipeline_are_part_of_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            actual_engine = ip.engine_hashes(ROOT / "engine")
            actual_pipeline = ip.sha256_file(ROOT / "studio.py")
            cdir = make_course(tmp, engine=actual_engine, pipeline=actual_pipeline)
            prov = ip.build_provenance(cdir)
            self.assertTrue(ip.validate_runtime_identity(prov, ROOT))
            bad_engine = dict(prov, engine_sha256="0" * 64)
            with self.assertRaisesRegex(ValueError, "runtime"):
                ip.validate_runtime_identity(bad_engine, ROOT)
            bad_pipeline = dict(prov, pipeline_sha256="0" * 64)
            with self.assertRaisesRegex(ValueError, "runtime"):
                ip.validate_runtime_identity(bad_pipeline, ROOT)


    def test_shared_gate_rejects_stale_and_changed_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            fake_root = tmp / "repo"
            (fake_root / "engine").mkdir(parents=True)
            (fake_root / "engine" / "render.py").write_text("v1\n", encoding="utf8")
            (fake_root / "tools").mkdir()
            (fake_root / "tools" / "semantic_inset_shadow.py").write_text("TRIGGER_RATIO = 0.12\n", encoding="utf8")
            (fake_root / "studio.py").write_text("# pipeline v1\n", encoding="utf8")
            cdir = make_course(
                tmp / "courses",
                engine=ip.engine_hashes(fake_root / "engine"),
                pipeline=ip.sha256_file(fake_root / "studio.py"),
            )
            report = {"provenance": ip.build_provenance(cdir, repo_root=fake_root)}
            self.assertEqual(
                ips.verify_preview_report(cdir, report, fake_root), report["provenance"])
            (fake_root / "engine" / "render.py").write_text("v2\n", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "runtime"):
                ips.verify_preview_report(cdir, report, fake_root)
            (fake_root / "engine" / "render.py").write_text("v1\n", encoding="utf8")
            meta = cdir / "lesson.meta.json"
            meta.write_bytes(meta.read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "stale"):
                ips.verify_preview_report(cdir, report, fake_root)

    def test_default_shadow_report_auto_detects_course_specific_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            cdir = tmp / "build" / "output" / "tshirt-z"
            cdir.mkdir(parents=True)
            evidence = tmp / "evidence"
            evidence.mkdir()
            with self.assertRaises(FileNotFoundError):
                ips.default_shadow_report(cdir, evidence)
            legacy = evidence / "semantic-inset-tshirt-z.json"
            legacy.write_text("{}", encoding="utf8")
            self.assertEqual(ips.default_shadow_report(cdir, evidence), legacy)
            current = evidence / "semantic-inset-tshirt-z-provenance.json"
            current.write_text("{}", encoding="utf8")
            (evidence / "semantic-inset-goblet-provenance.json").write_text("{}", encoding="utf8")
            self.assertEqual(ips.default_shadow_report(cdir, evidence), current)

    def test_runtime_identity_scopes_to_actual_preview_dependencies(self):
        modules = ip.runtime_engine_modules(ROOT)
        for required in ("detail_inset", "share", "render_plan", "theme", "typeface",
                         "presentation", "layout_preflight", "scene", "timeline"):
            self.assertIn(required, modules)
        self.assertNotIn("inset_provenance", modules)
        self.assertFalse(any(name.startswith("zero_rule_") for name in modules))

    def test_unrelated_engine_research_file_does_not_invalidate_runtime(self):
        actual_engine = ip.engine_hashes(ROOT / "engine")
        actual_pipeline = ip.sha256_file(ROOT / "studio.py")
        with tempfile.TemporaryDirectory() as tmp:
            cdir = make_course(tmp, engine=actual_engine, pipeline=actual_pipeline)
            prov = ip.build_provenance(cdir)
            self.assertTrue(ip.validate_runtime_identity(prov, ROOT))
            bad = dict(prov, engine_sha256="0" * 64)
            with self.assertRaisesRegex(ValueError, "runtime"):
                ip.validate_runtime_identity(bad, ROOT)

    def test_changed_render_dependency_in_receipt_is_rejected(self):
        actual_engine = dict(ip.engine_hashes(ROOT / "engine"))
        actual_pipeline = ip.sha256_file(ROOT / "studio.py")
        with tempfile.TemporaryDirectory() as tmp:
            cdir = make_course(tmp, engine=actual_engine, pipeline=actual_pipeline)
            prov = ip.build_provenance(cdir)
            bad_engine = dict(actual_engine)
            bad_engine["detail_inset.py"] = "0" * 64
            cdir2 = make_course(Path(tmp) / "b", engine=bad_engine, pipeline=actual_pipeline)
            prov2 = ip.build_provenance(cdir2)
            with self.assertRaisesRegex(ValueError, "runtime"):
                ip.validate_runtime_identity(prov2, ROOT)

    def test_planner_source_identity_auto_discovers_entry_and_imports(self):
        files = ip.planner_source_files(ROOT)
        self.assertIn("tools/semantic_inset_shadow.py", files)
        self.assertIn("tools/composition_shadow.py", files)
        self.assertIn("engine/detail_inset.py", files)
        self.assertIn("engine/render_plan.py", files)
        self.assertIn("engine/share.py", files)
        self.assertNotIn("engine/inset_provenance.py", files)
        self.assertEqual(len(ip.runtime_identity(ROOT)["planner_sha256"]), 64)

    def test_planner_source_change_rejects_report_and_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            fake_root = tmp / "repo"
            (fake_root / "engine").mkdir(parents=True)
            (fake_root / "tools").mkdir()
            (fake_root / "engine" / "detail_inset.py").write_text("CONST = 1\n", encoding="utf8")
            planner = fake_root / "tools" / "semantic_inset_shadow.py"
            planner.write_text("import detail_inset\nTRIGGER_RATIO = 0.12\n", encoding="utf8")
            (fake_root / "studio.py").write_text("# pipeline\n", encoding="utf8")
            cdir = make_course(tmp / "courses", engine=ip.engine_hashes(fake_root / "engine"),
                               pipeline=ip.sha256_file(fake_root / "studio.py"))
            report = {"provenance": ip.build_provenance(cdir, repo_root=fake_root)}
            self.assertTrue(ips.verify_preview_report(cdir, report, fake_root))
            planner.write_text("import detail_inset\nTRIGGER_RATIO = 0.20\n", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "stale"):
                ips.verify_preview_report(cdir, report, fake_root)
            with self.assertRaisesRegex(ValueError, "planner"):
                ip.validate_runtime_identity(report["provenance"], fake_root)

    def test_static_closure_has_no_dynamic_or_relative_imports(self):
        planner = ip.planner_source_files(ROOT)
        self.assertIn("tools/composition_shadow.py", planner)
        for name in ("detail_inset", "render_plan", "share"):
            self.assertIn(f"engine/{name}.py", planner)
        self.assertEqual(ip.static_import_violations(ROOT), [])

    def _closure_fixture(self, planner_source, helper_source=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "repo"
        (root / "engine").mkdir(parents=True)
        (root / "tools").mkdir()
        (root / "tools" / "semantic_inset_shadow.py").write_text(planner_source, encoding="utf8")
        if helper_source is not None:
            (root / "tools" / "helper.py").write_text(helper_source, encoding="utf8")
        return root

    def test_guard_rejects_dynamic_import_in_planner_tool_dependency(self):
        root = self._closure_fixture(
            "import helper\n", "import importlib\nimportlib.import_module('json')\n")
        self.assertIn("tools/helper.py", ip.planner_source_files(root))
        issues = ip.static_import_violations(root)
        self.assertTrue(any("tools/helper.py" in issue and "dynamic" in issue for issue in issues), issues)

    def test_guard_rejects_relative_import_in_planner_tool_dependency(self):
        root = self._closure_fixture("import helper\n", "from . import other\n")
        self.assertIn("tools/helper.py", ip.planner_source_files(root))
        issues = ip.static_import_violations(root)
        self.assertTrue(any("tools/helper.py" in issue and "relative" in issue for issue in issues), issues)

    def test_package_qualified_imports_are_discovered_in_planner_closure(self):
        root = self._closure_fixture("import tools.helper\n", "VALUE = 1\n")
        files = ip.planner_source_files(root)
        self.assertIn("tools/semantic_inset_shadow.py", files)
        self.assertIn("tools/helper.py", files)
        root2 = self._closure_fixture("from tools.helper import VALUE\n", "VALUE = 1\n")
        self.assertIn("tools/helper.py", ip.planner_source_files(root2))

    def test_course_preview_rejects_stale_report_before_ffmpeg(self):
        with tempfile.TemporaryDirectory() as tmp:
            cdir = make_course(tmp)
            shadow = Path(tmp) / "shadow.json"
            shadow.write_text(json.dumps({
                "course": "demo", "provenance": ip.build_provenance(cdir),
                "steps_detail": [],
            }), encoding="utf8")
            # A whitespace-only valid meta change makes the report stale.
            meta_path = cdir / "lesson.meta.json"
            meta_path.write_bytes(meta_path.read_bytes() + b"\n")
            out_json = Path(tmp) / "out.json"
            with mock.patch.object(share, "encode_square_with_merged") as plain, \
                    mock.patch.object(share, "encode_square_with_merged_inset") as inset, \
                    mock.patch.object(share, "layout_preflight") as preflight, \
                    mock.patch("subprocess.Popen") as popen:
                with self.assertRaisesRegex(ValueError, "stale"):
                    icp.run(cdir, shadow, [1], out_json)
                plain.assert_not_called()
                inset.assert_not_called()
                preflight.assert_not_called()
                popen.assert_not_called()
            self.assertFalse(out_json.exists())

    def test_single_preview_rejects_stale_report_before_ffmpeg(self):
        with tempfile.TemporaryDirectory() as tmp:
            cdir = make_course(tmp)
            shadow = Path(tmp) / "shadow.json"
            shadow.write_text(json.dumps({
                "course": "demo", "provenance": ip.build_provenance(cdir),
                "steps_detail": [],
            }), encoding="utf8")
            meta_path = cdir / "lesson.meta.json"
            meta_path.write_bytes(meta_path.read_bytes() + b"\n")
            out_mp4 = Path(tmp) / "out.mp4"
            out_json = Path(tmp) / "out.json"
            with mock.patch.object(share, "encode_square_inset_preview") as encode, \
                    mock.patch.object(share, "layout_preflight") as preflight, \
                    mock.patch("subprocess.Popen") as popen:
                with self.assertRaisesRegex(ValueError, "stale"):
                    ipp.run(cdir, shadow, 1, out_mp4, out_json)
                encode.assert_not_called()
                preflight.assert_not_called()
                popen.assert_not_called()
            self.assertFalse(out_mp4.exists())
            self.assertFalse(out_json.exists())


if __name__ == "__main__":
    unittest.main()
