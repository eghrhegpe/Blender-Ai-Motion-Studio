# test-suite: unit order=97
import copy
import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.adapt_l0_stats import adapt


def fixture():
    events = [dict(index=i,line=line,label=name,triangles=tri) for i,(line,name,tri) in enumerate(
        [(10,"base",12),(14,"wheel",32),(14,"wheel",52)])]
    frames = [dict(frame=k,step=i,label=events[i]["label"],line=events[i]["line"],
                   parts=i+1,triangles=events[i]["triangles"],totalParts=3,totalTriangles=52)
              for k,i in enumerate([0,0,1,2,2,2])]
    return dict(events=events,perFrame=frames,fps=30,frames=len(frames),totalParts=3,totalTriangles=52)


class AdapterTests(unittest.TestCase):
    def test_real_frame_indices(self):
        f,t=adapt(fixture())
        self.assertEqual([s["frame"] for s in t["shots"]],[0,2,3])
        self.assertEqual([s["step"] for s in t["shots"]],[0,1,2])
        self.assertEqual([s["line"] for s in t["shots"]],[10,14,14])
        self.assertEqual(t["seconds"],0.2)
    def test_corrupt(self):
        for field, value in [("line",99),("triangles",999),("frame",5),("step",2),
                             ("parts",99),("label","not recorded")]:
            with self.subTest(field=field):
                data=copy.deepcopy(fixture());data["perFrame"][2][field]=value
                with self.assertRaises(ValueError): adapt(data)


if __name__=="__main__":
    unittest.main()
