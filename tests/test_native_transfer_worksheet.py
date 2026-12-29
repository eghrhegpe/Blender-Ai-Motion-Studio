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

class LampFluteTransfer(unittest.TestCase):
    def test_coupled_profile_and_inward_shell(self):
        import copy,math
        from lamp_flute_transfer import source,derive,profile,TUBE_SCALE
        _,old,_,_=source();new=derive(old);trial=derive(old,tube_scale=1.)
        self.assertEqual(len(new),37)
        self.assertEqual([i+1 for i,(a,b) in enumerate(zip(old,new)) if a!=b],[22,27])
        self.assertEqual([p for _,p in old[21]["moves"] if p[1]>0],[p for _,p in new[21]["moves"] if p[1]>0])
        self.assertEqual(new[:26],trial[:26])
        self.assertEqual(profile([.176,-.078,0]),[.186,-.078,0])
        self.assertAlmostEqual(profile([.179,0,0],tube_scale=TUBE_SCALE)[0],.1893)
        for k,key,value in ((22,"parts",[]),(23,"mm",4),(26,"moves",[]),(21,"node",6)):
            bad=copy.deepcopy(old);bad[k][key]=value
            with self.assertRaises(ValueError):derive(bad)

    def test_sample_binding_rejects_tampered_frame(self):
        import hashlib
        from native_transfer_worksheet import bind_sampled_cases
        def h(b):return hashlib.sha256(b).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"source").mkdir();recipe=[{"type":"loft","node":0}]
            specs=[];caps=[]
            for name in ("a","b"):
                case=root/name;case.mkdir();(case/"checkpoints").mkdir();(case/"native").mkdir()
                for file in ("final.arcd","final.glb","report.json","native-history.json"):(case/file).write_bytes(b"model")
                (case/"checkpoints/001.glb").write_bytes(b"model")
                (case/"native/w.png").write_bytes(b"wide");(case/"native/d.png").write_bytes(b"detail")
                (root/"source"/(name+".json")).write_text(json.dumps(recipe))
                (case/"replay.json").write_text(json.dumps({"sourceGLBSha256":h(b"model"),"rows":[{"index":1,"sha256":h(b"model"),"operation":recipe[0]}]}))
                cap={"runtime":{"version":"0.4.0"},"cameraPlan":{"camera":{"view":1}},"focusBounds":[[-1,-1,-1],[1,1,1]],
                     "scope":"selected real states only; full replay retained","sampleIndices":[1],"sourceGLBSha256":h(b"model"),
                     "rows":[{"index":1,"inputSha256":h(b"model"),"nativeCaptureSha256":h(b"wide"),"file":"w.png","triangleCount":1,
                       "focusDetail":{"camera":{"view":2},"inputSha256":h(b"model"),"restoredSha256":h(b"wide"),"worldBounds":[[-1,-1,-1],[1,1,1]],"file":"d.png","sha256":h(b"detail")}}]}
                (case/"native/capture.json").write_text(json.dumps(cap));caps.append(cap);specs.append((name,name,name,[1,None],recipe,name+".json"))
            stats={"focusBounds":[[-1,-1,-1],[1,1,1]]};(root/"experiment-result.json").write_text(json.dumps(stats))
            desc=lambda n,i,o:("真实",[],o["type"])
            result=bind_sampled_cases(root,root/"ok",specs,caps,stats,desc)
            self.assertIsNone(result[0]["rows"][1])
            (root/"b/native/d.png").write_bytes(b"tampered")
            with self.assertRaises(ValueError):bind_sampled_cases(root,root/"bad",specs,caps,stats,desc)

class EspressoGroupTransfer(unittest.TestCase):
    def test_source_group_copy_replaces_only_three_operations(self):
        import copy
        from espresso_group_transfer import source,derive,group_copies
        _,old,_=source();new=derive(old)
        self.assertEqual(new[:42],old[:42])
        self.assertEqual(new[43:],old[45:])
        self.assertEqual(len(new),46)
        self.assertEqual(new[42],{**old[42],"nodes":[11,12,13]})
        for i,key,value in ((42,"offset",[.1,0,0]),(43,"nodes",[14]),(44,"node",12),(45,"node",16)):
            bad=copy.deepcopy(old);bad[i][key]=value
            with self.assertRaises(ValueError):derive(bad)
        for steps in ([old[42],old[42]], [old[42],{**old[43],"node":14,"nodes":[14]}],
                      [old[42],{**old[43],"offset":[.31,0,0]}],
                      [old[42],{**old[43],"unexpected":True}]):
            with self.assertRaises(ValueError):group_copies(steps,14)

    def test_only_recipe_steps_are_ignored_during_geometric_comparison(self):
        from espresso_group_transfer import no_history
        a={"asset":{"extras":{"arachneHardSurface":{"version":2,"steps":[1,2],"digest":"a","frames":[]}}}}
        b={"asset":{"extras":{"arachneHardSurface":{"version":2,"steps":[3],"digest":"a","frames":[]}}}}
        self.assertEqual(no_history(a),no_history(b))
        b["asset"]["extras"]["arachneHardSurface"]["digest"]="b"
        self.assertNotEqual(no_history(a),no_history(b))
        self.assertEqual(a["asset"]["extras"]["arachneHardSurface"]["steps"],[1,2])
