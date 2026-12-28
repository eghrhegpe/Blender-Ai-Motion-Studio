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
