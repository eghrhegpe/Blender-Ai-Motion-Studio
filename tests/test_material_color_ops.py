# test-suite: unit
"""材质配色命令组 MATNEW / MATCOLOR / MATPROP：编译、十六进制/数值派生与模式约束。"""
import copy
import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / "engine" / "scene.py"
BASE = {
    "title": "probe",
    "color": [0.86, 0.7, 0.5],
    "materials": [
        {"name": "未指定", "color": [0.12, 0.17, 0.28]},
        {"name": "M_Skirt_Navy", "color": [0.149, 0.204, 0.318], "roughness": 0.75, "metallic": 0},
        {"name": "M_Skirt_White", "color": [0.91, 0.929, 0.961], "roughness": 0.7, "metallic": 0},
    ],
    "chapters": [{"title": "probe", "steps": [{"cmd": "ADD", "title": "a"}]}],
}


def compile_steps(steps, materials=...):
    data = copy.deepcopy(BASE)
    if materials is not ...:
        if materials is None:
            data.pop("materials", None)
        else:
            data["materials"] = materials
    data["chapters"][0]["steps"] = steps
    with tempfile.TemporaryDirectory(prefix="matcolor-") as tmp:
        path = Path(tmp) / "probe.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        old_argv = sys.argv[:]
        sys.argv = ["scene.py", str(path)]
        try:
            return runpy.run_path(str(SCENE), run_name="__main__")["S"]
        except ValueError as exc:
            return str(exc)
        finally:
            sys.argv = old_argv


class MaterialColorOpsTest(unittest.TestCase):
    def test_new_and_color_generate_panel_cues_and_hex(self):
        steps = [
            {"cmd": "ADD", "title": "a"},
            {"cmd": "MATNEW 1", "title": "新建材质"},
            {"cmd": "MATCOLOR 1", "title": "设基础色"},
            {"cmd": "MATCOLOR 2", "title": "设白色"},
            {"cmd": "MATPROP 1", "title": "设质感"},
            {"cmd": "MAT 1", "title": "指定"},
        ]
        S = compile_steps(steps)
        self.assertEqual([s["op"] for s in S], ["ADD", "MATNEW", "MATCOLOR", "MATCOLOR", "MATPROP", "MAT"])
        self.assertEqual(S[1]["keys"], "材质属性 → 新建 → M_Skirt_Navy")
        self.assertEqual(S[1]["hints"], ["打开材质属性（槽 1）", "点「新建」", "把材质命名为「M_Skirt_Navy」"])
        self.assertEqual(S[2]["keys"], "基础色 → #263451 → 确认")
        self.assertEqual(S[2]["hints"], ["材质「M_Skirt_Navy」（槽 1）·点「基础色」色块", "十六进制输入 #263451", "确认"])
        self.assertEqual(S[3]["keys"], "基础色 → #E8EDF5 → 确认")
        self.assertEqual(S[2]["args"], ["1"])
        self.assertEqual(S[4]["keys"], "粗糙度 → 0.75 → 金属度 → 0 → 确认")
        self.assertEqual(S[4]["hints"], ["材质「M_Skirt_Navy」（槽 1）·点「粗糙度」数值框", "输入 0.75", "点「金属度」数值框", "输入 0", "确认"])
        self.assertEqual(S[4]["args"], ["1"])
        self.assertFalse(S[1]["in_edit"])

    def test_slot_validation_rejects_bad_indices_and_missing_materials(self):
        for cmd in ("MATNEW", "MATCOLOR", "MATPROP"):
            for suffix in ("", " 9", " x", " 1.5", " 1 2"):
                with self.subTest(cmd=cmd, suffix=suffix):
                    out = compile_steps([{"cmd": "ADD", "title": "a"}, {"cmd": cmd + suffix, "title": "t"}])
                    self.assertIsInstance(out, str)
                    self.assertIn("invalid command or arguments", out)
            with self.subTest(cmd=cmd, missing=True):
                out = compile_steps([{"cmd": "ADD", "title": "a"}, {"cmd": cmd + " 0", "title": "t"}], materials=None)
                self.assertIsInstance(out, str)

    def test_both_modes_allow_new_and_color(self):
        for cmd in ("MATNEW 1", "MATCOLOR 1", "MATPROP 1", "MAT 1"):
            with self.subTest(cmd=cmd):
                object_out = compile_steps([{"cmd": "ADD", "title": "a"}, {"cmd": cmd, "title": "t"}])
                edit_out = compile_steps([
                    {"cmd": "ADD", "title": "a"},
                    {"cmd": "TAB", "title": "tab"},
                    {"cmd": "ALL", "title": "all"},
                    {"cmd": cmd, "title": "t"},
                    {"cmd": "EXIT", "title": "exit"},
                ])
                self.assertNotIsInstance(object_out, str)
                self.assertNotIsInstance(edit_out, str)
                self.assertEqual(edit_out[3]["op"], cmd.split()[0])
                self.assertTrue(edit_out[3]["in_edit"])

    def test_matprop_needs_roughness_and_metallic_and_validates_range(self):
        missing = [{"name": "未指定", "color": [0.1, 0.1, 0.1]},
                   {"name": "M_OnlyColor", "color": [0.5, 0.5, 0.5]}]
        out = compile_steps([{"cmd": "ADD", "title": "a"}, {"cmd": "MATPROP 1", "title": "t"}], materials=missing)
        self.assertIsInstance(out, str)
        self.assertIn("MATPROP needs", out)
        for bad in (-0.1, 1.1, True, "0.5"):
            mats = [{"name": "未指定", "color": [0.1, 0.1, 0.1]},
                    {"name": "M", "color": [0.5, 0.5, 0.5], "roughness": bad, "metallic": 0}]
            with self.subTest(bad=bad):
                out = compile_steps([{"cmd": "ADD", "title": "a"}], materials=mats)
                self.assertIsInstance(out, str)
                self.assertIn("roughness", out)

    def test_custom_hints_keep_cue_count(self):
        out = compile_steps([
            {"cmd": "ADD", "title": "a"},
            {"cmd": "MATCOLOR 1", "title": "t", "hints": ["一", "二", "三"]},
        ])
        self.assertEqual(out[1]["hints"], ["一", "二", "三"])
        bad = compile_steps([
            {"cmd": "ADD", "title": "a"},
            {"cmd": "MATCOLOR 1", "title": "t", "hints": ["只有一条"]},
        ])
        self.assertIsInstance(bad, str)


    def test_material_names_resolve_to_palette_and_slot(self):
        steps = [
            {"cmd": "ADD", "title": "a"},
            {"cmd": "MATNEW M_Skirt_Navy", "title": "新建"},
            {"cmd": "MATCOLOR M_Skirt_White", "title": "设色"},
            {"cmd": "MATPROP M_Skirt_Navy", "title": "设质感"},
            {"cmd": "MAT M_Skirt_White", "title": "指定"},
            {"cmd": "LINKMAT M_Skirt_Navy", "title": "关联"},
        ]
        S = compile_steps(steps)
        self.assertEqual([s["args"] for s in S[1:]], [["1"], ["2"], ["1"], ["2"], ["1"]])
        self.assertEqual(S[1]["material"], {"name": "M_Skirt_Navy", "palette": 1, "slot": 1})
        self.assertEqual(S[2]["material"], {"name": "M_Skirt_White", "palette": 2, "slot": 2})
        self.assertIn("槽 1", S[3]["hints"][0])
        self.assertIn("槽 2", S[4]["hints"][0])
        unknown = compile_steps([{"cmd": "ADD", "title": "a"}, {"cmd": "MATPROP NoSuch", "title": "x"}])
        self.assertIsInstance(unknown, str)
        self.assertIn("invalid command or arguments", unknown)
        dup = copy.deepcopy(BASE["materials"])
        dup[2]["name"] = "M_Skirt_Navy"
        bad = compile_steps([{"cmd": "ADD", "title": "a"}], materials=dup)
        self.assertIsInstance(bad, str)
        self.assertIn("Duplicate material name", bad)

if __name__ == "__main__":
    unittest.main()
