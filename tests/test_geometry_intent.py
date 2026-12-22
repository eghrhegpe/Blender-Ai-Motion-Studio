"""L2 generic structure recognition tests (no Blender)."""
import unittest

from engine import geometry_intent as gi


def open_cube():
    v = [(-.5, -.5, 0), (.5, -.5, 0), (.5, .5, 0), (-.5, .5, 0),
         (-.5, -.5, 1), (.5, -.5, 1), (.5, .5, 1), (-.5, .5, 1)]
    f = [[0, 3, 2, 1], [0, 1, 5, 4], [2, 3, 7, 6], [1, 2, 6, 5], [3, 0, 4, 7]]
    return v, f


def hollow_box(wall=0.02):
    a, b, z0, z1 = 0.5, 0.5 - wall, 0.0, 1.0
    V = [(-a, -a, z0), (a, -a, z0), (a, a, z0), (-a, a, z0),
         (-a, -a, z1), (a, -a, z1), (a, a, z1), (-a, a, z1),
         (-b, -b, z1), (b, -b, z1), (b, b, z1), (-b, b, z1),
         (-b, -b, z0 + wall), (b, -b, z0 + wall), (b, b, z0 + wall), (-b, b, z0 + wall)]
    F = [[3, 2, 1, 0], [12, 13, 14, 15]]  # outer bottom (-z), inner bottom (+z)
    for i in range(4):
        j = (i + 1) % 4
        F.append([i, j, 4 + j, 4 + i])            # outer sides
        F.append([4 + i, 4 + j, 8 + j, 8 + i])    # top rim (+z) - wait orientation
        F.append([8 + i, 8 + j, 12 + j, 12 + i])  # inner sides (+z? check)
    return V, F


class GeometryIntentTests(unittest.TestCase):
    def test_open_cube_boundary_and_symmetry(self):
        v, f = open_cube()
        s = gi.analyze_structure(v, f)
        self.assertFalse(s["topology"]["closed"])
        self.assertEqual(s["boundary_loop_count"], 1)
        loop = s["boundary_loops"][0]
        self.assertEqual(loop["edges"], 4)
        self.assertTrue(loop["closed"])
        self.assertEqual(loop["center"], [0.0, 0.0, 1.0])
        self.assertEqual(loop["size"], [1.0, 1.0, 0.0])
        self.assertTrue(s["symmetric_x"])
        self.assertTrue(s["symmetric_y"])
        self.assertIn("open_surface", s["structure_tags"])

    def test_symmetry_breaks_after_vertex_move(self):
        v, f = open_cube()
        v2 = [list(p) for p in v]
        v2[2][0] += 0.3
        s = gi.analyze_structure([tuple(p) for p in v2], f)
        self.assertFalse(s["symmetric_x"])
        self.assertFalse(s["symmetric_y"])

    def test_thin_shell_vs_solid(self):
        # Open cube is a single layer: inward ray immediately exits the domain,
        # so it must not be classified as a hollow shell.
        v, f = open_cube()
        s = gi.analyze_structure(v, f)
        self.assertFalse(s["shell"]["is_thin_shell"])
        # Closed hollow box with 0.02 walls: inward rays hit the opposite layer.
        V, F = hollow_box(0.02)
        s2 = gi.analyze_structure(V, F)
        self.assertTrue(s2["topology"]["closed"], s2["topology"])
        self.assertTrue(s2["shell"]["is_thin_shell"], s2["shell"])
        self.assertAlmostEqual(s2["shell"]["median_m"], 0.02, places=2)

    def test_contract_checks(self):
        v, f = open_cube()
        ev = gi.analyze_structure(v, f)
        self.assertEqual(gi.check_structure(ev, {"topology": {"closed": False},
                                                 "boundary_loop_count": 1,
                                                 "boundary_loop_edges": [4]}), [])
        probs = gi.check_structure(ev, {"require_closed": True, "boundary_loop_count": 2})
        self.assertEqual(len(probs), 2)


if __name__ == "__main__":
    unittest.main()
