"""Course-detail action contract, auto-discovered across every course source.

Kept separate from ``test_site_build.py`` so changes to the learner entry/action
contract do not edit the large site-build suite. New courses under
``courses/<id>/<id>.json`` are covered automatically.
"""
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
TESTS = Path(__file__).resolve().parent
for path in (ROOT / "scripts", TESTS):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
import site_build  # noqa: E402
import site_course_actions as actions  # noqa: E402
import course_catalog  # noqa: E402

ACTION_LABELS = ("打开跟练页", "查看镜像说明", "查看课程文件", "打开正式版")


def discovered_course_ids(root=ROOT):
    """Learner-visible catalogue courses, auto-discovered from course-local sidecars."""
    catalog = course_catalog.read(root / "courses")
    return sorted(cid for cid, entry in catalog["courses"].items() if not entry.get("hidden"))


class CourseActionResolverTest(unittest.TestCase):
    def test_primary_action_ready_prefers_player_shell(self):
        action = actions.primary_action(
            "courses/chair/index.html", "chair",
            {"state": "ready", "roles": {"html": {"status": "ok"}}}, has_practice=True)
        self.assertEqual(action, {"kind": "learn", "label": "打开跟练页 →",
                                  "href": "../../learn/chair/index.html"})

    def test_primary_action_ready_without_practice_section_falls_back_to_mirror(self):
        action = actions.primary_action(
            "courses/chair/index.html", "chair",
            {"state": "ready", "roles": {"html": {"status": "ok"}}}, has_practice=False)
        self.assertEqual(action["href"], "../../practice/chair/index.html")
        self.assertEqual(action["kind"], "learn")

    def test_primary_action_degraded_explains_mirror(self):
        action = actions.primary_action(
            "courses/chair/index.html", "chair", {"state": "video_missing"}, has_practice=True)
        self.assertEqual(action, {"kind": "degraded", "label": "查看镜像说明 →",
                                  "href": "../../practice/chair/index.html"})

    def test_primary_action_without_mirror_points_to_releases(self):
        self.assertEqual(
            actions.primary_action("courses/chair/index.html", "chair", None, has_practice=True),
            {"kind": "releases", "label": "查看课程文件 ↓", "href": "#releases"})

    def test_rail_actions_html_has_exactly_one_link(self):
        html = actions.rail_actions_html(
            out="courses/chair/index.html", cid="chair",
            mirror={"state": "ready", "roles": {"html": {"status": "ok"}}}, has_practice=True)
        self.assertIn('class="course-rail-actions"', html)
        self.assertEqual(html.count("<a "), 1)
        self.assertIn("打开跟练页", html)
        self.assertIn('href="../../learn/chair/index.html"', html)

    def test_discover_ready_courses_uses_manifest_outputs(self):
        manifest = {
            "mirror": {
                "chair": {"state": "ready", "version": "V1"},
                "goblet": {"state": "ready", "version": "V3"},
                "cup": {"state": "unavailable", "version": "V1"},
            },
            "outputs": {
                "learn/chair/index.html": {"sha256": "a"},
                "learn/goblet/index.html": {"sha256": "b"},
            },
        }
        self.assertEqual(actions.discover_ready_courses(manifest), ["chair", "goblet"])
        self.assertEqual(actions.discover_ready_courses({"mirror": {"cup": {"state": "ready"}}}), [])


class CourseDetailActionContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = site_build.build(ROOT, use_releases=False)
        cls.course_ids = discovered_course_ids()

    def test_every_discovered_course_has_a_built_detail_page(self):
        self.assertGreater(len(self.course_ids), 5)
        for cid in self.course_ids:
            self.assertIn(f"courses/{cid}/index.html", self.files, cid)
        built = {path.split("/")[1] for path in self.files
                 if path.startswith("courses/") and path.endswith("/index.html") and path.count("/") == 2}
        self.assertEqual(built, set(self.course_ids))

    def test_every_course_has_one_top_action_and_one_download_inventory(self):
        for cid in self.course_ids:
            page = self.files[f"courses/{cid}/index.html"].decode("utf-8")
            with self.subTest(course=cid):
                self.assertNotIn('id="start-learning"', page)
                self.assertNotIn('class="entry-grid"', page)
                source = json.loads((ROOT / "courses" / cid / f"{cid}.json").read_text(encoding="utf-8"))
                if source.get("kind") == "procedural":
                    # No staged media in this build. The procedural page must
                    # explicitly fail closed; no DSL practice action is created.
                    self.assertIn("返回全部课程", page)
                    self.assertIn("暂不提供播放", page)
                    self.assertNotIn(f"practice/{cid}/index.html", self.files)
                    continue
                self.assertEqual(page.count('class="course-rail-actions"'), 1)
                rail_start = page.index('class="course-rail-actions"')
                rail_end = page.index("</p>", rail_start)
                rail = page[rail_start:rail_end]
                self.assertEqual(rail.count("<a "), 1, rail)
                self.assertTrue(any(label in rail for label in ACTION_LABELS), rail)
                self.assertNotIn("观看课程成片", rail)
                self.assertNotIn("下载离线跟练包", rail)
                self.assertIn('id="releases"', page)
                self.assertNotIn('id="releases" open', page)
                self.assertIn("课程文件与发布包", page)
                hrefs = re.findall(r'href="([^"]*releases/download/[^"]+)"', page)
                self.assertEqual(len(hrefs), len(set(hrefs)), f"{cid}: duplicate release download hrefs")



if __name__ == "__main__":
    unittest.main()