# test-suite: unit order=47
"""Pure-Python tests for shadow-mode L2 part relationship proposals."""
import unittest
from engine import zero_rule_l2 as l2


def metric(label, lo, hi, horizontal_plate=False):
    size = [hi[k] - lo[k] for k in range(3)]
    return {
        "label": label, "vertices": 8, "finite": True, "lo": lo, "hi": hi, "size": size,
        "max_dim": max(size), "min_dim": min(size), "aspect": 0.05,
        "volume": size[0] * size[1] * size[2] if all(x > 0 for x in size) else 0,
        "height_lo": lo[2], "height_hi": hi[2], "up_extent": size[2],
        "horizontal_span": max(size[0], size[1]),
        "horizontal_plate": horizontal_plate,
        "horizontal_area": max(size[0], size[1]) ** 2,
        "max_span": (size[0] ** 2 + size[1] ** 2 + size[2] ** 2) ** 0.5,
    }


def chair_metrics():
    return [
        metric("p1", [-1, -1, 1], [1, 1, 1.2], True),
        metric("p2", [.7, .7, 0], [.9, .9, 1]),
        metric("p3", [-.9, .7, 0], [-.7, .9, 1]),
    ]


class ZeroRuleL2Tests(unittest.TestCase):
    def test_connected_grounded_supports(self):
        out = l2.analyze_l2(chair_metrics())
        s = {x["code"]: x for x in out["suggestions"]}
        self.assertTrue(s["support_structure"]["ok"])
        self.assertTrue(s["part_connection"]["ok"])
        self.assertTrue(s["grounding"]["ok"])
        self.assertEqual(out["support_parts"], ["p2", "p3"])

    def test_detached_support_is_flagged_with_gap(self):
        ms = chair_metrics()
        ms[1]["lo"][0] += 0.4
        ms[1]["hi"][0] += 0.4
        s = {x["code"]: x for x in l2.analyze_l2(ms)["suggestions"]}
        self.assertFalse(s["part_connection"]["ok"])
        self.assertEqual(s["part_connection"]["evidence"]["disconnected_supports"], ["p2"])
        self.assertGreater(s["part_connection"]["evidence"]["gaps"][0]["gap_m"], 0.09)

    def test_floating_bearing_is_flagged(self):
        ms = chair_metrics()
        ms[0]["lo"][2] += 0.08
        ms[0]["hi"][2] += 0.08
        ms[0]["height_lo"] += 0.08
        ms[0]["height_hi"] += 0.08
        s = {x["code"]: x for x in l2.analyze_l2(ms)["suggestions"]}
        self.assertFalse(s["part_connection"]["ok"])
        self.assertEqual(len(s["part_connection"]["evidence"]["disconnected_supports"]), 2)

    def test_uniform_scale_keeps_relations(self):
        ms = chair_metrics()
        for m in ms:
            m["lo"] = [x * 0.9 for x in m["lo"]]
            m["hi"] = [x * 0.9 for x in m["hi"]]
            m["height_lo"] *= 0.9
            m["height_hi"] *= 0.9
            m["max_span"] *= 0.9
        s = {x["code"]: x for x in l2.analyze_l2(ms)["suggestions"]}
        self.assertTrue(s["support_structure"]["ok"])
        self.assertTrue(s["part_connection"]["ok"])
        self.assertTrue(s["grounding"]["ok"])


if __name__ == "__main__":
    unittest.main()
