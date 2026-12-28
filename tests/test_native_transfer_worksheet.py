# test-suite: unit order=96
import sys
import tempfile
import unittest
from pathlib import Path
import json
import re
import subprocess
import shutil

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"workbench/arachne-course"))
from native_transfer_worksheet import write_worksheet
from radio_array_transfer import source,derive

class TransferWorksheet(unittest.TestCase):
    def test_array_relocation_exact(self):
        _,old,_=source()
        new=derive(old)
        self.assertEqual(new[:40],old[:40])
        self.assertEqual(len(new),59)
        self.assertEqual([(o["nodes"],o["offset"][0]) for o in new[40:44]],
            [([16],.0095),([16,17],.019),([16,17,18,19],.038),([16,17,18,19],.076)])
        self.assertEqual(new[44]["node"],24+4)
        self.assertEqual(new[-1],old[-1])
        old[40]["offset"][0]=.001
        with self.assertRaises(ValueError):derive(old)

    def test_shared_worksheet_unknown_stage_not_fake_frame(self):
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)
            row={"state":1,"label":"真实首件","triangles":12,"parameters":[],"source":["<literal>"],"frame":"state-001.png"}
            a={"directory":"a","label":"原","sourceHref":"a/source.json","rows":[row,None]}
            b={"directory":"b","label":"新","sourceHref":"b/source.json","rows":[row,row]}
            write_worksheet(out,title="<title>",eyebrow="研究",intro="原生",cases=[a,b],stages=["首件","追加"],
                notes=[("问题",["<script>"])],original_url="https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/example/")
            text=(out/"index.html").read_text();self.assertIn("&lt;title&gt;",text);self.assertIn("没有发生，不用其他帧冒充",text)
            data=json.loads(re.search(r'<script type="application/json" id="evidence">(.*?)</script>',text,re.S)[1])
            self.assertIsNone(data["cases"][0]["rows"][1]);self.assertEqual(data["cases"][1]["rows"][0]["source"],["<literal>"])
            self.assertIn("el('focus').hidden=",text)
            if shutil.which("node"):
                js=text[text.index("<script>")+8:text.index("</script></html>")]
                path=out/"check.js";path.write_text(js);subprocess.run(["node","--check",str(path)],check=True)

class FanRadialTransfer(unittest.TestCase):
    def test_exact_source_recipe_relocation(self):
        import copy
        from fan_radial_transfer import source,derive,rotate
        _,old,_=source();new=derive(old)
        self.assertEqual(len(new),109)
        self.assertEqual(new[:44],old[:44])
        self.assertEqual(new[44]["moves"],[[i,rotate(p,30)] for i,p in old[44]["moves"]])
        self.assertEqual(new[46]["moves"],[[i,rotate(p,60)] for i,p in old[46]["moves"]])
        self.assertEqual(new[47]["node"],17)
        self.assertEqual(new[65]["nodeName"],"曲线放样 23")
        for i,key,value in [(41,"position",[0,0,0]),(43,"nodes",[13]),(43,"offset",[.1,0,0]),
                            (44,"node",16),(47,"nodes",[13]),(48,"moves",[]),(49,"node",17)]:
            bad=copy.deepcopy(old);bad[i][key]=value
            with self.assertRaises(ValueError):derive(bad)

    def test_radial_lower_bound_not_vertex_only(self):
        import numpy as np
        from fan_radial_transfer import HUB,radial_clearance
        # This triangle spans the axis even though all vertices are a metre away.
        seed=np.array([[[1,0,0],[-1,0,0],[0,1,0]]])+HUB
        obstacle=np.array([[[0,0,0],[.1,0,0],[0,.1,0]]])+HUB
        self.assertEqual(radial_clearance(seed,obstacle),0)
        obstacle[:,:,2]+=0.02
        self.assertAlmostEqual(radial_clearance(seed,obstacle),20)
