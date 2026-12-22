# test-suite: unit order=78
"""Material lab contract: shared data plumbing, unified practice panel, verifiable PBR math."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ROOT / "scripts"))
import viewer_shell  # noqa: E402
import viewer_split  # noqa: E402

COURSE = {
    "title": "probe",
    "color": [0.86, 0.7, 0.5],
    "materials": [
        {"name": "未指定", "color": [0.12, 0.17, 0.28]},
        {"name": "M_Cloth", "color": [0.149, 0.204, 0.318], "roughness": 0.75, "metallic": 0},
        {"name": "M_White", "color": [0.91, 0.929, 0.961], "roughness": 0.7, "metallic": 0},
    ],
    "chapters": [{"title": "材质", "steps": [
        {"cmd": "ADD", "title": "a"},
        {"cmd": "MATNEW M_Cloth", "title": "new"},
        {"cmd": "MATCOLOR M_Cloth", "title": "color"},
        {"cmd": "MATPROP M_Cloth", "title": "prop"},
    ]}],
}


class MaterialLabTest(unittest.TestCase):
    def setUp(self):
        self.lab = (ENGINE / "lab.js").read_text(encoding="utf-8")
        self.matlab = (ENGINE / "matlab.js").read_text(encoding="utf-8")
        self.css = (ENGINE / "viewer.css").read_text(encoding="utf-8")

    def test_material_lab_lives_in_unified_practice_panel(self):
        self.assertIn("labMaterial", self.lab)
        self.assertIn("材质实验室", self.lab)
        self.assertIn("motionMatLab.mount", self.lab)
        self.assertIn("materialLab.sync(current)", self.lab)
        self.assertIn(".mat-tabs", self.css)
        self.assertIn(".mat-preview", self.css)
        practice = (ENGINE / "practice.js").read_text(encoding="utf-8")
        presentation = (ENGINE / "presentation.py").read_text(encoding="utf-8")
        self.assertIn("wbMaterialBody", practice)
        self.assertIn("motionMatLab.mount", practice)
        self.assertIn("wbMaterialBody", presentation)
        self.assertIn("wbMaterialBlock", presentation)
        self.assertIn("-pos.z*.08", self.matlab)

    def test_no_per_course_material_names_or_special_cases(self):
        for name in ("M_Skirt_Navy", "M_Skirt_White", "裙", "skirt"):
            self.assertNotIn(name, self.matlab)

    def test_runtime_bundles_matlab_and_material_data(self):
        runtime = viewer_shell.player_runtime_js(
            setup_js="const geometry=[]", stops_js="[]", total_js="1", steps_js="[]",
            materials_js='[{"name":"M_Cloth","color":[0.1,0.2,0.3]}]')
        self.assertIn("LESSON_MATERIALS=", runtime)
        self.assertIn("motionMatLab", runtime)
        self.assertIn("labMaterial", runtime)
        self.assertLess(runtime.index("motionMatLab"), runtime.index("labMaterial"))
        for path in (ENGINE / "matlab.js", ENGINE / "lab.js"):
            subprocess.run(["node", "--check", str(path)], check=True)

    def test_course_compile_exposes_materials_and_resolved_steps(self):
        compiled = viewer_split.compile_course_steps(
            json.dumps(COURSE, ensure_ascii=False).encode("utf-8"), "probe")
        self.assertEqual([m["name"] for m in compiled["materials"]],
                         ["未指定", "M_Cloth", "M_White"])
        prop = compiled["steps"][3]
        self.assertEqual(prop["material"], {"name": "M_Cloth", "palette": 1, "slot": 1})
        self.assertIn("槽 1", prop["hints"][0])

    def test_split_payload_validation_accepts_and_guards_material_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            course = COURSE
            timeline = {"fps": 24, "steps": [{"start": i * 24, "length": 24} for i in range(4)],
                        "selection_pool": []}
            data = {
                "schema": 1, "title": "probe", "chapters": ["材质"],
                "steps": [{"index": i, "chapter": 0, "title": f"step {i}", "keys": "A",
                           "hints": [], "at": i, "d": 1} for i in range(4)],
                "stops": [0, 1, 2, 3], "total": 4,
                "geometry": [{}, [[], [], [], []], timeline],
                "materials": course["materials"],
            }
            self.assertEqual(viewer_split.validate_lesson_data(json.loads(json.dumps(data)))["title"], "probe")
            bad = json.loads(json.dumps(data))
            bad["materials"][1]["roughness"] = 1.5
            with self.assertRaises(ValueError):
                viewer_split.validate_lesson_data(bad)

    def test_pbr_math_is_verifiable_with_node(self):
        script = r"""
const fs=require('fs'),vm=require('vm');
vm.runInThisContext(fs.readFileSync(process.argv[1],'utf8'));
const m=globalThis.motionMatLab;
const srgb=m.srgbToLinear(0.5);
if(Math.abs(srgb-0.2140)>0.002)throw Error('srgb mismatch '+srgb);
if(Math.abs(m.linearToSrgb(srgb)-0.5)>1e-6)throw Error('roundtrip');
const mk=(r,met)=>({base:[0.8,0.8,0.8],roughness:r,metallic:met,normal:[0,0,1],view:[0,0,1],lightDir:[0,0,1]});
const smooth=m.pbrRadiance(mk(0.1,0))[0], rough=m.pbrRadiance(mk(0.8,0))[0];
if(!(smooth>rough*5))throw Error('roughness should broaden/dim the highlight '+smooth+' '+rough);
const off=(r,met)=>m.pbrRadiance({base:[0.8,0.8,0.8],roughness:r,metallic:met,normal:[0,0,1],view:[0,0,1],lightDir:[1,0,0.01]})[0];
if(!(off(0.7,1)<off(0.7,0)))throw Error('metal should remove diffuse at off-specular angles');
const dark=m.blendedRadiance({base:[0,0,0],roughness:0.5,metallic:0,normal:[0,0,1],view:[0,0,1]},[{dir:[0,0,1],gain:1}]);
const light=m.blendedRadiance({base:[0.8,0.8,0.8],roughness:0.5,metallic:0,normal:[0,0,1],view:[0,0,1]},[{dir:[0,0,1],gain:1}]);
if(!(light[0]>dark[0]))throw Error('brighter albedo must increase radiance');
console.log('pbr-ok');
"""
        proc = subprocess.run(["node", "-e", script, str(ENGINE / "matlab.js")],
                              capture_output=True, text=True, check=True)
        self.assertIn("pbr-ok", proc.stdout)


if __name__ == "__main__":
    unittest.main()