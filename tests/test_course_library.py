# test-suite: unit order=3
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "course_library.py"


class CourseLibraryTest(unittest.TestCase):
    def test_clean_checkout_shows_sources_without_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            html = self.generate(base)
            self.assertIn("杯子 &amp; 茶", html)
            self.assertIn("尚无本地发布包", html)
            self.assertNotIn("href=", html)
            self.assertNotIn(str(base), html)

    def test_release_versions_sort_numerically_and_only_existing_files_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for name in ("cup-V9", "cup-V10", "cup-V10.1", "cup-V99-draft", "old-prop-V2"):
                release = base / "成品 space" / name
                release.mkdir(parents=True)
                (release / "index.html").write_text("viewer", encoding="utf-8")
                (release / "lesson.mp4").touch()
                (release / (name + "-offline.zip")).touch()
            latest = base / "成品 space/cup-V10.1"
            (latest / "build-inputs.json").write_text("{invalid", encoding="utf-8")
            (latest / "model.blend").touch()
            (latest / "lesson.mp4").unlink()
            (latest / "share/vertical").mkdir(parents=True)
            (latest / "share/vertical/full.mp4").touch()
            html = self.generate(base)
            self.assertLess(html.index("cup-V10/"), html.index("cup-V9/"))
            self.assertIn("旧版或未附构建回执", html)
            self.assertIn("文件不齐", html)
            self.assertIn("cup-V10.1/model.blend", html)
            self.assertIn("cup-V10.1/share/vertical/full.mp4", html)
            self.assertNotIn("cup-V10.1/lesson.mp4", html)
            self.assertNotIn("cup-V99-draft", html)
            self.assertIn("old-prop-V2/index.html", html)
            self.assertNotIn(str(base), html)

    def test_refuses_to_overwrite_other_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            target = base / "成品 space"
            target.mkdir()
            index = target / "index.html"
            index.write_bytes(b"my original index")
            with self.assertRaises(subprocess.CalledProcessError):
                self.generate(base)
            self.assertEqual(index.read_bytes(), b"my original index")

    def test_unpaired_surrogate_in_title_is_rendered_as_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            course = base / "courses" / "bad"
            course.mkdir(parents=True)
            (course / "bad.json").write_text(json.dumps({"title": "\ud800"}), encoding="utf-8")
            html = self.generate(base)
            self.assertIn(r"\ud800", html)
            self.assertEqual(list((base / "成品 space").glob("tmp*")), [])


    def test_catalog_groups_courses_and_sorts_each_group_by_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "courses"
            self.write_course(root, "desk", "抽屉办公桌", 64, cmd="S Z 0.3")
            self.write_course(root, "chair", "斜背椅", 37)
            self.write_course(root, "cup", "陶瓷杯", 21)
            self.write_course(root, "skirt", "JK 百褶裙", 76)
            catalog = {
                "schema": 1,
                "categories": [
                    {"id": "furniture", "title": "家具", "description": "椅、桌、柜"},
                    {"id": "vessel", "title": "器皿"},
                    {"id": "apparel", "title": "服饰织物"},
                ],
                "courses": {"desk": {"category": "furniture"}, "chair": {"category": "furniture"},
                            "cup": {"category": "vessel"}, "skirt": {"category": "apparel"}},
            }
            (root / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
            html = self.generate(base)
            self.assertLess(html.index("家具"), html.index("器皿"))
            self.assertLess(html.index("器皿"), html.index("服饰织物"))
            self.assertLess(html.index("斜背椅"), html.index("抽屉办公桌"))
            self.assertIn("椅、桌、柜", html)
            self.assertIn("入门 · 37 步 · 操作量 37", html)
            # 64 steps plus 64 x len("0.3") typed characters = 256 load.
            self.assertIn("挑战 · 64 步 · 操作量 256", html)
            self.assertIn("入门 · 76 步 · 操作量 76", html)
            self.assertNotIn("未分类", html)

    def test_difficulty_uses_practice_load_and_catalog_can_override_display_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "courses"
            self.write_course(root, "plain", "素练习", 37)
            self.write_course(root, "middle", "中档课", 40, cmd="S 0.3")
            self.write_course(root, "numeric", "数字课", 35, cmd="S XY 0.857")
            self.write_course(root, "named", "重名课", 20)
            self.write_course(root, "other", "重名课", 20)
            catalog = {
                "schema": 1,
                "categories": [{"id": "vessel", "title": "器皿"}],
                "courses": {
                    "plain": {"category": "vessel"},
                    "middle": {"category": "vessel"},
                    "numeric": {"category": "vessel"},
                    "named": {"category": "vessel", "display": "重名课（正式版）"},
                    "other": {"category": "vessel", "display": "  "},
                },
            }
            (root / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
            html = self.generate(base)
            # 37 plain steps = 37 load; 40 steps with 40 x len("0.3") = 160 load;
            # 35 steps with 35 x len("0.857") = 210 load.
            self.assertIn("入门 · 37 步 · 操作量 37", html)
            self.assertIn("进阶 · 40 步 · 操作量 160", html)
            self.assertIn("挑战 · 35 步 · 操作量 210", html)
            self.assertIn("重名课（正式版）", html)
            self.assertIn("<h2>重名课</h2>", html)  # blank display falls back to source title

    def test_catalog_status_hides_experiments_and_labels_superseded_baselines(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "courses"
            self.write_course(root, "formal", "正式课", 60)
            self.write_course(root, "baseline", "对照课", 10)
            self.write_course(root, "experiment", "实验课", 5)
            catalog = {
                "schema": 1,
                "categories": [{"id": "apparel", "title": "服饰织物"}],
                "courses": {
                    "formal": {"category": "apparel", "status": "formal"},
                    "baseline": {"category": "apparel", "status": "baseline", "superseded_by": "formal"},
                    "experiment": {"category": "apparel", "status": "experiment",
                                   "superseded_by": "formal", "hidden": True},
                },
            }
            (root / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
            html = self.generate(base)
            self.assertNotIn("实验课", html)
            self.assertIn("对照基线 · 已由 formal 取代", html)
            # formal stays ahead of a lower-load baseline so learners land on the current course first
            self.assertLess(html.index("正式课"), html.index("对照课"))

    def test_unlisted_courses_and_broken_catalog_fall_back_to_uncategorized(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "courses"
            self.write_course(root, "mystery", "神秘模型", 12)
            categories = [{"id": "vessel", "title": "器皿"}]
            catalog = {"schema": 1, "categories": categories,
                       "courses": {"mystery": {"category": "vessel"}, "ghost": {"category": "vessel"}}}
            (root / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
            html = self.generate(base)
            self.assertLess(html.index("器皿"), html.index("神秘模型"))
            self.assertNotIn("ghost", html)
            unlisted = {"schema": 1, "categories": categories, "courses": {"ghost": {"category": "vessel"}}}
            (root / "catalog.json").write_text(json.dumps(unlisted, ensure_ascii=False), encoding="utf-8")
            html = self.generate(base)
            self.assertLess(html.index("未分类"), html.index("神秘模型"))
            self.assertNotIn("<h2>器皿", html)
            for broken in ("{invalid", json.dumps({"schema": 1, "categories": categories,
                                                   "courses": {"mystery": {"category": "nope"}}})):
                (root / "catalog.json").write_text(broken, encoding="utf-8")
                html = self.generate(base)
                self.assertLess(html.index("未分类"), html.index("神秘模型"))
                self.assertNotIn("<h2>器皿", html)

    def test_repo_catalog_covers_every_course_source(self):
        root = Path(__file__).resolve().parents[1] / "courses"
        sys.path.insert(0, str(SCRIPT.parent))
        from course_catalog import read, source_paths
        catalog = read(root)
        self.assertEqual(catalog["schema"], 2)
        ids = {path.stem for path in source_paths(root)}
        self.assertEqual(set(catalog["courses"]), ids)
        category_ids = [item["id"] for item in catalog["categories"]]
        self.assertEqual(len(category_ids), len(set(category_ids)))
        for entry in catalog["courses"].values():
            self.assertIn(entry["category"], category_ids)

    def test_schema2_optional_legacy_but_strict_course_local_registry(self):
        sys.path.insert(0, str(SCRIPT.parent))
        from course_catalog import read
        from course_library import load_catalog
        from course_impact import hidden_courses
        from mirror_budget import load_policy
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            courses = base / "courses"
            self.write_course(courses, "normal", "Normal", 1)
            self.write_course(courses, "secret", "Experiment", 1)
            central = courses / "catalog.json"
            categories = [{"id": "vessel", "title": "Vessel"}]
            central.write_text(json.dumps({"schema": 2, "categories": categories}))
            normal = courses / "normal/catalog-entry.json"
            secret = courses / "secret/catalog-entry.json"
            normal.write_text('{"category":"vessel","status":"formal","hidden":false}')
            valid = '{"category":"vessel","hidden":true,"status":"experiment"}'
            secret.write_text(valid)
            self.assertTrue(load_catalog(courses)[3]["secret"]["hidden"])
            self.assertEqual(hidden_courses(base), {"secret"})
            self.assertEqual(set(read(courses)["courses"]), {"normal", "secret"})
            renamed = json.loads(valid) | {"display": "作品名", "subtitle": "学习目标"}
            secret.write_text(json.dumps(renamed))
            self.assertEqual(load_catalog(courses)[2]["secret"], "作品名")
            self.assertEqual(load_catalog(courses)[3]["secret"]["subtitle"], "学习目标")
            for bad in (" ", 123, None):
                secret.write_text(json.dumps(renamed | {"subtitle": bad}))
                with self.assertRaises(ValueError):
                    read(courses)
            secret.write_text(valid)

            for value in ('{"category":"vessel","status":"experiment"}',
                          '{"category":"vessel","hidden":true}',
                          '{"category":"vessel","status":"experiment","hidden":"false"}',
                          '{"category":"vessel","status":"experiment","hidden":true,"hidden":false}',
                          '{"category":"vessel","status":"experiment","hidden":true,"oops":true}',
                          '{"category":"missing","status":"experiment","hidden":true}',
                          '{"category":"vessel","status":"experiment","hidden":true,"superseded_by":"nonexistent"}'):
                secret.write_text(value)
                for consumer in (lambda: load_catalog(courses),
                                 lambda: hidden_courses(base), lambda: load_policy(base)):
                    with self.assertRaises(ValueError):
                        consumer()
            secret.unlink()
            with self.assertRaises(ValueError):
                read(courses)
            secret.write_text(valid)
            central.write_text(json.dumps({"schema": 2, "categories": categories, "courses": {}}))
            with self.assertRaises(ValueError):
                read(courses)
            central.write_text(json.dumps({"schema": 1, "categories": categories, "courses": {}}))
            with self.assertRaises(ValueError):
                read(courses)

    def write_course(self, root, cid, title, steps, cmd="TAB"):
        folder = root / cid
        folder.mkdir(parents=True, exist_ok=True)
        chapter = {"title": "章节", "steps": [{"cmd": cmd, "title": f"步骤{i}", "object": "Cube"} for i in range(steps)]}
        data = {"title": title, "chapters": [chapter] if steps else []}
        (folder / f"{cid}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def generate(self, base):
        courses = base / "courses/cup"
        if not (courses / "cup.json").exists():
            courses.mkdir(parents=True, exist_ok=True)
            (courses / "cup.json").write_text('{"title":"杯子 & 茶"}', encoding="utf-8")
        target = base / "成品 space"
        subprocess.run([sys.executable, str(SCRIPT), "--courses", str(courses.parent),
                        "--dest", str(target)], check=True, cwd=base, capture_output=True)
        return (target / "index.html").read_text(encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
