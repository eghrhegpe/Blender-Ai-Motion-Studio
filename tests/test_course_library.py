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


    def test_catalog_groups_courses_and_sorts_each_group_by_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "courses"
            for cid, title, steps in (("desk", "抽屉办公桌", 64), ("chair", "斜背椅", 37),
                                      ("cup", "陶瓷杯", 21), ("skirt", "JK 百褶裙", 76)):
                self.write_course(root, cid, title, steps)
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
            self.assertIn("入门 · 37 步", html)
            self.assertIn("进阶 · 64 步", html)
            self.assertIn("挑战 · 76 步", html)
            self.assertNotIn("未分类", html)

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
        catalog = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(catalog["schema"], 1)
        ids = {path.stem for path in root.glob("*/*.json") if path.parent.name == path.stem}
        self.assertEqual(set(catalog["courses"]), ids)
        category_ids = [item["id"] for item in catalog["categories"]]
        self.assertEqual(len(category_ids), len(set(category_ids)))
        for entry in catalog["courses"].values():
            self.assertIn(entry["category"], category_ids)

    def write_course(self, root, cid, title, steps):
        folder = root / cid
        folder.mkdir(parents=True, exist_ok=True)
        chapter = {"title": "章节", "steps": [{"cmd": "TAB", "title": f"步骤{i}", "object": "Cube"} for i in range(steps)]}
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
