# test-suite: unit order=67
"""Unit tests for ``scripts/loop_probe.py`` (the shared geometry probes).

Pure standard library on synthetic meshes — no Blender, no numpy. Covers the
five probe kinds the judgment cards point at:

* boundary-loop signatures (edge count, X/Y/Z span, center, match count, no
  unexplained loops);
* connected components (unwelded mirror halves);
* seam density (vertices inside a thin band around the mirror plane);
* waist ratio (narrowest slice in a height band divided by the hem width);
* shell thickness (median doubled distance from reference surface to final shell).

Plus the evaluator contract: checks run independently, the failure message names
only the broken signals, and a probe without checks is never ok.
"""
import copy
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import loop_probe as lp  # noqa: E402


def ring_mesh(side=4):
    """Square grid of cells with the center cell removed: one 4-edge hole, one 4*side-edge rim."""
    points = [[float(i), float(j), 0.0] for j in range(side) for i in range(side)]
    tris = []

    def vid(i, j):
        return j * side + i

    mid = (side - 1) // 2
    for cy in range(side - 1):
        for cx in range(side - 1):
            if cx == mid and cy == mid:
                continue
            a, b, c, d = vid(cx, cy), vid(cx + 1, cy), vid(cx + 1, cy + 1), vid(cx, cy + 1)
            tris += [[a, b, c, 0], [a, c, d, 0]]
    return points, tris


def entry(key, name="衣身", loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0)):
    return [key, list(loc), list(rot), list(scale), name]


class GeometryTests(unittest.TestCase):
    def test_snapshot_index_after_chapter(self):
        lesson = {"chapters": [{"steps": [{}] * 9}, {"steps": [{}] * 7}, {"steps": [{}] * 17},
                               {"steps": [{}] * 11}, {"steps": [{}] * 4}, {"steps": [{}]}]}
        self.assertEqual([lp.snapshot_index_after_chapter(lesson, c) for c in range(1, 7)],
                         [9, 16, 33, 44, 48, 49])
        for bad in (0, 7, True, "4"):
            with self.assertRaises(ValueError):
                lp.snapshot_index_after_chapter(lesson, bad)

    def test_world_points_apply_scale_rotation_and_location(self):
        wire = {"k": [[[1.0, 0.0, 0.0]], [], []]}
        points = lp.world_points(entry("k", loc=(1.0, 2.0, 3.0), rot=(0.0, 0.0, math.pi / 2),
                                       scale=(2.0, 2.0, 2.0)), wire)
        self.assertAlmostEqual(points[0][0], 1.0)
        self.assertAlmostEqual(points[0][1], 4.0)
        self.assertAlmostEqual(points[0][2], 3.0)
        self.assertEqual(lp.world_points(entry("k", name="x"), wire), [[1.0, 0.0, 0.0]])

    def test_boundary_loops_find_inner_hole_and_outer_rim(self):
        points, tris = ring_mesh(4)
        loops = lp.boundary_loops(points, tris)
        self.assertEqual([loop["edges"] for loop in loops], [4, 12])
        hole, rim = loops
        self.assertEqual((hole["verts"], round(hole["span"]["X"], 6), round(hole["span"]["Y"], 6)), (4, 1.0, 1.0))
        self.assertEqual((rim["verts"], round(rim["span"]["X"], 6), round(rim["span"]["Y"], 6)), (12, 3.0, 3.0))
        self.assertEqual((hole["center"]["X"], hole["center"]["Y"]), (1.5, 1.5))

    def test_boundary_loops_spans_are_world_axes(self):
        points, tris = ring_mesh(4)
        # Flat in Z, stretched Y by 2 and shifted: spans follow the points, not the index.
        moved = [[p[0], p[1] * 2.0, 5.0] for p in points]
        loops = lp.boundary_loops(moved, tris)
        self.assertEqual([loop["edges"] for loop in loops], [4, 12])
        self.assertEqual([round(loop["span"]["Z"], 6) for loop in loops], [0.0, 0.0])
        self.assertEqual((round(loops[1]["span"]["X"], 6), round(loops[1]["span"]["Y"], 6)), (3.0, 6.0))
        self.assertAlmostEqual(loops[0]["center"]["Z"], 5.0)

    def test_boundary_loops_report_oriented_normals(self):
        points, tris = ring_mesh(4)
        hole, rim = lp.boundary_loops(points, tris)
        self.assertAlmostEqual(hole["normal"]["Z"], -1.0, places=6)
        self.assertAlmostEqual(rim["normal"]["Z"], 1.0, places=6)
        self.assertEqual(len(hole["ring"]), 4)
        # Reversing every triangle flips the winding -> every oriented normal flips.
        flipped = [[t[0], t[2], t[1], t[3]] for t in tris]
        hole2, rim2 = lp.boundary_loops(points, flipped)
        self.assertAlmostEqual(hole2["normal"]["Z"], 1.0, places=6)
        self.assertAlmostEqual(rim2["normal"]["Z"], -1.0, places=6)

    def test_loop_twist_measures_in_plane_principal_axis(self):
        points, tris = ring_mesh(4)
        stretched = [[p[0], p[1] * 2.0, 0.0] for p in points]   # elongated along Y
        hole, _rim = lp.boundary_loops(stretched, tris)
        self.assertAlmostEqual(lp.loop_twist(hole, "Y"), 0.0, places=3)
        c, s = math.cos(math.radians(30)), math.sin(math.radians(30))
        rotated = [[p[0] * c - p[1] * s, p[0] * s + p[1] * c, 0.0] for p in stretched]
        hole2, _rim = lp.boundary_loops(rotated, tris)
        self.assertAlmostEqual(abs(lp.loop_twist(hole2, "Y")), 30.0, places=3)
        self.assertAlmostEqual(lp._angle_diff(lp.loop_twist(hole2, "Y"), -30.0), 0.0, places=3)
        self.assertAlmostEqual(lp._angle_diff(lp.loop_twist(hole2, "Y"), 150.0), 0.0, places=3)
        # Isotropic square has no defined principal axis; reference parallel to normal is rejected.
        square, _ = lp.boundary_loops(points, tris)
        with self.assertRaises(ValueError):
            lp.loop_twist(square, "Y")
        with self.assertRaises(ValueError):
            lp.loop_twist(hole, "Z")
        with self.assertRaises(ValueError):
            lp.loop_twist(hole, "W")

    def test_boundary_loops_reject_pinched_boundary(self):
        with self.assertRaises(ValueError):
            lp.boundary_loops([[0, 0, 0], [1, 0, 0], [0, 1, 0], [-1, 0, 0], [0, -1, 0]],
                              [[0, 1, 2, 0], [0, 3, 4, 1]])

    def test_connected_components(self):
        self.assertEqual(lp.connected_components([[0, 1, 2, 0]]), 1)
        self.assertEqual(lp.connected_components([[0, 1, 2, 0], [1, 2, 3, 0]]), 1)
        self.assertEqual(lp.connected_components([[0, 1, 2, 0], [10, 11, 12, 0]]), 2)
        self.assertEqual(lp.connected_components([]), 0)

    def test_seam_count_band_is_inclusive(self):
        pts = [[0.0, 0, 0], [0.004, 1, 0], [-0.004, 2, 0], [0.0041, 3, 0], [-0.10, 4, 0]]
        self.assertEqual(lp.seam_count(pts, {"axis": "X", "band": 0.004}), 3)
        self.assertEqual(lp.seam_count(pts, {"axis": "Y", "band": 0.5}), 1)     # only Y = 0
        self.assertEqual(lp.seam_count(pts, {"axis": "Y", "band": 1.5}), 2)     # Y = 0, 1
        self.assertEqual(lp.seam_count(pts, {"axis": "Z", "band": 0.0}), 5)

    def test_measure_thickness_recovers_shell_gap(self):
        pre = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [1.0, 1.0, 0.0]]
        for t in (0.001, 0.003, 0.008):
            post = [[p[0] + sx * t / 2, p[1], p[2]] for p in pre for sx in (1, -1)]
            measured = lp.measure_thickness(pre, post)
            self.assertEqual(measured["count"], 4)
            self.assertAlmostEqual(measured["median"], t, places=6)
            self.assertAlmostEqual(measured["p10"], t, places=6)
            self.assertAlmostEqual(measured["p90"], t, places=6)

    def test_measure_thickness_reports_missing_samples(self):
        self.assertEqual(lp.measure_thickness([], [[0, 0, 0]]), {"count": 0, "median": 0.0, "p10": 0.0, "p90": 0.0})
        self.assertEqual(lp.measure_thickness([[0, 0, 0]], []), {"count": 0, "median": 0.0, "p10": 0.0, "p90": 0.0})
        far = lp.measure_thickness([[0.0, 0.0, 0.0]], [[5.0, 0.0, 0.0]])
        self.assertEqual(far["count"], 0)  # outside the neighbour cells: no bogus match

    def waist_points(self):
        pts = []
        for i in range(30):                       # hem at z = 0: X in [-0.5, 0.5] -> hem span 1.0
            pts.append([-0.5 + i / 29.0, 0.0, 0.0])
        for i in range(25):                       # band slice z = 0.20: width 0.80
            pts.append([-0.40 + 0.8 * i / 24.0, 0.0, 0.20])
        for i in range(25):                       # band slice z = 0.30: width 0.90
            pts.append([-0.45 + 0.9 * i / 24.0, 0.0, 0.30])
        return pts

    def test_waist_ratio_picks_narrowest_dense_slice_over_hem(self):
        spec = {"across": "Z", "band": [0.15, 0.35], "hem_below": 0.06, "along": "X"}
        self.assertAlmostEqual(lp.waist_ratio(self.waist_points(), spec), 0.80, places=6)

    def test_waist_ratio_rejects_empty_inputs(self):
        spec = {"across": "Z", "band": [0.15, 0.35], "hem_below": 0.06, "along": "X"}
        with self.assertRaises(ValueError):
            lp.waist_ratio([[0.0, 0.0, 0.5]], spec)          # no hem
        with self.assertRaises(ValueError):
            lp.waist_ratio([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]], spec)   # zero hem span
        with self.assertRaises(ValueError):
            lp.waist_ratio([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.2, 0.0, 0.20]], spec)  # no dense slice


class EvaluatorTests(unittest.TestCase):
    def inputs(self):
        points, tris = ring_mesh(4)
        lesson = {"chapters": [{"steps": [{}]}, {"steps": [{}, {}]}]}
        wire = {"k": [points, [], tris]}
        snaps = [[], [], [], [entry("k")]]
        return wire, snaps, lesson

    def base_probe(self):
        return {"after_chapter": 2, "object": "衣身",
                "loops": [
                    {"name": "内孔", "edges": 4, "count": 1,
                     "span": {"X": 1.0, "Y": 1.0, "Z": 0.0}, "center": {"X": 1.5, "Y": 1.5}, "tol": 0.01},
                    {"name": "外沿", "edges": 12, "count": 1,
                     "span": {"X": 3.0, "Y": 3.0}, "tol": 0.01},
                ]}

    def test_loops_probe_accepts_matching_signature(self):
        wire, snaps, lesson = self.inputs()
        result = lp.evaluate_probe(wire, snaps, lesson, self.base_probe())
        self.assertTrue(result["ok"], result["message"])
        self.assertEqual([c["kind"] for c in result["checks"]], ["loops"])
        self.assertIn("内孔: 1x4-edge OK", result["message"])
        self.assertIn("外沿: 1x12-edge OK", result["message"])

    def test_loops_probe_rejects_wrong_edges_span_center_count(self):
        wire, snaps, lesson = self.inputs()
        for mutate in (
            lambda p: p["loops"][0].update(edges=6),                  # wrong edge count
            lambda p: p["loops"][0]["span"].update(X=2.0),            # wrong span
            lambda p: p["loops"][0]["center"].update(X=0.0),          # right span, wrong place
            lambda p: p["loops"][1].update(count=2),                  # needs two rims, has one
        ):
            probe = self.base_probe()
            mutate(probe)
            result = lp.evaluate_probe(wire, snaps, lesson, probe)
            self.assertFalse(result["ok"], probe)
            self.assertIn("found", result["message"])

    def test_loops_probe_rejects_unexplained_leftover_loops(self):
        wire, snaps, lesson = self.inputs()
        probe = self.base_probe()
        probe["loops"] = probe["loops"][:1]        # only claim the hole; the rim is unexplained
        result = lp.evaluate_probe(wire, snaps, lesson, probe)
        self.assertFalse(result["ok"])
        self.assertIn("unexplained boundary loops: [12]", result["message"])

    def test_loops_probe_checks_oriented_normal(self):
        wire, snaps, lesson = self.inputs()
        probe = self.base_probe()
        probe["loops"][0]["normal"] = {"X": 0.0, "Y": 0.0, "Z": -1.0, "tol": 0.01}
        probe["loops"][1]["normal"] = {"Z": 1.0, "tol": 0.01}
        result = lp.evaluate_probe(wire, snaps, lesson, probe)
        self.assertTrue(result["ok"], result["message"])
        self.assertIn("normal (+0.000,+0.000,-1.000)", result["message"])
        # Same edges, span, center: only the winding / facing is reversed.
        for mutate in (
            lambda p: p["loops"][0]["normal"].update(Z=1.0),
            lambda p: p["loops"][1]["normal"].update(Z=-1.0),
            lambda p: p["loops"][0]["normal"].update(tol=-0.1),
            lambda p: p["loops"][0]["normal"].update(Z=float("nan")),
        ):
            bad = copy.deepcopy(probe)
            mutate(bad)
            result = lp.evaluate_probe(wire, snaps, lesson, bad)
            self.assertFalse(result["ok"], bad)
            self.assertIn("normal", result["message"])
            self.assertIn("rejected", result["message"])

    def test_loops_probe_checks_in_plane_twist(self):
        points, tris = ring_mesh(4)
        stretched = [[p[0], p[1] * 2.0, 0.0] for p in points]
        wire = {"k": [stretched, [], tris]}
        lesson = {"chapters": [{"steps": [{}]}, {"steps": [{}, {}]}]}
        snaps = [[], [], [], [entry("k")]]
        sig_hole = {"name": "内孔", "edges": 4, "count": 1, "span": {"X": 1.0, "Y": 2.0, "Z": 0.0},
                    "tol": 0.01, "twist": {"ref": "Y", "deg": 0.0, "tol": 5.0}}
        sig_rim = {"name": "外沿", "edges": 12, "count": 1, "span": {"X": 3.0, "Y": 6.0, "Z": 0.0}, "tol": 0.01}
        probe = {"after_chapter": 2, "object": "衣身", "loops": [sig_hole, sig_rim]}
        result = lp.evaluate_probe(wire, snaps, lesson, probe)
        self.assertTrue(result["ok"], result["message"])
        self.assertIn("twist 0.0 deg", result["message"])
        # Same mesh, same span: a 90-degree twisted expectation is rejected.
        twisted = copy.deepcopy(probe)
        twisted["loops"][0]["twist"]["deg"] = 90.0
        result = lp.evaluate_probe(wire, snaps, lesson, twisted)
        self.assertFalse(result["ok"])
        self.assertIn("in-plane twist 0.0 deg (expected 90.0", result["message"])
        self.assertIn("rejected", result["message"])
        # Modulo 180: -90 and +90 are the same principal axis; 180 is not accepted as a tolerance hole.
        same = copy.deepcopy(probe)
        same["loops"][0]["twist"]["deg"] = -90.0
        self.assertFalse(lp.evaluate_probe(wire, snaps, lesson, same)["ok"])
        # Reference parallel to the normal fails closed inside the loops check.
        bad_ref = copy.deepcopy(probe)
        bad_ref["loops"][0]["twist"]["ref"] = "Z"
        result = lp.evaluate_probe(wire, snaps, lesson, bad_ref)
        self.assertFalse(result["ok"])
        self.assertIn("twist unavailable", result["message"])

    def test_loops_probe_cannot_claim_one_loop_twice(self):
        wire, snaps, lesson = self.inputs()
        probe = self.base_probe()
        # Two signatures both fitting the only 4-edge hole: the second finds 0 after the first claims it.
        probe["loops"] = [probe["loops"][0], copy.deepcopy(probe["loops"][0]), probe["loops"][1]]
        result = lp.evaluate_probe(wire, snaps, lesson, probe)
        self.assertFalse(result["ok"])
        self.assertIn("found 0", result["message"])

    def test_probe_runs_independently_and_reports_all_failing_checks(self):
        wire, snaps, lesson = self.inputs()
        probe = self.base_probe()
        probe.update({"components": 2, "seam": {"axis": "X", "band": 0.5, "min": 10, "max": 20}})
        result = lp.evaluate_probe(wire, snaps, lesson, probe)
        self.assertFalse(result["ok"])
        self.assertEqual([c["kind"] for c in result["checks"]], ["components", "seam", "loops"])
        self.assertEqual([c["ok"] for c in result["checks"]], [False, False, True])
        self.assertIn("connected components 1 (expected 2)", result["message"])
        self.assertIn("expected 10..20", result["message"])
        self.assertNotIn("内孔", result["message"])   # passing checks stay out of the failure message

    def test_components_and_seam_pass_on_single_welded_layer(self):
        wire, snaps, lesson = self.inputs()
        probe = {"after_chapter": 2, "object": "衣身", "components": 1,
                 "seam": {"axis": "Y", "band": 0.01, "min": 4, "max": 4}}
        result = lp.evaluate_probe(wire, snaps, lesson, probe)
        self.assertTrue(result["ok"], result["message"])
        # Grid row y = 0 has 4 vertices.
        self.assertIn("vertices in |Y|<=0.01 band: 4 (expected 4..4)", result["message"])

    def test_probe_without_checks_is_never_ok(self):
        wire, snaps, lesson = self.inputs()
        result = lp.evaluate_probe(wire, snaps, lesson, {"after_chapter": 2, "object": "衣身"})
        self.assertFalse(result["ok"])

    def test_missing_object_or_wrong_snapshot(self):
        wire, snaps, lesson = self.inputs()
        probe = self.base_probe()
        probe["object"] = "袖子"
        result = lp.evaluate_probe(wire, snaps, lesson, probe)
        self.assertFalse(result["ok"])
        self.assertEqual(result["checks"][0]["kind"], "object")
        self.assertIn("missing at snapshot", result["message"])
        # After chapter 1 the snapshot is empty: proves the probe reads its chapter's snapshot.
        early = self.base_probe()
        early["after_chapter"] = 1
        result = lp.evaluate_probe(wire, snaps, lesson, early)
        self.assertFalse(result["ok"])
        self.assertIn("snapshot 1", result["message"])

    def test_waist_and_thickness_checks(self):
        lesson = {"chapters": [{"steps": [{}]}, {"steps": [{}]}]}
        pre = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [1.0, 1.0, 0.0]]
        post = [[p[0] + sx * 0.004, p[1], p[2]] for p in pre for sx in (1, -1)]
        wire = {"pre": [pre, [], []], "post": [post, [], []]}
        snaps = [[], [entry("pre")], [entry("post")]]
        probe = {"after_chapter": 2, "object": "衣身",
                 "thickness": {"reference_after_chapter": 1, "median": 0.008, "tol": 0.0005}}
        result = lp.evaluate_probe(wire, snaps, lesson, probe)
        self.assertTrue(result["ok"], result["message"])
        self.assertIn("samples 4", result["message"])
        thick = copy.deepcopy(probe)
        thick["thickness"]["median"] = 0.003
        result = lp.evaluate_probe(wire, snaps, lesson, thick)
        self.assertFalse(result["ok"])
        self.assertIn("median thickness 0.0080 m", result["message"])

        # waist: smallest dense slice 0.80 vs hem 1.0 -> 0.80
        pts = []
        for i in range(30):
            pts.append([-0.5 + i / 29.0, 0.0, 0.0])
        for i in range(25):
            pts.append([-0.40 + 0.8 * i / 24.0, 0.0, 0.20])
        wire2 = {"w": [pts, [], []]}
        snaps2 = [[], [entry("w")]]
        base = {"after_chapter": 1, "object": "衣身", "waist": {
            "across": "Z", "band": [0.15, 0.35], "hem_below": 0.06, "along": "X", "ratio": 0.80, "tol": 0.01}}
        result = lp.evaluate_probe(wire2, snaps2, {"chapters": [{"steps": [{}]}]}, base)
        self.assertTrue(result["ok"], result["message"])
        self.assertIn("waist ratio 0.8000", result["message"])
        bad = copy.deepcopy(base)
        bad["waist"]["ratio"] = 0.95
        result = lp.evaluate_probe(wire2, snaps2, {"chapters": [{"steps": [{}]}]}, bad)
        self.assertFalse(result["ok"])
        self.assertIn("expected 0.95 +/- 0.01", result["message"])
        # Degenerate points: the waist check fails gracefully instead of raising.
        result = lp.evaluate_probe({"w": [[[0.0, 0.0, 0.0]], [], []]}, snaps2,
                                   {"chapters": [{"steps": [{}]}]}, base)
        self.assertFalse(result["ok"])
        self.assertIn("waist ratio unavailable", result["message"])


def points_short(wire):
    """Same vertex list minus the last vertex, so triangle indices point out of range."""
    return wire["k"][0][:-1]


class ProbeTrustTests(unittest.TestCase):
    """Reverse tests: wrong thresholds, missing data and abnormal topology must never pass."""

    def inputs(self):
        points, tris = ring_mesh(4)
        lesson = {"chapters": [{"steps": [{}]}, {"steps": [{}, {}]}]}
        wire = {"k": [points, [], tris]}
        snaps = [[], [], [], [entry("k")]]
        return wire, snaps, lesson

    def good_probe(self):
        return {"after_chapter": 2, "object": "衣身",
                "loops": [
                    {"name": "孔", "edges": 4, "count": 1,
                     "span": {"X": 1.0, "Y": 1.0, "Z": 0.0}, "tol": 0.01},
                    {"name": "外沿", "edges": 12, "count": 1,
                     "span": {"X": 3.0, "Y": 3.0, "Z": 0.0}, "tol": 0.01}]}

    def test_wrong_or_degenerate_thresholds_do_not_pass(self):
        wire, snaps, lesson = self.inputs()
        probes = []
        for mutate in (
            lambda p: p["loops"][0]["span"].update(X=1.01),        # beyond tolerance
            lambda p: p["loops"][0].update(tol=0.0) or p["loops"][0]["span"].update(X=1.0000001),  # zero tolerance + off
            lambda p: p["loops"][0].update(tol=-1.0),             # negative tolerance
            lambda p: p["loops"][0].update(tol=float("inf")),     # infinite tolerance
            lambda p: p["loops"][0]["span"].update(X=float("nan")),
            lambda p: p["loops"][0]["span"].update(X=float("inf")),
            lambda p: p["loops"][0].update(tol=float("nan")),
            lambda p: p["loops"][0].update(normal={"Z": -1.0, "tol": -0.1}),      # negative normal tolerance
            lambda p: p["loops"][0].update(normal={"Z": -1.0, "tol": float("inf")}),
            lambda p: p["loops"][0].update(normal={"Z": float("nan"), "tol": 0.1}),
            lambda p: p["loops"][0].update(twist={"ref": "Z", "deg": 0.0, "tol": 5.0}),  # ref parallel to normal
            lambda p: p["loops"][0].update(twist={"ref": "Y", "deg": float("nan"), "tol": 5.0}),
            lambda p: p["loops"][0].update(twist={"ref": "Y", "deg": 0.0, "tol": float("inf")}),
        ):
            probe = self.good_probe()
            mutate(probe)
            probes.append(probe)
        for probe in probes:
            result = lp.evaluate_probe(wire, snaps, lesson, probe)
            self.assertFalse(result["ok"], probe)
        # Sanity: the unmodified probe does pass on the same mesh.
        self.assertTrue(lp.evaluate_probe(wire, snaps, lesson, self.good_probe())["ok"])

    def test_missing_snapshots_and_objects_fail_closed(self):
        wire, snaps, lesson = self.inputs()
        probe = self.good_probe()
        cases = [
            (wire, [], lesson),                                        # no snapshots at all
            (wire, [[], [], []], lesson),                              # snapshot index out of range
            (wire, [[], [], [], []], lesson),                          # object not present
            (wire, [[], [], [], [entry("other")]], lesson),            # wrong object name
            ({}, snaps, lesson),                                       # wire data missing
            ({"k": [[], [], wire["k"][2]]}, snaps, lesson),            # empty vertices
            ({"k": [points_short(wire), [], wire["k"][2]]}, snaps, lesson),   # triangles out of range
            (wire, [[], [], [], [["k", [0, 0, 0], [0, 0, 0], [1, 1, 1]]]], lesson),  # malformed entry
        ]
        for w, s, l in cases:
            result = lp.evaluate_probe(w, s, l, probe)
            self.assertFalse(result["ok"])
            self.assertTrue(result["message"], "a failure must say why")

    def test_non_finite_coordinates_fail_closed(self):
        points, tris = ring_mesh(4)
        bad = [[float("nan") if i == 0 and j == 0 else c for j, c in enumerate(p)] for i, p in enumerate(points)]
        wire = {"k": [bad, [], tris]}
        snaps = [[], [entry("k")]]
        result = lp.evaluate_probe(wire, snaps, {"chapters": [{"steps": [{}]}]}, self.good_probe() | {"after_chapter": 1})
        self.assertFalse(result["ok"])
        self.assertEqual(result["checks"][0]["kind"], "data")
        self.assertIn("non-finite", result["message"])

    def test_pinched_boundary_fails_loops_check_not_crash(self):
        # Two triangles sharing only vertex 0: boundary degree 4 at the pinch -> boundary_loops rejects.
        points = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [-1, 0, 0], [0, -1, 0]]
        tris = [[0, 1, 2, 0], [0, 3, 4, 1]]
        wire = {"k": [points, [], tris]}
        snaps = [[], [entry("k")]]
        probe = {"after_chapter": 1, "object": "衣身",
                 "loops": [{"name": "x", "edges": 4, "span": {"X": 2.0, "Y": 2.0}, "tol": 100.0}]}
        result = lp.evaluate_probe(wire, snaps, {"chapters": [{"steps": [{}]}]}, probe)
        self.assertFalse(result["ok"])
        self.assertEqual(result["checks"][0]["kind"], "loops")
        self.assertIn("boundary loops unavailable", result["message"])

    def test_empty_mesh_cannot_satisfy_loops_or_components(self):
        wire = {"k": [[], [], []]}
        snaps = [[], [entry("k")]]
        lesson = {"chapters": [{"steps": [{}]}]}
        for probe in (
            {"after_chapter": 1, "object": "衣身", "loops": [
                {"name": "环", "edges": 32, "span": {"X": 1.0}, "tol": 10.0}]},
            {"after_chapter": 1, "object": "衣身", "components": 1},
            {"after_chapter": 1, "object": "衣身", "waist": {
                "across": "Z", "band": [0.0, 1.0], "hem_below": 0.1, "along": "X", "ratio": 0.5, "tol": 10.0}},
        ):
            self.assertFalse(lp.evaluate_probe(wire, snaps, lesson, probe)["ok"])


if __name__ == "__main__":
    unittest.main()