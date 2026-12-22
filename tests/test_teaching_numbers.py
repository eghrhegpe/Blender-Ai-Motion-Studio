# test-suite: unit order=87
"""Teaching-text numeric consistency: catches prose that drifts from the model."""
import unittest

from engine import teaching_numbers as tn


class TeachingNumberTests(unittest.TestCase):
    def setUp(self):
        # Realised goblet ring chain (radii, z) and wall thickness.
        self.radii = [0.55, 0.51975, 0.370062, 0.095106, 0.08512, 0.115167, 0.140158,
                      0.400432, 0.520562, 0.589276, 0.560402, 0.503241, 0.521358]
        self.zs = [0.02, 0.07, 0.13, 0.26, 0.41, 0.68, 0.76,
                   1.06, 1.18, 1.28, 1.48, 1.78, 1.86]
        self.profile = tn.profile_payload(self.radii, self.zs, 0.02, 32)

    def test_consistent_prose_passes(self):
        items = [
            ("ch1 prep", "缩小到半径 0.55 m，抬到 z=0.02 当杯脚底沿。"),
            ("ch1 result", "杯脚从 z=0.02 的半径 0.55 m 外翻边，经 0.11 m 高的弧面收到 z=0.13 的半径 0.37 m。"),
            ("ch3", "杯腹最宽在 z=1.28 的半径 0.589 m，杯口收在 z=1.86 的半径 0.52 m，共 32 条边封底。"),
            ("ch5", "底部半径约 0.59 m、总高 1.86 m，壁厚约 0.02 m。"),
        ]
        self.assertEqual(tn.check_items(items, self.profile), [])

    def test_stale_plus_004_goblet_prose_is_flagged(self):
        stale = [
            ("ch1 prep", "缩小到半径 0.55 m，抬到 z=0.06 当杯脚底沿。"),
            ("ch1 result", "杯脚从 z=0.06 的半径 0.55 m 外翻边，经 0.11 m 高的弧面收到 z=0.17 的半径 0.37 m。"),
            ("ch2 result", "细梗从 z=0.30 的半径 0.095 m 起，经 z=0.45 的 0.085 m 收腰，到 z=0.80 的半径 0.14 m。"),
            ("ch3 result", "杯腹最宽在 z=1.32 的半径 0.589 m，杯口收在 z=1.90 的半径 0.52 m。"),
        ]
        violations = tn.check_items(stale, self.profile)
        flagged = " | ".join(violations)
        for bad in ("z=0.06", "z=0.17", "z=0.30", "z=0.45", "z=0.80", "z=1.32", "z=1.90"):
            self.assertIn(bad, flagged)

    def test_wrong_radius_and_edge_count_are_flagged(self):
        items = [
            ("radius", "杯腹鼓到 0.55 m。"),       # 0.55 is a radius, but not this belly radius? still in radii -> passes
            ("wrong radius", "杯腹鼓到 0.63 m。"),
            ("edges", "填成一个 24 边形封住杯底，共 24 条边。"),
        ]
        violations = tn.check_items(items, self.profile)
        joined = " | ".join(violations)
        self.assertIn("0.63", joined)
        self.assertIn("24", joined)
        self.assertNotIn("杯腹鼓到 0.55", joined)

    def test_lesson_items_cover_titles_and_steps(self):
        lesson = {
            "title": "示例",
            "chapters": [{"title": "章", "prep": "抬到 z=0.06", "result": "半径 0.33 m", "steps": [{"title": "落到 z=0.06"}]}],
        }
        items = list(tn.lesson_text_items(lesson))
        locations = [where for where, _ in items]
        self.assertIn("chapter 1 steps" if False else "chapter 1 step 1 title", locations)
        violations = tn.check_items(items, self.profile)
        self.assertEqual(len(violations), 4)  # prep z=0.06, result radius hint + length, step z=0.06


if __name__ == "__main__":
    unittest.main()