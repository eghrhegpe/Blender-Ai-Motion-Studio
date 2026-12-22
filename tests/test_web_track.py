# test-suite: unit order=22
"""Offline track checks without loading Blender or a GL context."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

import numpy as np


def web_track(frame_rows, mirror_selection=True, narrations=()):
    def sample(frame):
        return types.SimpleNamespace(scene_time=float(frame), step=frame)

    def positions(t):
        row = frame_rows[int(t)]
        return int(t), int(t), ([] if row is None else [row])

    def editstate(i, q):
        return "VERT", [[0, 0, 0]] * 3, [], [], [[i % 3], [], []] if mirror_selection else [[], [], []]

    dependencies = {
        "film": types.SimpleNamespace(positions=positions, snaps=[[]] + [
            [] if row is None else [None] for row in frame_rows
        ]),
        "overlay": types.SimpleNamespace(editstate=editstate),
        "lesson_ir": types.SimpleNamespace(sample=sample, snapshot=lambda i, q: i+1),
        "scene": types.SimpleNamespace(S=[{"narration": text} for text in narrations]),
        "timeline": types.SimpleNamespace(
            FPS=1,
            total=len(frame_rows),
            starts12=list(range(len(narrations))),
            counts=[1] * len(narrations),
            events=[[types.SimpleNamespace(frame=0, text=f"cue {i}")] for i in range(len(narrations))],
        ),
    }
    spec = importlib.util.spec_from_file_location("web_track_test", Path(__file__).resolve().parents[1]/"engine/web_track.py")
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, dependencies):
        spec.loader.exec_module(module)
    return module


class WebTrackTests(unittest.TestCase):
    def test_reuses_geometry_without_hiding_selection_or_changed_mesh(self):
        base = [[0., 0., 0.], [0., 1., 0.], [1., 0., 0.]]
        row = np.array(base)
        shifted = row + [0.5, 0., 0.]
        for cached in (row, shifted):
            cached.setflags(write=False)
        module = web_track([row, row, shifted, shifted])
        pieces = {"a": [base, [], [[0, 1, 2]]], "b": [shifted.tolist(), [], [[0, 1, 2]]]}
        # Same row identity twice, then both a new row and a new key: the
        # latter uses the same shifted row with a different reference mesh.
        with patch.object(module.np, "allclose", wraps=np.allclose) as checks:
            result = module.compile_track(pieces, [[["a", "part"]]] * 3 + [[["b", "part"]]])
        self.assertEqual(checks.call_count, 6)
        self.assertEqual([r[3] for r in result["track"]], [None, None, shifted.tolist(), None])
        self.assertEqual([r[4][0] for r in result["track"]], [[0], [1], [2], [0]])

    def test_empty_snapshot_cannot_leak_prior_vertex_override(self):
        base = np.eye(3)
        row = base + [0., 0., 1.]
        row.setflags(write=False)
        module = web_track([row, None, row])
        with patch.object(module.np, "allclose", wraps=np.allclose) as checks:
            result = module.compile_track(
                {"a": [base.tolist(), [], [[0, 1, 2]]]}, [[["a", "part"]], [], [["a", "part"]]]
            )
        self.assertEqual(checks.call_count, 2)
        self.assertEqual([r[3] for r in result["track"]], [row.tolist(), None, row.tolist()])
        self.assertEqual(result["track"][1][4], [[], [], []])

    def test_writable_row_modified_in_place_is_revalidated(self):
        base = np.eye(3)
        row = base.copy()
        module = web_track([row, row])
        original = module.positions

        def positions(t):
            result = original(t)
            if t == 1:
                row[0, 0] += .5
            return result

        module.positions = positions
        output = module.compile_track({"a": [base.tolist(), [], [[0, 1, 2]]]}, [[["a", "part"]]] * 2)
        self.assertEqual([r[3] for r in output["track"]], [None, row.tolist()])

    def test_first_inconsistent_indexed_surface_still_fails(self):
        base = [[0., 0., 0.], [0., 1., 0.], [1., 0., 0.]]
        module = web_track([np.array(base)])
        with self.assertRaisesRegex(ValueError, "Inconsistent indexed surface at frame 0"):
            module.compile_track({"a": [base, [], [[0, 0, 2]]]}, [[["a", "part"]]])

    def test_line_mesh_drops_degenerate_duplicated_vertices(self):
        base = np.eye(3)
        changed = base + [0., 0., 1.]
        module = web_track([np.repeat(base, 3, axis=0), np.repeat(changed, 3, axis=0)])
        result = module.compile_track({"a": [base.tolist(), [], []]}, [[["a", "part"]]] * 2)
        self.assertEqual([r[3] for r in result["track"]], [None, changed.tolist()])

    def test_step_narration_survives_the_web_track_projection(self):
        module = web_track([None, None], narrations=("沿 +Z 抬高底圈。", ""))
        result = module.compile_track({}, [[], []])
        self.assertEqual([step["narration"] for step in result["steps"]], ["沿 +Z 抬高底圈。", ""])


if __name__ == "__main__":
    unittest.main()
