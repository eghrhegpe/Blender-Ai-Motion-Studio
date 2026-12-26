import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from arachne_layout_observation import build_observation, candidate_groups, HOLDS
from arachne_director_semantics import derive


def fixture():
    steps = []
    def add(chapter, shape, size, pos, material="stone", batch=1):
        name = f"p{len(steps)+1}"
        steps.append(dict(name=name, chapter=chapter,
                          params=dict(name=name, shape=shape, size=size, position=pos,
                                      rotation=[0, 0, 0], material={"name":material}),
                          teaching={"geometry":{"vertexCount":24,"triangles":12,
                                                 "attributes":["POSITION","NORMAL"]}},
                          provenance={"batch":batch}))
    add(1, "sphere", [.1,.1,.1], [0,.3,0])
    add(2, "sphere", [.1,.1,.1], [0,.3,0], batch=2)
    for r in range(4):
        for c in range(4):
            add(2,"cube",[.9,.1,.9],[r,0,c], "copper" if r == c == 2 else "stone",
                batch=2 if r<2 else 3)
    add(2, "torus", [.1,.1,.1], [0,.3,0], batch=3)
    # Verified staggered rows: first length cycles, remaining length varies.
    for r in range(6):
        L=(.8,1.2,1.6)[r % 3]
        D=3-L
        add(3,"cube",[.9,.1,L],[r,0,L/2],batch=4)
        add(3,"cube",[.9,.1,D],[r,0,L+.1+D/2],batch=4)
    return {"schema":"arachne-full-derived-v1", "scene":"fixture","steps":steps,
            "chapters":[{"index":0,"partCount":0,"endPartCount":0},
                        {"index":1,"partCount":1,"endPartCount":1},
                        {"index":2,"partCount":18,"endPartCount":19},
                        {"index":3,"partCount":12,"endPartCount":31}]}


def bind(spec):
    raw=json.dumps(spec).encode()
    n=len(spec["steps"])
    manifest={"source":{"stepsSha256":hashlib.sha256(raw).hexdigest()},
              "fps":24,"schema":"arachne-fixed-part-render-v1","totalSteps":n,
              "complete":True,"status":"passed","renderer":"arachne-native-v8",
              "secondsPerPart":1,"range":{"start":1,"end":n},"frameCount":n,
              "renderedDistinctStates":n,"durationSeconds":n,"renderedSteps":n,
              "encodedFrameCount":n*24,
              "frames":[{"step":i,"visible":i} for i in range(1,n+1)]}
    return raw,manifest


def build(spec=None, chapter=None, stride=8):
    raw,manifest=bind(fixture() if spec is None else spec)
    return build_observation(raw,json.dumps(manifest).encode(),chapter=chapter,max_stride=stride)


class LayoutObservationTests(unittest.TestCase):
    def test_actual_derive_and_auto_select_grid(self):
        s=fixture(); d=derive(s)
        self.assertEqual(len(d["exactGrids"]),1)
        self.assertEqual(len(d["groups"]),1)
        p=build(s)
        self.assertFalse(p["complete"])
        self.assertEqual(p["chapter"],2)
        self.assertEqual(p["sourceRange"],[2,19])
        self.assertEqual(p["availableChapters"],[2,3])
        self.assertEqual(p["unclassifiedPreserved"],[2,19])
        self.assertGreater(p["omittedCount"],0)
        reps=p["groups"][0]["retainedRepresentatives"]
        # Both first grid neighbors, first palette change, batch entry/completion.
        self.assertTrue({3,4,7,10,11,13,18}.issubset(reps),reps)
        seq=p["sampledSequence"]
        self.assertEqual([s for x in seq for s in x["sourceStepsCoveredSincePrevious"]],
                         list(range(2,20)))
        self.assertTrue(all(x["sourceFrame"]==(x["step"]-1)*24+12 for x in seq))
        self.assertTrue(all(x["holdFrames"]==HOLDS[x["kind"]] for x in seq))
        self.assertEqual(seq[-1]["endFrame"],p["encodedFrameCount"])
        self.assertEqual(p["durationSeconds"],p["encodedFrameCount"]/24)

    def test_explicit_staggered_layout_keeps_first_lengths(self):
        p=build(chapter=3,stride=2)
        self.assertEqual(p["sourceRange"],[20,31])
        g=p["groups"][0]
        self.assertTrue({20,22,24,31}.issubset(g["retainedRepresentatives"]))
        self.assertTrue(all(b["step"]-a["step"]<=2
                            for a,b in zip(p["sampledSequence"],p["sampledSequence"][1:])))
        self.assertEqual(build(chapter=3,stride=2),p)

    def test_no_proof_wrong_chapter_or_unsupported_stride(self):
        for chapter in (0,1,4,True):
            with self.assertRaises(ValueError):
                build(chapter=chapter)
        for stride in (1,9,True,2.5):
            with self.assertRaises(ValueError):
                build(stride=stride)
        s=fixture()
        for t in s["steps"]:
            t["params"]["rotation"]=[0,10,0]
        with self.assertRaises(ValueError):
            build(s)

    def test_invalid_timing_binding_and_preview(self):
        raw,manifest=bind(fixture())
        for mutate in (
            lambda m:m["source"].update(stepsSha256="f"*64),
            lambda m:m.update(schema="arachne-directed-preview-v1"),
            lambda m:m.update(encodedFrameCount=42),
            lambda m:m.update(complete=False),
            lambda m:m["frames"][5].update(step=99),
            lambda m:m["frames"][5].update(visible=99),
        ):
            m=copy.deepcopy(manifest);mutate(m)
            with self.assertRaises(ValueError):
                build_observation(raw,json.dumps(m).encode())

    def test_invalid_chapter_declared_boundary(self):
        s=fixture();s["chapters"][2]["partCount"]-=1
        with self.assertRaises(ValueError):
            build(s)

    def test_no_sampling_discontinuous_or_overlapping_proof(self):
        s=fixture();d=derive(s)
        bad=copy.deepcopy(d)
        bad["exactGrids"][0]["steps"].remove(4)
        with patch("arachne_layout_observation.derive",return_value=bad):
            accepted,rejected=candidate_groups(s,8)
            self.assertEqual([i for i,g in accepted],[3])
            self.assertIn("noncontiguous_or_invalid_membership",[g["reason"] for g in rejected])
        duplicate=copy.deepcopy(d)
        duplicate["exactGrids"].append(duplicate["exactGrids"][0])
        with patch("arachne_layout_observation.derive",return_value=duplicate):
            accepted,rejected=candidate_groups(s,8)
            self.assertEqual([i for i,g in accepted],[3])
            self.assertEqual([g["reason"] for g in rejected],
                             ["overlapping_layout_evidence"]*2)


if __name__=="__main__":
    unittest.main()
