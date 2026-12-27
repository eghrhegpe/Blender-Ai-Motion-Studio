# test-suite: unit
"""studio.py check: Blender-free static preflight with legal-writing guidance."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
import course_check  # noqa: E402


def base_course():
    return {
        "title": "演示",
        "chapters": [{
            "title": "起形",
            "steps": [
                {"cmd": "ADD", "title": "加方块", "object": "主体"},
                {"cmd": "S Z 0.5", "title": "压薄"},
                {"cmd": "G Z 0.5", "title": "落地"},
            ],
        }],
    }


def make_root(tmp):
    root = Path(tmp)
    shutil.copy2(ROOT / "studio.py", root)
    shutil.copytree(ROOT / "engine", root / "engine")
    (root / "courses" / "demo").mkdir(parents=True)
    (root / "courses" / "catalog.json").write_text(json.dumps({
        "schema": 2,
        "categories": [{"id": "furniture", "title": "家具", "description": "测试"}],
    }, ensure_ascii=False), encoding="utf-8")
    return root


def write_course(root, course):
    path = root / "courses" / "demo" / "demo.json"
    path.write_text(json.dumps(course, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def run_check(root, *extra):
    return subprocess.run([sys.executable, "-X", "utf8", "-S", "studio.py", "check", "demo", *extra], cwd=root,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          encoding="utf-8", errors="replace", timeout=120)


class CourseCheckTest(unittest.TestCase):
    def test_valid_course_ok_without_side_effects(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            write_course(root, base_course())
            result = run_check(root)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn("[studio] check OK: demo | 1 chapters, 3 steps, 3 commands", result.stdout)
            self.assertIn("python studio.py preview demo", result.stdout)
            # Compiler runs on a private temp copy: nothing is written under courses/ or build/.
            self.assertEqual(list((root / "courses" / "demo").iterdir()),
                             [root / "courses" / "demo" / "demo.json"])
            self.assertFalse((root / "build").exists())

    def test_bad_command_reports_step_and_legal_syntax(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            course = base_course()
            course["chapters"][0]["title"] = "开槽"
            course["chapters"][0]["steps"].append({"cmd": "CUT X 3", "title": "切中线"})
            write_course(root, course)
            result = run_check(root)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("[studio] ERROR [E_COURSE] (check / demo / stage=static-check)", result.stdout)
            self.assertIn("第 4 步（章 1 第 4 步）「切中线」 cmd: CUT X 3", result.stdout)
            self.assertIn("原因：invalid command or arguments: CUT X 3", result.stdout)
            self.assertIn("合法写法：`CUT [n]", result.stdout)
            self.assertIn("要点：", result.stdout)
            self.assertIn("docs/COMMAND-QUICKREF.md", result.stdout)
            self.assertNotIn("Traceback", result.stdout)

    def test_invalid_utf8_is_a_readable_course_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            path = root / "courses" / "demo" / "demo.json"
            path.write_bytes(b'{"title": "\xff"}')
            result = run_check(root)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("ERROR [E_COURSE]", result.stdout)
            self.assertIn("cannot read course demo.json", result.stdout)
            self.assertIn("UTF-8", result.stdout.upper())
            self.assertNotIn("Traceback", result.stdout)

    def test_mode_errors_explain_tab_and_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            course = base_course()
            course["chapters"][0]["steps"].append({"cmd": "VERT", "title": "选顶点", "near": [0, 0, 0]})
            write_course(root, course)
            result = run_check(root)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("只能在编辑模式执行", result.stdout)
            self.assertIn("TAB", result.stdout)
            self.assertIn("EXIT", result.stdout)
            self.assertIn("模式：编辑", result.stdout)

            course = base_course()
            course["chapters"][0]["steps"] += [
                {"cmd": "TAB", "title": "进编辑"},
                {"cmd": "ALL", "title": "全选"},
                {"cmd": "PICK 主体", "title": "选主体"},
            ]
            write_course(root, course)
            result = run_check(root)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("只能在物体模式执行", result.stdout)
            self.assertIn("先 EXIT 回到物体模式再做它", result.stdout)

            course = base_course()
            course["chapters"][0]["steps"] += [
                {"cmd": "TAB", "title": "进编辑"},
                {"cmd": "ALL", "title": "全选"},
            ]
            write_course(root, course)
            result = run_check(root)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("仍停留在编辑模式", result.stdout)
            self.assertIn("在课程最后补一条 EXIT", result.stdout)

    def test_hints_length_mismatch_explains_the_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            course = base_course()
            course["chapters"][0]["steps"][0]["hints"] = ["只有一条"]
            write_course(root, course)
            result = run_check(root)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("Check hints: ADD", result.stdout)
            self.assertIn("hints 条数必须等于按键行数", result.stdout)

    def test_chapter_expect_and_pick_reference_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            course = base_course()
            course["chapters"][0]["expect"] = {"不存在": {"size": [1, 1, 1]}}
            write_course(root, course)
            result = run_check(root)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("expect 引用了不存在的对象 '不存在'", result.stdout)
            self.assertIn("主体", result.stdout)
            self.assertIn("ADD/CYL/TOR/CIRC/PLANE/D/SEP/SPLIT 的 object 字段", result.stdout)

            course = base_course()
            course["chapters"][0]["steps"].append({"cmd": "PICK 副件", "title": "切换"})
            write_course(root, course)
            result = run_check(root)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("PICK 副件 找不到对象", result.stdout)
            self.assertIn("主体", result.stdout)

    def test_chapter_relations_schema_and_missing_object_are_static_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            course = base_course()
            course["chapters"][0]["relations"] = [{"objects": ["主体", "幽灵"], "type": "contact", "tol": 0.001}]
            write_course(root, course)
            result = run_check(root)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("relations 引用了不存在的对象", result.stdout)
            self.assertIn("幽灵", result.stdout)
            course = base_course()
            course["chapters"][0]["steps"].append({"cmd": "ADD", "title": "加副件", "object": "副件"})
            course["chapters"][0]["relations"] = [{"objects": ["主体", "副件"], "type": "contact"}]
            write_course(root, course)
            result = run_check(root)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("第 1 章写法错误", result.stdout)
            self.assertIn("tol", result.stdout)

    def test_duplicate_name_and_colors_are_warnings_not_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            course = base_course()
            course["chapters"][0]["steps"].append({"cmd": "ADD", "title": "再加一块", "object": "主体"})
            course["colors"] = {"主体": [1, 0, 0], "不存在的颜色": [0, 1, 0]}
            write_course(root, course)
            result = run_check(root)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn("[studio] check OK: demo", result.stdout)
            self.assertIn("check warning", result.stdout)
            self.assertIn("对象名 '主体' 重复", result.stdout)
            self.assertIn("colors 里的 '不存在的颜色'", result.stdout)

    def test_check_rejects_blender_and_other_action_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            write_course(root, base_course())
            for extra in (("--blender", "x"), ("--version", "V1"), ("--dest", "d"), ("--frame", "0"),
                          ("--share",), ("--theme", "studio")):
                with self.subTest(extra=extra):
                    result = run_check(root, *extra)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("does not apply to check", result.stdout)
                    self.assertNotIn("check OK", result.stdout)

    def test_unknown_course_lists_existing_choices(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            write_course(root, base_course())
            result = subprocess.run([sys.executable, "-S", "studio.py", "check", "missing"], cwd=root,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    encoding="utf-8", errors="replace", timeout=60)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("demo", result.stdout)

    def test_every_repository_course_passes_static_check(self):
        import course_catalog
        courses = list(course_catalog.source_paths(ROOT / "courses"))
        self.assertGreaterEqual(len(courses), 15)
        for path in courses:
            with self.subTest(course=path.stem):
                report = course_check.check_course(path)
                self.assertTrue(report["ok"], f"{path.stem}: {report['message']}")
                data = json.loads(path.read_text(encoding="utf-8-sig"))
                if data.get("kind") == "procedural":
                    # Clean CI has no local build video; publication independently
                    # validates the staged video. Legacy summary-only data is not
                    # an acceptable registered course.
                    self.assertIn("evidence", data)
                    allowed = {
                        "程序化记录与源码已核验，但本地无影片，尚未校验影片 SHA-256",
                        "影片 SHA-256 已核验，但 ffprobe 不可用，未核验实际帧数/帧率/时长",
                    }
                    self.assertTrue(all(x["message"] in allowed for x in report["warnings"]),
                                    f"{path.stem}: {report['warnings']}")
                else:
                    self.assertEqual(report["warnings"], [], f"{path.stem}: {report['warnings']}")


if __name__ == "__main__":
    unittest.main()
