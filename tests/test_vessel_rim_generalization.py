# test-suite: unit geometry order=35
"""C-path regression tests: threshold-free rim classification and adaptive volume."""
import unittest

from engine import vessel_geometry as vg
from engine import geometry_structure as gs
from tests.synthetic_vessels import make_cup, cup_axis


def _part(vertices, faces, mode="auto", mouth_dir=(0.0, 0.0, 1.0)):
    p = vg.classify_vessel(vertices, faces, mouth_dir=mouth_dir, mode=mode)
    info = vg.boundary_loop_info(vertices, faces, sorted(p["inner"]))
    return p, info


def _capped_volume(vertices, faces, inner):
    res = gs.cap_and_measure(vertices, [list(faces[i]) for i in sorted(inner)],
                             expected_loops=1, min_loop_edges=32,
                             force_positive=True)
    return res["volume_m3"], res["faces"]


class RimGeneralizationTests(unittest.TestCase):
    def test_straight_cup_all_modes_agree_exactly(self):
        V, F = make_cup("straight")
        band, _ = _part(V, F, "band")
        auto, info = _part(V, F, "auto")
        vis, _ = _part(V, F, "visibility")
        self.assertEqual((len(band["inner"]), len(band["rim"]), len(band["outer"])),
                         (96, 48, 96))
        self.assertEqual((len(auto["inner"]), len(auto["rim"]), len(auto["outer"])),
                         (96, 48, 96))
        self.assertEqual((len(vis["inner"]), len(vis["rim"]), len(vis["outer"])),
                         (96, 48, 96))
        self.assertEqual(info["loop_count"], 1)
        self.assertTrue(info["all_closed"])

    def test_tilted_cup_band_fails_auto_recovers_axis_and_volume(self):
        V, F = make_cup("tilted")
        band, _ = _part(V, F, "band")
        self.assertEqual(len(band["outer"]), 0)  # world-z band leaks outer into inner
        auto, info = _part(V, F, "auto")
        self.assertEqual(auto.get("fallback_from"), "band")
        self.assertEqual((len(auto["inner"]), len(auto["rim"]), len(auto["outer"])),
                         (96, 48, 96))
        self.assertEqual(info["loop_count"], 1)
        self.assertTrue(info["all_closed"])
        true_axis = cup_axis("tilted")
        dot = sum(a * b for a, b in zip(auto["axis"], true_axis))
        self.assertGreater(dot, 0.9999)
        v_tilt, _ = _capped_volume(V, F, auto["inner"])
        Vs, Fs = make_cup("straight")
        v_straight, _ = _capped_volume(Vs, Fs, _part(Vs, Fs, "auto")[0]["inner"])
        self.assertLess(abs(v_tilt - v_straight) / v_straight, 1e-6)

    def test_rolled_lip_classifies_and_volume_is_closed(self):
        V, F = make_cup("rolled")
        auto, info = _part(V, F, "auto")
        self.assertEqual((len(auto["inner"]), len(auto["rim"]), len(auto["outer"])),
                         (96, 96, 240))
        self.assertEqual(info["loop_count"], 1)
        self.assertTrue(info["all_closed"])
        vol, capped = _capped_volume(V, F, auto["inner"])
        self.assertGreater(vol, 0.55)
        self.assertLess(vol, 0.60)

    def test_wavy_nonsymmetric_rim_band_fails_auto_recovers(self):
        V, F = make_cup("wavy")
        band, band_info = _part(V, F, "band")
        self.assertEqual(len(band["outer"]), 0)
        self.assertGreater(band_info["loop_count"], 1)
        auto, info = _part(V, F, "auto")
        self.assertEqual(auto.get("fallback_from"), "band")
        self.assertEqual((len(auto["inner"]), len(auto["rim"]), len(auto["outer"])),
                         (96, 48, 96))
        self.assertEqual(auto.get("rim_promoted"), 24)
        self.assertEqual(info["loop_count"], 1)
        self.assertTrue(info["all_closed"])
        vol, _ = _capped_volume(V, F, auto["inner"])
        self.assertGreater(vol, 0.5)
        self.assertLess(vol, 0.6)
        wall = vg.wall_metrics(V, F, sorted(auto["inner"]), sorted(auto["outer"]))
        # Oval cross-section: wall thickness is 0.06*1.18 along x and
        # 0.06*0.82 along y; the minimum sits near 0.0492 m.
        self.assertGreater(wall["true_min"]["distance"], 0.045)
        self.assertLess(wall["true_min"]["distance"], 0.055)

    def test_visibility_works_with_world_axis_on_tilted_and_wavy(self):
        for kind in ("tilted", "wavy", "rolled"):
            V, F = make_cup(kind)
            p, info = _part(V, F, "visibility", mouth_dir=(0.0, 0.0, 1.0))
            self.assertIsNone(p["reason"])
            self.assertGreater(len(p["inner"]), 0)
            self.assertGreater(len(p["outer"]), 0)
            self.assertEqual(info["loop_count"], 1)
            self.assertTrue(info["all_closed"])

    def test_auto_partitions_have_no_inner_outer_edge_contact(self):
        for kind in ("straight", "tilted", "rolled", "wavy"):
            V, F = make_cup(kind)
            auto, _ = _part(V, F, "auto")
            edges = set()
            for fi in auto["inner"]:
                f = F[fi]
                for k in range(len(f)):
                    a, b = f[k], f[(k + 1) % len(f)]
                    edges.add((a, b) if a < b else (b, a))
            for fi in auto["outer"]:
                f = F[fi]
                for k in range(len(f)):
                    a, b = f[k], f[(k + 1) % len(f)]
                    self.assertNotIn((a, b) if a < b else (b, a), edges, kind)

    def test_adaptive_volume_converges_on_straight_cavity(self):
        V, F = make_cup("straight")
        auto, _ = _part(V, F, "auto")
        vol, capped = _capped_volume(V, F, auto["inner"])
        fixed = {}
        for n in (32, 64, 96, 192):
            gv, _cells = vg.grid_volume(V, capped, n)
            fixed[n] = abs(gv - vol) / vol
        self.assertGreater(fixed[32], fixed[64])
        self.assertGreater(fixed[64], fixed[192])
        self.assertLess(fixed[192], 0.002)
        ad = vg.adaptive_volume(V, capped)
        self.assertFalse(ad["budget_hit"])
        self.assertLess(ad["samples"], 20000)
        self.assertLess(abs(ad["volume_m3"] - vol) / vol, 0.002)
        self.assertGreater(ad["refined_cells"], 0)


if __name__ == "__main__":
    unittest.main()
