# test-suite: unit
"""Controlled course inputs: manifest excludes stray folders; explicit extras opt in."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tools"))
import command_quickref  # noqa: E402
import course_catalog  # noqa: E402
import semantics_ledger  # noqa: E402


def write_course(courses, cid, *, sidecar=True, hidden=False):
    folder = courses / cid
    folder.mkdir(parents=True, exist_ok=True)
    data = {
        "title": cid,
        "chapters": [{"title": "章", "steps": [{"cmd": "ADD", "title": "加立方体", "object": "Cube"}]}],
    }
    (folder / f"{cid}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    if sidecar:
        (folder / "catalog-entry.json").write_text(
            json.dumps({"category": "vessel", "status": "formal", "hidden": hidden}), encoding="utf-8")


class CourseInputContractTest(unittest.TestCase):
    def test_manifest_ignores_untracked_folder_and_explicit_extra_opts_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            courses = Path(tmp) / "courses"
            write_course(courses, "formal")
            write_course(courses, "stray")
            (courses / "catalog.json").write_text(json.dumps({
                "schema": 2, "categories": [{"id": "vessel", "title": "器皿"}]}), encoding="utf-8")
            (courses / "manifest.json").write_text(json.dumps({
                "schema": 1, "courses": ["formal"]}), encoding="utf-8")
            self.assertEqual([p.stem for p in course_catalog.source_paths(courses)], ["formal"])
            self.assertEqual([p.stem for p in course_catalog.source_paths(courses, extra=["stray"])],
                             ["formal", "stray"])
            # Stray sidecars are invisible to the formal catalog until explicitly opted in.
            self.assertEqual(set(course_catalog.read(courses)["courses"]), {"formal"})
            self.assertEqual(set(course_catalog.read(courses, extra=["stray"])["courses"]),
                             {"formal", "stray"})
            # A bare experiment source may be opted in without a catalog sidecar.
            write_course(courses, "bare", sidecar=False)
            self.assertEqual([p.stem for p in course_catalog.source_paths(courses, extra=["bare"])],
                             ["formal", "bare"])
            self.assertEqual(set(course_catalog.read(courses, extra=["bare"])["courses"]), {"formal"})
            # Generators consume the same selection, so stray folders cannot drift snapshots.
            quick = command_quickref.render_markdown(root=Path(tmp), extra=[])
            self.assertNotIn("stray", quick)
            ledger = semantics_ledger.build_ledger(root=Path(tmp), extra_courses=["stray"])
            self.assertEqual([row["id"] for row in ledger["courses"]], ["formal", "stray"])

    def test_manifest_validation_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            courses = Path(tmp) / "courses"
            write_course(courses, "formal")
            manifest = courses / "manifest.json"
            for bad in ("{}", "[]", '{"schema":2,"courses":["formal"]}',
                        '{"schema":1,"courses":["formal","formal"]}',
                        '{"schema":1,"courses":["missing"]}',
                        '{"schema":1,"courses":["Bad Id"]}'):
                manifest.write_text(bad, encoding="utf-8")
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    course_catalog.source_paths(courses)

    def test_existing_non_file_manifest_does_not_fall_back_to_scanning_every_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            courses = Path(tmp) / "courses"
            write_course(courses, "formal")
            write_course(courses, "stray")
            (courses / "manifest.json").mkdir()
            with self.assertRaisesRegex(ValueError, "invalid course manifest"):
                course_catalog.source_paths(courses)

    def test_repo_manifest_covers_every_tracked_canonical_course(self):
        manifest = course_catalog.manifest_ids(ROOT / "courses")
        self.assertIsNotNone(manifest)
        self.assertGreaterEqual(len(manifest), 15)
        self.assertEqual([p.stem for p in course_catalog.source_paths(ROOT / "courses")], list(manifest))
        root_manifest = json.loads((ROOT / "courses" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(root_manifest["schema"], 1)
        self.assertEqual(root_manifest["courses"], list(manifest))


if __name__ == "__main__":
    unittest.main()
