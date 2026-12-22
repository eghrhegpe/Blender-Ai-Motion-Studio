# test-suite: unit order=76
"""R7-A progressive chunk plan: split, manifest, and strict reconstruction checks."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

import geometry_pool  # noqa: E402
import lesson_chunks  # noqa: E402


def _lesson():
    pieces = {
        "Cube-1": [[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 1]], []],
        "Cube-2": [[[0, 0, 1], [1, 0, 1], [0, 1, 1]], [[0, 1]], []],
    }
    frames = [[["Cube-1", "座面"]], [["Cube-1", "座面"]],
              [["Cube-2", "靠背"]], [["Cube-2", "靠背"]],
              [["Cube-1", "座面"]], [["Cube-2", "靠背"]]]
    track = [
        [0, 0, 0, None, [[], [], []]],
        [10, 0, 1, [[0.1, 0.2, 0.3]], [[1]]],
        [20, 1, 2, None, [[], [], []]],
        [30, 2, 3, [[0.4, 0.5, 0.6]], [[2]]],
        [40, 3, 4, None, [[], [], []]],
        [50, 5, 5, [[0.7, 0.8, 0.9]], [[3]]],
    ]
    ir = {"fps": 10, "length": 60,
          "steps": [{"start": i * 10, "length": 10} for i in range(6)],
          "track": track}
    return {
        "schema": 1, "title": "分块示例", "chapters": ["起形", "定稿"],
        "steps": [{"index": i, "chapter": i // 3, "title": f"步骤{i}",
                    "keys": "Enter", "hints": [], "at": float(i), "d": 1.0}
                   for i in range(6)],
        "stops": [0.1] * 6, "total": 6.0, "start_hint": "从空场景开始",
        "geometry": [pieces, frames, ir],
    }


def _force_split(data, **kw):
    return lesson_chunks.plan_chunks(data, chunk_steps=kw.pop("chunk_steps", 2),
                                     min_split_bytes=0, min_split_steps=0, **kw)


class LessonChunksTests(unittest.TestCase):
    def test_small_lesson_stays_single_embedded(self):
        data = _lesson()
        plan = lesson_chunks.plan_chunks(data, chunk_steps=2)
        self.assertEqual(plan["report"]["chunk_count"], 1)
        self.assertTrue(plan["report"]["single"])
        self.assertEqual([c["steps"] for c in plan["chunks"]], [[0, 6]])
        self.assertTrue(plan["chunks"][0]["embedded"])
        self.assertEqual(plan["base"]["chunk_policy"]["single"], True)
        self.assertEqual(len(plan["base"]["chunks"]), 1)
        self.assertEqual(len(plan["base"]["steps"]), 6)
        bp, bf, bir = geometry_pool.decode_pool(plan["base"]["geometry"])
        self.assertEqual(bf, data["geometry"][1])
        self.assertEqual(bir.get("track", []), data["geometry"][2].get("track", []))
        self.assertEqual(bp, data["geometry"][0])

    def test_byte_threshold_falls_back_to_single_when_forced(self):
        data = _lesson()
        plan = lesson_chunks.plan_chunks(data, chunk_steps=2, min_split_bytes=10 ** 9, min_split_steps=0)
        self.assertTrue(plan["report"]["single"])
        self.assertIsNotNone(plan["report"]["full_geometry_bytes"])
        self.assertLess(plan["report"]["full_geometry_bytes"], 10 ** 9)
        split = lesson_chunks.plan_chunks(data, chunk_steps=2, min_split_bytes=1, min_split_steps=0)
        self.assertFalse(split["report"]["single"])
        self.assertEqual(len(split["chunks"]), 3)

    def test_base_preserves_metadata_and_reconstructs_geometry_exactly(self):
        data = _lesson()
        plan = _force_split(data)
        base = plan["base"]

        self.assertEqual(base["title"], data["title"])
        self.assertEqual(base["chapters"], data["chapters"])
        self.assertEqual(len(base["steps"]), len(data["steps"]))
        self.assertEqual(base["chunks"][0]["embedded"], True)
        self.assertEqual([c["steps"] for c in plan["chunks"]],
                         [[0, 2], [2, 4], [4, 6]])

        # Reconstruct from base + later chunks and compare against the original expanded geometry.
        op = data["geometry"][0]
        of = data["geometry"][1]
        oir = data["geometry"][2]
        bp, bf, bir = geometry_pool.decode_pool(plan["base"]["geometry"])
        merged_pieces, merged_frames, merged_track = dict(bp), list(bf), list(bir.get("track", []))
        for chunk in plan["chunks"][lesson_chunks.EMBEDDED_CHUNKS:]:
            cp, cf, cir = geometry_pool.decode_pool(chunk["payload"])
            merged_pieces.update(cp)
            merged_frames.extend(cf)
            merged_track.extend(cir.get("track", []))
        self.assertEqual(merged_frames, of)
        self.assertEqual(merged_track, oir.get("track", []))
        self.assertEqual(merged_pieces, op)

    def test_track_less_timeline_plans_without_crash(self):
        data = _lesson()
        data["geometry"][2].pop("track")
        plan = _force_split(data)
        self.assertEqual(len(plan["chunks"]), 3)
        self.assertEqual(plan["base"]["steps"][0]["title"], "步骤0")

    def test_reconstruction_mismatch_is_rejected(self):
        plan = _force_split(_lesson())
        # Tamper a vertex in a later chunk payload; the strict check must catch it.
        victim = plan["chunks"][1]["payload"]
        # packed ir track is nested; mutate a numeric coordinate through decoded form.
        cp, cf, cir = geometry_pool.decode_pool(victim)
        cir["track"][0][3][0][0] = 999.0
        victim[2] = cir
        with self.assertRaises(ValueError):
            lesson_chunks._reconstruction_matches(
                plan["base"], plan["chunks"],
                _lesson()["geometry"][0], _lesson()["geometry"][1], _lesson()["geometry"][2])

    def test_chunk_js_quoting_is_inline_safe(self):
        plan = _force_split(_lesson())
        js = lesson_chunks.chunk_js(1, plan["chunks"][1]["payload"])
        self.assertNotIn("</script>", js)
        self.assertIn("window.MOTION_LESSON_CHUNKS[1]=", js)


if __name__ == "__main__":
    unittest.main()
