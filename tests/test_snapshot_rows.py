# test-suite: unit order=26
"""Exact evaluated-mesh row layout, with deterministic RNA access counts."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from snapshot_rows import render_rows


class RNAList(list):
    def __init__(self, values):
        super().__init__(values)
        self.lookups = []

    def __getitem__(self, key):
        self.lookups.append(key)
        return super().__getitem__(key)


class Triangle(SimpleNamespace):
    normal_reads = 0

    @property
    def normal(self):
        self.normal_reads += 1
        return self.face_normal


class SnapshotRowsTests(unittest.TestCase):
    def test_exact_row_order_normals_materials_and_rna_budget(self):
        points = [[0., -0., 0.], [1., 0., 0.], [1., 1., 0.], [0., 1., 0.]]
        normals = [(1., 0., 0.), (0., 1., 0.), (0., 0., 1.), (-1., 0., 0.)]
        triangles = [
            Triangle(vertices=(0, 1, 2), polygon_index=0, use_smooth=True, face_normal=(0., 1., 0.)),
            Triangle(vertices=(0, 2, 3), polygon_index=0, use_smooth=True, face_normal=(0., 1., 0.)),
            Triangle(vertices=(2, 1, 0), polygon_index=1, use_smooth=False, face_normal=(0., 0., -1.)),
        ]
        mesh = SimpleNamespace(
            loop_triangles=triangles,
            vertices=RNAList(SimpleNamespace(normal=n) for n in normals),
            polygons=RNAList(SimpleNamespace(material_index=m) for m in (3, 7)),
        )
        expected = [[*points[k], *normals[k], 3] for k in (0, 1, 2, 0, 2, 3)]
        expected += [[*points[k], 0., 0., -1., 7] for k in (2, 1, 0)]
        self.assertEqual(repr(render_rows(mesh, points)), repr(expected))
        self.assertEqual(mesh.vertices.lookups, [0, 1, 2, 3])
        self.assertEqual(mesh.polygons.lookups, [0, 0, 1])
        self.assertEqual([t.normal_reads for t in triangles], [0, 0, 1])

    def test_loose_vertices_keep_degenerate_triangles(self):
        mesh = SimpleNamespace(loop_triangles=[])
        points = [[1., -0., 2.], [3., 4., 5.]]
        self.assertEqual(repr(render_rows(mesh, points)),
                         repr([[*p, 0., 0., 1., 0] for p in points for _ in range(3)]))


if __name__ == "__main__":
    unittest.main()
