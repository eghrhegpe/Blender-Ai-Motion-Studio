# test-suite: unit geometry order=44
"""Reference-driven body metrics: OBJ loading, alignment, silhouette IoU, Chamfer."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import body_metrics as bm  # noqa: E402


def box(sx=1.0, sy=1.0, sz=1.0, offset=(0.0, 0.0, 0.0)):
    """Axis-aligned box as quads (to exercise fan triangulation) -> verts, tris."""
    ox, oy, oz = offset
    v = np.array([
        [ox, oy, oz], [ox + sx, oy, oz], [ox + sx, oy + sy, oz], [ox, oy + sy, oz],
        [ox, oy, oz + sz], [ox + sx, oy, oz + sz], [ox + sx, oy + sy, oz + sz], [ox, oy + sy, oz + sz],
    ], dtype=float)
    quads = [[0, 1, 2, 3], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
    tris = []
    for a, b, c, d in quads:
        tris += [[a, b, c], [a, c, d]]
    return v, np.array(tris, int)


def write_obj(path, verts, tris, quad_pairs=False):
    lines = [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in verts]
    if quad_pairs:
        # write each pair of triangles back as a quad to exercise polygon fan
        for i in range(0, len(tris), 2):
            lines.append("f " + " ".join(str(int(k) + 1) for k in tris[i]) + " "
                         + str(int(tris[i + 1][2]) + 1))
    else:
        for tri in tris:
            lines.append("f " + " ".join(str(int(k) + 1) for k in tri))
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


class BodyMetricsTest(unittest.TestCase):
    def test_obj_roundtrip_and_quad_fan(self):
        v, t = box()
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "cube.obj"
            write_obj(p, v, t, quad_pairs=True)
            lv, lt = bm.load_obj(p)
        self.assertEqual(len(lv), 8)
        self.assertEqual(len(lt), 12)
        self.assertEqual(lv.shape, (8, 3))

    def test_identical_mesh_is_perfect(self):
        v, t = box()
        out = bm.compare((v, t), (v, t), res=64, samples=64)
        self.assertAlmostEqual(out["silhouette_iou"]["mean"], 1.0, places=6)
        self.assertEqual(out["chamfer"]["symmetric_mean"], 0.0)
        self.assertEqual(out["chamfer"]["hausdorff"], 0.0)

    def test_bbox_alignment_makes_uniform_scale_invisible(self):
        v, t = box(1.0, 1.0, 2.0)
        big = (v * 3.0, t)
        out = bm.compare((v, t), big, align="bbox", res=64, samples=64)
        self.assertAlmostEqual(out["silhouette_iou"]["mean"], 1.0, places=6)
        self.assertLess(out["chamfer"]["symmetric_mean_per_mille"], 0.5)
        raw = bm.compare((v, t), big, align="none", res=64, samples=64)
        self.assertLess(raw["silhouette_iou"]["mean"], 0.8)

    def test_offset_box_scores_between_zero_and_one(self):
        ref = box(1.0, 1.0, 2.0)
        cand = box(1.0, 1.0, 2.0, offset=(0.5, 0.0, 0.0))
        # align="none": bbox alignment would recentre the shifted candidate and hide the shift
        out = bm.compare(ref, cand, align="none", res=96, samples=128)
        front = out["silhouette_iou"]["front"]
        left = out["silhouette_iou"]["left"]
        self.assertLess(front, 0.95)
        self.assertGreater(left, 0.999)
        self.assertGreater(out["chamfer"]["symmetric_mean"], 0.0)
        # a Y-shift is invisible from the front view but visible from the side
        cand_y = box(1.0, 1.0, 2.0, offset=(0.0, 0.5, 0.0))
        out_y = bm.compare(ref, cand_y, align="none", res=96, samples=128)
        self.assertGreater(out_y["silhouette_iou"]["front"], 0.999)
        self.assertLess(out_y["silhouette_iou"]["left"], 0.95)

    def test_wider_candidate_has_lower_front_iou_and_smaller_side_gap(self):
        ref = box(1.0, 1.0, 2.0)
        wide = box(1.4, 1.0, 2.0)
        out = bm.compare(ref, wide, align="bbox", res=96, samples=128)
        self.assertLess(out["silhouette_iou"]["front"], 0.95)
        self.assertGreater(out["silhouette_iou"]["left"], out["silhouette_iou"]["front"])
        self.assertGreater(out["chamfer"]["candidate_to_reference"]["mean"], 0.0)

    def test_overlay_images_written(self):
        ref = box()
        with tempfile.TemporaryDirectory() as td:
            out = bm.compare(ref, ref, res=48, samples=32, overlay_dir=td)
            files = sorted(p.name for p in Path(td).glob("*.png"))
            self.assertEqual(files, sorted(f"silhouette-{n}.png" for n in bm.VIEWS))
            with Image.open(Path(td) / "silhouette-front.png") as img:
                self.assertEqual(img.size, (48, 48))
            self.assertEqual(out["overlays"], td)

    def test_seed_is_deterministic(self):
        ref = box(1.0, 1.0, 2.0)
        cand = box(1.1, 0.9, 2.0)
        a = bm.compare(ref, cand, res=48, samples=96, seed=7)
        b = bm.compare(ref, cand, res=48, samples=96, seed=7)
        self.assertEqual(a, b)

    def test_z_bands_cover_height_and_partition_ref_samples(self):
        ref = box(1.0, 1.0, 2.0)
        out = bm.compare(ref, ref, res=48, samples=200, bands=4)
        zb = out["z_bands"]
        self.assertEqual(zb["count"], 4)
        rows = zb["rows"]
        self.assertEqual(len(rows), 4)
        self.assertAlmostEqual(rows[0]["z_min"], 0.0, places=6)
        self.assertAlmostEqual(rows[-1]["z_max"], 2.0, places=6)
        self.assertEqual(sum(r["ref_samples"] for r in rows), 200)
        for r in rows:
            self.assertEqual(r["ref_to_candidate_mean_per_mille"], 0.0)
            self.assertEqual(r["candidate_to_reference_mean_per_mille"], 0.0)

    def test_z_bands_expose_a_local_error_the_mean_hides(self):
        ref = box(1.0, 1.0, 2.0)
        vb, tb = box(1.0, 1.0, 1.0)
        vt, tt = box(1.5, 1.0, 1.0, offset=(-0.25, 0.0, 1.0))  # top half is 50% wider
        cand = (np.vstack([vb, vt]), np.vstack([tb, tt + len(vb)]))
        out = bm.compare(ref, cand, align="none", res=48, samples=400, bands=4, seed=3)
        rows = out["z_bands"]["rows"]
        bottom, top = rows[0], rows[-1]
        self.assertGreater(top["ref_to_candidate_mean_per_mille"],
                           3.0 * bottom["ref_to_candidate_mean_per_mille"])
        self.assertGreater(top["candidate_to_reference_mean_per_mille"],
                           3.0 * bottom["candidate_to_reference_mean_per_mille"])
        # the whole-body mean sits between the two bands' errors
        whole = out["chamfer"]["symmetric_mean_per_mille"]
        self.assertGreater(whole, bottom["candidate_to_reference_mean_per_mille"])
        self.assertLess(whole, top["candidate_to_reference_mean_per_mille"])

    def test_bands_zero_disables_breakdown(self):
        ref = box()
        out = bm.compare(ref, ref, res=32, samples=32, bands=0)
        self.assertNotIn("z_bands", out)

    def test_cli_rejects_negative_bands(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.obj"
            write_obj(p, *box())
            with self.assertRaises(SystemExit):
                bm.main([str(p), str(p), "--bands", "-1", "--quiet"])


if __name__ == "__main__":
    unittest.main()