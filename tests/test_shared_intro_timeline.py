"""Real-course compiler checks for shared 3-second intro and unchanged legacy timing.

No Blender render is asserted here: all samples come from the actual DSL compiler.
The same lesson_ir sampler is used by the page track and shared frame capture.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
FLAG="MOTION_STUDIO_SHARED_PRESENTATION"
PROBE=r'''
import json,sys
sys.path.insert(0,sys.argv[2])
sys.argv=sys.argv[:2]
import timeline as t
from lesson_ir import sample
rows=[]
for frame in range(round(t.total*t.FPS)):
    s=sample(frame)
    rows.append(None if s is None else [s.step,s.local,s.phase,s.scene_time])
angles=[t.hero_motion(i/t.FPS,15,45)[1] for i in range(round(t.intro*t.FPS))]
reverse=[t.hero_motion(i/t.FPS,35,10)[1] for i in range(round(t.intro*t.FPS))]
outro=[t.hero_motion(i/t.FPS,15,45,True)[1] for i in range(105)]
print(json.dumps(dict(fps=t.FPS,intro=t.intro,starts=t.starts12,counts=t.counts,stops=t.stops,
    outroStart=round(t.last*t.FPS),total=round(t.total*t.FPS),samples=rows,angles=angles,
    reverse=reverse,outro=outro)))
'''

class TimelineTest(unittest.TestCase):
    def probe(self,course,flag):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/f"{course}.json"
            shutil.copyfile(ROOT/"courses"/course/src.name,src)
            env=dict(os.environ)
            env.pop(FLAG,None)
            if flag is not None:env[FLAG]=flag
            return json.loads(subprocess.check_output([sys.executable,"-c",PROBE,str(src),str(ROOT/"engine")],env=env))
    def test_all_actual_course_samples_shift_exactly_one_second(self):
        for course,n in (("cup",21),("tshirt-d",49),("study-chair",82)):
            with self.subTest(course=course):
                old=self.probe(course,None)
                new=self.probe(course,"1")
                self.assertEqual(old["fps"],new["fps"])
                self.assertEqual((old["intro"],new["intro"]),(2,3))
                self.assertEqual(len(new["counts"]),n)
                self.assertEqual(new["counts"],old["counts"])
                self.assertEqual(new["starts"],[f+30 for f in old["starts"]])
                self.assertEqual(new["total"],old["total"]+30)
                self.assertEqual(new["outroStart"],old["outroStart"]+30)
                self.assertEqual(new["samples"],[None]*30+old["samples"])
                self.assertEqual(new["outro"],old["outro"])
                for actual,previous in zip(new["stops"],old["stops"]):
                    self.assertAlmostEqual(actual,previous+1,places=8)
                self.assertEqual((new["angles"][0],new["angles"][-1]),(15,30))
                self.assertEqual((new["reverse"][0],new["reverse"][-1]),(35,20))
                self.assertTrue(all(a<=b for a,b in zip(new["angles"],new["angles"][1:])))
    def test_invalid_modes_cannot_change_legacy_timeline(self):
        original=self.probe("cup",None)
        for flag in ("0","true","3"):
            self.assertEqual(self.probe("cup",flag),original)

if __name__=="__main__":
    unittest.main()
