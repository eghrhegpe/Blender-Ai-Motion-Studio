"""Pure read-only projection tests for original batch indexing."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from arachne_native_batch_nav import native_batch_navigation, linear_repetitions, observation_rates


def fixture(annex=True):
    spec = {"chapters": [{"index": 0, "partCount": 0, "endPartCount": 0, "revision": 0},
                         {"index": 1, "partCount": 3, "endPartCount": 3, "revision": 1},
                         {"index": 2, "partCount": 2, "endPartCount": 5, "revision": 2}],
            "batches": [{"chapter": 0, "ordinal": 0, "argv": ["--json", "project", "create"],
                         "receipt": {"revision": 0, "partCount": 0}}],
            "steps": [], "glassAnnex": {"kind": "material-transform-not-native-part-add",
                                        "chapter": 3} if annex else None}
    for i, count in ((1, 3), (2, 2)):
        payload = f"final/trajectory/group-{i}.json"
        spec["batches"].append(
            {"chapter": i, "ordinal": 0, "partCount": count, "payload": payload,
             "payloadSha256": "a"*64,
             "argv": ["--json", "part", "add", "--file", "room.json", "--from", f"group-{i}.json"],
             "receipt": {"revision": i, "partCount": len(spec["steps"])+count}})
        for row in range(count):
            k = len(spec["steps"])
            spec["steps"].append(
                {"chapter": i, "params": {"name": f"part-{k}", "shape": "cube",
                                           "size": [1, 2, 3], "position": [0.25*k, 0, 0]},
                 "provenance": {"batch": i, "row": row, "source": payload, "historicalRevision": i},
                 "teaching": {"commandIndices": [0]}})
    return spec


class NativeBatchNavTest(unittest.TestCase):
    def test_exact_ranges_repetition_and_material_annex(self):
        d = fixture()
        before = copy.deepcopy(d)
        b = native_batch_navigation(d)
        self.assertEqual(d, before)
        self.assertEqual(b["nativeBatchCount"], 2)
        self.assertEqual([(x["start"], x["end"], x["kind"], x["count"]) for x in b["units"]],
                         [(0, 3, "native-batch", 3), (3, 5, "native-batch", 2),
                          (5, 6, "material-annex", 0)])
        self.assertEqual(b["units"][0]["repetitions"], [
            {"start": 0, "end": 3, "count": 3, "axis": "X",
             "spacingM": .25, "maxResidualM": 0.0}])
        self.assertEqual(b["units"][1]["repetitions"], [])
        self.assertIsNone(b["units"][-1]["revision"])

    def test_no_inferred_batch_for_missing_history(self):
        d = fixture(False)
        del d["batches"]
        self.assertIsNone(native_batch_navigation(d))

    def test_observation_preserves_material_extrema_batches_and_annex(self):
        def step(i, size, color="brown", **extra):
            return {"name": f"plank {i:02d}", "params": {
                "shape": "cube", "size": size, "position": [i, 0, 0],
                "rotation": [0, 0, 0], "material": {"color": color}, **extra},
                "teaching": {"geometry": {"vertexCount": 24, "triangles": 12,
                                         "attributes": ["POSITION", "NORMAL"]}}}
        steps = [step(i, [1, .1, v], "gold" if i in (3, 4) else "brown")
                 for i, v in enumerate([2, 3, 4, 5, 4, 1, 2, 3, 2])]
        d = {"steps": steps, "glassAnnex": {"kind": "material-transform-not-native-part-add"}}
        nav = {"units": [{"kind": "native-batch", "start": 0, "end": 9},
                         {"kind": "material-annex", "start": 9, "end": 10}]}
        before = copy.deepcopy(d)
        self.assertEqual(observation_rates(d, nav), [1, 4, 4, 1, 4, 1, 4, 4, 1, 1])
        self.assertEqual(d, before)
        self.assertEqual(observation_rates(d, None), [1] * 10)
        d["steps"][4]["params"]["size"][0] = 2  # two varying dimensions, not same section
        self.assertEqual(observation_rates(d, nav), [1, 1, 1, 1, 1, 1, 4, 1, 1, 1])  # exact repetitions remain eligible
        d["steps"] = [step(i, [1, .1, 2]) for i in range(9)]
        d["steps"][3]["params"]["bevel"] = .2
        d["steps"][4]["teaching"] = {}  # no geometry evidence
        rates = observation_rates(d, nav)
        self.assertEqual([rates[i] for i in (0, 3, 4, 8, 9)], [1]*5)
        self.assertIn(4, rates)
        nav["units"] = [{"kind": "native-batch", "start": 0, "end": 5},
                        {"kind": "native-batch", "start": 5, "end": 9},
                        {"kind": "material-annex", "start": 9, "end": 10}]
        rates = observation_rates(d, nav)
        self.assertEqual([rates[i] for i in (0, 4, 5, 8, 9)], [1]*5)

    def test_rejects_source_and_receipt_tampering(self):
        for case in ("payload", "payload-sha", "ordinal", "revision", "part-count",
                     "chapter", "chapter-revision", "row", "batch", "source",
                     "provenance-revision", "command-index", "reorder", "annex"):
            with self.subTest(case=case):
                d = fixture()
                b, s = d["batches"][1], d["steps"][0]
                if case == "payload": b["payload"] = "different.json"
                elif case == "payload-sha": b["payloadSha256"] = "bad"
                elif case == "ordinal": b["ordinal"] = 1
                elif case == "revision": b["receipt"]["revision"] = 9
                elif case == "part-count": b["receipt"]["partCount"] = 2
                elif case == "chapter": b["chapter"] = 2
                elif case == "chapter-revision": d["chapters"][1]["revision"] = 3
                elif case == "row": s["provenance"]["row"] = 1
                elif case == "batch": s["provenance"]["batch"] = 2
                elif case == "source": s["provenance"]["source"] = "other.json"
                elif case == "provenance-revision": s["provenance"]["historicalRevision"] = 4
                elif case == "command-index": s["teaching"]["commandIndices"] = [1]
                elif case == "reorder": d["steps"][0], d["steps"][1] = d["steps"][1], d["steps"][0]
                elif case == "annex": d["glassAnnex"]["kind"] = "part-add"
                with self.assertRaises(ValueError):
                    native_batch_navigation(d)

    def test_repetition_requires_contiguous_equal_params_and_regular_axis(self):
        s = fixture()["steps"][:3]
        self.assertEqual(linear_repetitions(s, 10)[0]["start"], 10)
        for case in ("size", "rotation", "material", "offset", "diagonal", "duplicate-position"):
            with self.subTest(case=case):
                x = copy.deepcopy(s)
                p = x[-1]["params"]
                if case == "size": p["size"] = [2, 2, 3]
                elif case == "rotation": p["rotation"] = [0, 0, 90]
                elif case == "material": p["material"] = {"name": "new"}
                elif case == "offset": p["position"] = [0.51, 0, 0]
                elif case == "diagonal": p["position"] = [.5, .2, 0]
                elif case == "duplicate-position": p["position"] = [.25, 0, 0]
                self.assertEqual(linear_repetitions(x, 0), [])

if __name__ == "__main__":
    unittest.main()
