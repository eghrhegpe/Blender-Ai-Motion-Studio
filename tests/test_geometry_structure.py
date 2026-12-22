# test-suite: unit geometry order=33
"""L2 mesh structure tests: loops, components, orientation, cap/volume, flood."""
import unittest

from engine import geometry_structure as gs


CUBE_V = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
          (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
CUBE_F = [
    [0, 3, 2, 1],  # bottom (outward -z)
    [4, 5, 6, 7],  # top (+z)
    [0, 1, 5, 4],  # front (-y)
    [2, 3, 7, 6],  # back (+y)
    [1, 2, 6, 5],  # right (+x)
    [3, 0, 4, 7],  # left (-x)
]


class StructureTests(unittest.TestCase):
    def test_closed_cube_audit(self):
        t = gs.surface_topology(len(CUBE_V), CUBE_F)
        self.assertTrue(t["closed"])
        self.assertTrue(t["orientation_consistent"])
        self.assertEqual((t["vertices"], t["edges"], t["faces"], t["euler"]), (8, 12, 6, 2))
        self.assertEqual(t["genus"], 0)
        self.assertEqual(t["connected_components"], 1)
        self.assertAlmostEqual(gs.signed_volume(CUBE_V, CUBE_F), 1.0, places=9)

    def test_inverted_and_disconnected(self):
        inv = [list(reversed(f)) for f in CUBE_F]
        t = gs.surface_topology(len(CUBE_V), inv)
        self.assertTrue(t["closed"])
        # Flipping every face keeps the surface consistently oriented, but the
        # signed volume becomes negative; callers use sign to detect inside-out shells.
        self.assertTrue(t["orientation_consistent"])
        self.assertAlmostEqual(gs.signed_volume(CUBE_V, inv), -1.0, places=9)
        shifted = [[v + 8 for v in f] for f in CUBE_F]
        comps, _ = gs.face_components(CUBE_F + shifted)
        self.assertEqual(comps, 2)

    def test_boundary_loop_and_cap_volume(self):
        open_cube = CUBE_F[1:]  # remove top face
        loops = gs.boundary_loops(len(CUBE_V), open_cube)
        self.assertEqual(len(loops), 1)
        self.assertTrue(loops[0]["closed"])
        self.assertEqual(loops[0]["edges"], 4)
        res = gs.cap_and_measure(CUBE_V, open_cube)
        self.assertEqual(res["cap_faces_added"], 1)
        self.assertTrue(res["post_cap"]["closed"])
        self.assertTrue(res["post_cap"]["orientation_consistent"])
        self.assertEqual(res["post_cap"]["components"], 1)
        self.assertAlmostEqual(res["volume_m3"], 1.0, places=9)
        # Remove both top and bottom -> two boundary loops must reject.
        two_open = [CUBE_F[2], CUBE_F[3], CUBE_F[4], CUBE_F[5]]
        with self.assertRaisesRegex(ValueError, "expected 1 boundary loop"):
            gs.cap_and_measure(CUBE_V, two_open)
        # Inverted open shell: cap keeps positive volume and reports flipped normals.
        inv_open = [list(reversed(f)) for f in open_cube]
        inv_res = gs.cap_and_measure(CUBE_V, inv_open)
        self.assertAlmostEqual(inv_res["volume_m3"], 1.0, places=9)
        self.assertTrue(inv_res["normals_flipped"])

    def test_flood_region_stops_at_boundary_faces(self):
        faces = [[0, 1, 2], [1, 3, 2], [2, 3, 4], [3, 5, 4]]
        region, blocked = gs.flood_region(faces, 0, stop_faces={3})
        self.assertEqual(region, {0, 1, 2})
        self.assertGreaterEqual(blocked, 1)
        small, _ = gs.flood_region(faces, 0, stop_faces={1})
        self.assertEqual(small, {0})
        # Shared-vertex-only polygons do not flood across (edge adjacency only).
        touch = [[0, 1, 2], [2, 3, 4]]
        r, _ = gs.flood_region(touch, 0)
        self.assertEqual(r, {0})

    def test_graph_path_order(self):
        order, info = gs.graph_path_order(4, [(0, 1), (1, 2), (2, 3)])
        self.assertTrue(info["is_path"])
        self.assertIn(order, ([0, 1, 2, 3], [3, 2, 1, 0]))
        _o, bad = gs.graph_path_order(4, [(0, 1), (1, 2), (2, 3), (3, 0)])
        self.assertFalse(bad["is_path"])
        _o, dis = gs.graph_path_order(4, [(0, 1), (2, 3)])
        self.assertFalse(dis["is_path"])

    def test_degenerate_cap_rejected(self):
        # A single triangle has a 3-edge closed boundary, capping makes a flat
        # double-sided "solid" with zero volume; contract callers check ranges.
        verts = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
        res = gs.cap_and_measure(verts, [[0, 1, 2]], expected_loops=1, min_loop_edges=3)
        self.assertAlmostEqual(res["volume_m3"], 0.0, places=12)
        with self.assertRaises(ValueError):
            gs.cap_and_measure([(0, 0, 0)], [[0, 0, 0]], expected_loops=1)


if __name__ == "__main__":
    unittest.main()