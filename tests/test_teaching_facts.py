"""Existing source facts and negative controls; not an execution/export contract."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "tools"), str(ROOT / "engine")]
from engine.procedural_contract import load_bound
from scripts.teaching_facts import procedural_fact, native_reveal_fact, native_annex_fact, formal_fact
from engine.shared_teaching import operation_steps
from engine.viewer_split import compile_course_steps
from arachne_full import derive
from arachne_native_batch_nav import native_batch_navigation
from build_procedural_player import player_event


class TeachingFacts(unittest.TestCase):
    def test_actual_native_event_source(self):
        bound = load_bound(ROOT/"courses/n29-native-pleated-skirt/n29-native-pleated-skirt.json")
        lines = bound["script"].splitlines()
        rows = [player_event(e, lines)["teachingFact"] for e in bound["events"]]
        self.assertEqual(len(rows), 12)
        self.assertEqual([r["source"]["nativeRevision"] for r in rows], list(range(1, 13)))
        self.assertEqual([r["state"]["index"] for r in rows], list(range(1, 13)))
        self.assertEqual({r["operation"] for r in rows}, {"loft", "vertexPatch", "assignMaterial"})
        self.assertTrue(all(r["granularity"] == "native-event-record" and r["target"] is None
                            and r["source"]["directLine"] and r["routeLevel"] == "recorded-programmatic"
                            for r in rows))
        self.assertEqual(rows[0]["state"]["triangles"], rows[1]["state"]["triangles"])
        self.assertNotEqual(rows[0]["source"]["checkpointSha256"], rows[1]["source"]["checkpointSha256"])
        e = copy.deepcopy(bound["events"][1])
        e.update(directNativeOperationText="fake route", receiptSha256="fake", verifiedGui=True, keys="G")
        fact = procedural_fact(e, lines)
        self.assertEqual(fact["routeLevel"], "recorded-programmatic")
        self.assertEqual(fact["granularity"], "source-event")
        self.assertIsNone(fact["source"]["directLine"])
        self.assertIsNone(fact["source"]["receiptSha256"])
        self.assertNotIn("keys", fact)

    def test_actual_scene_batches_and_annex(self):
        with tempfile.TemporaryDirectory() as tmp:
            for scene, expected in (("n20",1195),("n21",1505)):
                p = Path(tmp)/scene
                derive(ROOT, scene, p)
                spec = json.loads((p/"steps.json").read_bytes())
                navigation = native_batch_navigation(spec)
                units = {u["index"]: u for u in navigation["units"] if u["kind"] == "native-batch"}
                facts = [native_reveal_fact(step,units[step["provenance"]["batch"]]) for step in spec["steps"]]
                if spec["glassAnnex"]:
                    facts.append(native_annex_fact(spec["glassAnnex"]))
                    self.assertEqual(facts[-1]["granularity"], "derived-material-state")
                    self.assertNotIn("historicalRevision",facts[-1]["source"])
                self.assertEqual(len(facts), expected)
                self.assertTrue(all(f["routeLevel"]=="recorded-programmatic" for f in facts))
                if scene=="n20":
                    self.assertEqual({f["source"]["historicalRevision"] for f in facts[:40]}, {1})
                    self.assertEqual([f["source"]["row"] for f in facts[:40]],list(range(40)))
                    self.assertEqual(len({f["target"]["node"] for f in facts[:40]}),40)
                bad = copy.deepcopy(spec)
                bad["steps"][0]["provenance"]["historicalRevision"] += 1
                with self.assertRaises(ValueError):
                    native_batch_navigation(bad)

    def test_actual_blender_compiled_commands_and_synthetic_grade_controls(self):
        # Real cup source and its existing compiler. Grade table below is a
        # deliberately synthetic contract fixture, not a new rendered GUI proof.
        data = compile_course_steps((ROOT/"courses/cup/cup.json").read_bytes(), "cup")
        steps = data["steps"][:2]
        evidence = {"steps":[{"step":1,"level":"equivalent-derived"},{"step":2,"level":"recorded-programmatic"}],
                    "counts":{"steps":{"equivalent-derived":1,"recorded-programmatic":1}},
                    "recorded":[{"step":2,"compiledCommand":"G Z 1","args":["Z","1"]}]}
        rows = operation_steps(steps,evidence)
        facts = [formal_fact(row,row["evidenceLevel"],i+1) for i,row in enumerate(rows)]
        self.assertEqual(facts[0]["operation"],"CYL")
        self.assertEqual(facts[0]["routeLevel"],"equivalent-derived")
        self.assertEqual(rows[0]["keys"],steps[0]["keys"])
        self.assertEqual(facts[1]["operation"],"G")
        self.assertEqual(rows[1]["keys"],"")
        self.assertEqual(rows[1]["recordedCommand"],"G Z 1")
        forged = copy.deepcopy(evidence)
        forged["steps"][0]["level"]="gui-tested"
        with self.assertRaises(ValueError):
            operation_steps(steps,forged)


if __name__=="__main__":
    unittest.main()
