import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_anchors as audit  # noqa: E402
from arachne_visibility_proof import PrefixRaycast  # noqa: E402


FACES = np.array(
    [
        (0, 2, 1),
        (0, 3, 2),
        (4, 5, 6),
        (4, 6, 7),
        (0, 4, 7),
        (0, 7, 3),
        (1, 2, 6),
        (1, 6, 5),
        (0, 1, 5),
        (0, 5, 4),
        (3, 7, 6),
        (3, 6, 2),
    ],
    dtype=np.int64,
)


def box(low, high):
    x, y, z = low
    upper_x, upper_y, upper_z = high
    vertices = np.asarray(
        [
            [x, y, z],
            [upper_x, y, z],
            [upper_x, upper_y, z],
            [x, upper_y, z],
            [x, y, upper_z],
            [upper_x, y, upper_z],
            [upper_x, upper_y, upper_z],
            [x, upper_y, upper_z],
        ],
        dtype=np.float64,
    )
    return vertices, vertices[FACES]


def make_raycast(bounds):
    bounds = np.asarray(bounds, dtype=np.float64)
    parts = [box(*bound) for bound in bounds]
    return PrefixRaycast(
        [triangles for _, triangles in parts],
        [vertices for vertices, _ in parts],
        bounds,
    )


def camera():
    return {
        "projection": "perspective",
        "eye": [0.0, 0.0, 2.0],
        "target": [0.0, 0.0, 0.0],
        "up": [0.0, 1.0, 0.0],
        "fov": 40.0,
        "orthoHeight": 1.0,
    }


def safe_region(width=100, height=100):
    return [0.0, 0.0, float(width), float(height)]


def write_rgba(path, size, alpha=255):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", size, (12, 34, 56, alpha)).save(path)


def png_digest(path):
    return audit._png_header(path)[3]


class TestClassification(unittest.TestCase):
    _DEFAULT_ANCHOR = object()

    def setUp(self):
        self.camera = camera()
        self.raycast = make_raycast([[[-0.5, -0.5, 0.0], [0.5, 0.5, 0.1]]])

    def classify(self, step=1, cam=None, anchor=_DEFAULT_ANCHOR, alpha=255, raycast=None):
        return audit.classify_anchor(
            step,
            self.camera if cam is None else cam,
            [0.5, 0.5] if anchor is self._DEFAULT_ANCHOR else anchor,
            alpha,
            self.raycast if raycast is None else raycast,
            100,
            100,
            safe_region(),
        )

    def test_true_hit_and_margins(self):
        result = self.classify()
        self.assertEqual(result["category"], "hit")
        self.assertEqual(result["firstHitStep"], 1)
        self.assertEqual(result["alpha"], 255)
        self.assertTrue(result["margins"]["inside"])
        self.assertEqual(result["pixel"]["index"], [50, 50])

    def test_missing_and_invalid_anchor(self):
        self.assertEqual(self.classify(anchor=None)["category"], "missing-anchor")
        self.assertEqual(self.classify(anchor=[])["category"], "invalid-anchor")
        self.assertEqual(self.classify(anchor=[1.01, 0.5])["category"], "invalid-anchor")
        self.assertEqual(self.classify(anchor=[True, 0.5])["category"], "invalid-anchor")

    def test_invalid_camera_fails_before_anchor(self):
        bad = copy.deepcopy(self.camera)
        bad["target"] = bad["eye"]
        result = self.classify(cam=bad, anchor=None)
        self.assertEqual(result["category"], "invalid-camera")
        self.assertIn("coincide", result["reason"])

    def test_alpha_threshold_is_inclusive_at_250(self):
        transparent = self.classify(alpha=249)
        self.assertEqual(transparent["category"], "transparent-anchor")
        self.assertIsNone(transparent["firstHitStep"])
        opaque = self.classify(alpha=250)
        self.assertEqual(opaque["category"], "hit")
        self.assertEqual(opaque["firstHitStep"], 1)

    def test_wrong_target_uses_exact_prefix_first_hit(self):
        raycast = make_raycast(
            [
                [[-0.5, -0.5, 1.0], [0.5, 0.5, 1.1]],
                [[-0.5, -0.5, 0.0], [0.5, 0.5, 0.1]],
            ]
        )
        wrong = self.classify(step=2, raycast=raycast)
        self.assertEqual(wrong["category"], "wrong-target")
        self.assertEqual(wrong["firstHitStep"], 1)
        target = self.classify(step=1, raycast=raycast)
        self.assertEqual(target["category"], "hit")
        self.assertEqual(target["firstHitStep"], 1)

    def test_future_prefix_cannot_occlude_earlier_step(self):
        raycast = make_raycast(
            [
                [[-0.5, -0.5, 0.0], [0.5, 0.5, 0.1]],
                [[-0.5, -0.5, 0.5], [0.5, 0.5, 0.6]],
            ]
        )
        first = self.classify(step=1, raycast=raycast)
        second = self.classify(step=2, raycast=raycast)
        self.assertEqual((first["category"], first["firstHitStep"]), ("hit", 1))
        self.assertEqual((second["category"], second["firstHitStep"]), ("hit", 2))

    def test_anchor_index_is_floor_of_normalized_pixel(self):
        pixel = audit._anchor_pixel([0.1, 0.2], 10, 10)
        self.assertEqual(pixel["index"], [1, 2])
        self.assertEqual(pixel["center"], [0.5, 1.5])
        self.assertFalse(pixel["isHalfPixelCenter"])


class TestProbeFiles(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.probe = Path(self.temporary.name)
        self.full = self.probe / "frames/000007.png"
        self.native = self.probe / "frames/probe-native-000007.png"
        write_rgba(self.full, (2, 2), alpha=255)
        write_rgba(self.native, (2, 2), alpha=255)
        self.row = {
            "step": 42,
            "outputFrame": 6,
            "file": "frames/000007.png",
            "probeNativeFile": "frames/probe-native-000007.png",
            "sha256": png_digest(self.full),
            "nativeCaptureSha256": png_digest(self.native),
        }

    def tearDown(self):
        self.temporary.cleanup()

    def test_raw_rgba_is_bound_to_both_png_digests(self):
        record, metadata = audit._read_row_files(self.probe, self.row, 2, 2)
        self.assertIsNotNone(record)
        self.assertEqual(record["rgba"].shape, (2, 2, 4))
        self.assertEqual(metadata["nativeFile"], "frames/probe-native-000007.png")
        self.assertEqual(metadata["fullSha256"], self.row["sha256"])
        self.assertEqual(metadata["nativeSha256"], self.row["nativeCaptureSha256"])

    def test_missing_frame_is_a_negative(self):
        self.native.unlink()
        record, result = audit._read_row_files(self.probe, self.row, 2, 2)
        self.assertIsNone(record)
        self.assertEqual(result["category"], "missing-frame")

    def test_png_sha_tamper_is_a_negative(self):
        write_rgba(self.native, (2, 2), alpha=254)
        record, result = audit._read_row_files(self.probe, self.row, 2, 2)
        self.assertIsNone(record)
        self.assertEqual(result["category"], "missing-frame")
        self.assertIn("SHA-256", result["reason"])

    def test_png_dimension_tamper_is_a_negative(self):
        write_rgba(self.full, (3, 2), alpha=255)
        self.row["sha256"] = png_digest(self.full)
        record, result = audit._read_row_files(self.probe, self.row, 2, 2)
        self.assertIsNone(record)
        self.assertEqual(result["category"], "missing-frame")
        self.assertIn("dimensions", result["reason"])


class TestManifestBinding(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name)
        self.plan_path = self.base / "camera-plan.json"
        self.camera = camera()
        self.plan = {
            "sourceStart": 1,
            "sourceStepCount": 50,
            "frames": [
                {
                    "frame": 6,
                    "sourceStep": 42,
                    "camera": self.camera,
                    "screenAnchor": [0.5, 0.5],
                    "anchorMethod": audit.ANCHOR_METHOD,
                }
            ],
        }
        self.plan_path.write_text(json.dumps(self.plan), encoding="utf-8")
        self.digests = {"stepsSha256": "steps", "glbSha256": "glb"}
        self.source_data = {"steps": [{} for _ in range(50)]}
        self.source_proof = {"stepsSha256": "steps"}
        self.manifest = {
            "schema": "arachne-native-anchor-probe-v1",
            "renderer": "arachne-native-v8",
            "status": "passed",
            "source": self.digests,
            "totalSteps": 50,
            "totalParts": 50,
            "cameraPlanSHA256": audit.sha(self.plan_path),
            "cameraPlanStepsSHA256": "steps",
            "width": 1280,
            "height": 720,
            "range": {"start": 1, "end": 50},
            "probeFrames": [6],
            "frames": [
                {
                    "step": 42,
                    "outputFrame": 6,
                    "file": "frames/000007.png",
                    "probeNativeFile": "frames/probe-native-000007.png",
                    "actualCamera": copy.deepcopy(self.camera),
                    "screenAnchor": [0.5, 0.5],
                    "anchorMethod": audit.ANCHOR_METHOD,
                }
            ],
        }

    def tearDown(self):
        self.temporary.cleanup()

    def validate(self, manifest=None):
        return audit.validate_manifest_binding(
            self.manifest if manifest is None else manifest,
            self.plan,
            self.plan_path,
            self.source_data,
            self.source_proof,
            self.digests,
            50,
        )

    def test_zero_based_output_frame_binds_plus_one_png_names(self):
        self.assertEqual(self.validate(), ([6], 1280, 720))

    def test_wrong_plus_one_filename_is_a_negative(self):
        tampered = copy.deepcopy(self.manifest)
        tampered["frames"][0]["file"] = "frames/000006.png"
        with self.assertRaisesRegex(audit.AuditError, "file identity"):
            self.validate(tampered)

    def test_output_frame_tamper_is_a_negative(self):
        tampered = copy.deepcopy(self.manifest)
        tampered["frames"][0]["outputFrame"] = 5
        with self.assertRaisesRegex(audit.AuditError, "outputFrame mismatch"):
            self.validate(tampered)

    def test_plan_source_step_tamper_is_a_negative(self):
        self.plan["frames"][0]["sourceStep"] = 43
        self.plan_path.write_text(json.dumps(self.plan), encoding="utf-8")
        self.manifest["cameraPlanSHA256"] = audit.sha(self.plan_path)
        with self.assertRaisesRegex(audit.AuditError, "source step differs"):
            self.validate()

    def test_actual_camera_tamper_is_a_negative(self):
        tampered = copy.deepcopy(self.manifest)
        tampered["frames"][0]["actualCamera"]["eye"][0] = 0.01
        with self.assertRaisesRegex(audit.AuditError, "actualCamera.eye differs"):
            self.validate(tampered)

    def test_same_source_step_uses_output_frame_for_plan_identity(self):
        self.plan["frames"].append(
            {
                "frame": 7,
                "sourceStep": 42,
                "camera": self.camera,
            }
        )
        first = audit._plan_row(self.plan, 6)
        second = audit._plan_row(self.plan, 7)
        self.assertEqual((first["frame"], second["frame"]), (6, 7))
        self.assertEqual((first["sourceStep"], second["sourceStep"]), (42, 42))
        self.assertIsNot(first, second)

    def test_duplicate_plan_output_frame_fails_closed(self):
        self.plan["frames"].append(copy.deepcopy(self.plan["frames"][0]))
        with self.assertRaisesRegex(audit.AuditError, "not unique"):
            audit._plan_row(self.plan, 6)


class TestCrossView(unittest.TestCase):
    def setUp(self):
        self.camera = camera()
        bounds = [
            [[-0.5, -0.5, index * 0.01], [0.5, 0.5, index * 0.01 + 0.001]]
            for index in range(42)
        ]
        self.raycast = make_raycast(bounds)
        self.regions = {(6, 42): safe_region(2, 2)}

    def runtime(self, name, alpha):
        rgba = np.zeros((2, 2, 4), dtype=np.uint8)
        rgba[:, :, 3] = alpha
        row = {
            "outputFrame": 6,
            "step": 42,
            "selected": True,
            "category": "hit",
            "firstHitStep": 42,
            "screenAnchor": [0.5, 0.5],
            "anchorMethod": audit.ANCHOR_METHOD,
            "alpha": alpha,
            "actualCamera": self.camera,
        }
        return {
            "report": {
                "view": name,
                "dimensions": [2, 2],
                "rows": [row],
            },
            "raycast": self.raycast,
            "decoded": {(6, 42): rgba},
            "regions": self.regions,
        }

    def test_reprojection_reads_target_pixel_and_fresh_ray(self):
        source = self.runtime("source", 255)
        target = self.runtime("target", 255)
        result = audit._reproject_anchor(
            source["report"]["rows"][0], target, target["report"]["rows"][0]
        )
        self.assertEqual(result["category"], "hit")
        self.assertEqual(result["alpha"], 255)

        target["decoded"][(6, 42)][:, :, 3] = 0
        result = audit._reproject_anchor(
            source["report"]["rows"][0], target, target["report"]["rows"][0]
        )
        self.assertEqual(result["category"], "transparent-anchor")
        self.assertEqual(result["alpha"], 0)

    def test_reprojection_uses_target_raycast_not_source_claim(self):
        source = self.runtime("source", 255)
        target = self.runtime("target", 255)
        target["raycast"] = make_raycast(
            [[[-0.5, -0.5, 1.0], [0.5, 0.5, 1.1]]]
            + [[[-0.5, -0.5, 0.0], [0.5, 0.5, 0.1]]] * 41
        )
        result = audit._reproject_anchor(
            source["report"]["rows"][0], target, target["report"]["rows"][0]
        )
        self.assertEqual(result["category"], "wrong-target")
        self.assertEqual(result["firstHitStep"], 1)

    def test_cross_report_records_both_directions(self):
        report = audit.cross_view_report(
            [self.runtime("original", 255), self.runtime("side-0", 255)]
        )
        self.assertEqual(report["commonSteps"], [(6, 42)])
        self.assertEqual(report["reprojectionCounts"]["original->side-0"]["hit"], 1)
        self.assertEqual(report["reprojectionCounts"]["side-0->original"]["hit"], 1)
        self.assertTrue(report["diagnosticOnly"])
        self.assertFalse(report["nativeProof"])


class TestRuntimeCache(unittest.TestCase):
    def test_decoded_images_are_not_overwritten_by_loop_variable(self):
        with tempfile.TemporaryDirectory() as temporary:
            plan_path = Path(temporary) / "camera-plan.json"
            plan_path.write_text("{}", encoding="utf-8")
            cam = camera()
            frames = []
            for output_frame, source_step in ((6, 42), (7, 43)):
                frames.append(
                    {
                        "outputFrame": output_frame,
                        "step": source_step,
                        "actualCamera": cam,
                        "screenAnchor": [0.25 if output_frame == 6 else 0.75, 0.5],
                        "hud": {"nativePopupRegion": {"region": safe_region(2, 2)}},
                    }
                )
            manifest = {
                "range": {"start": 42, "end": 43},
                "frames": frames,
            }
            plan = {"frames": []}
            first = np.zeros((2, 2, 4), dtype=np.uint8)
            second = np.zeros((2, 2, 4), dtype=np.uint8)
            first[:, :, 0], first[:, :, 3] = 1, 255
            second[:, :, 0], second[:, :, 3] = 2, 255
            raycast = make_raycast(
                [[[1000.0, -0.5, 0.0], [1001.0, 0.5, 0.1]]] * 41
                + [
                    [[-100.0, -0.5, 0.0], [0.0, 0.5, 0.1]],
                    [[0.0, -0.5, 0.0], [100.0, 0.5, 0.1]],
                ]
            )

            def files(_probe, row, _width, _height):
                rgba = first if row["outputFrame"] == 6 else second
                metadata = {"step": row["step"], "rgba": True}
                return {"rgba": rgba, "metadata": metadata}, metadata

            with (
                patch.object(audit, "_source_bundle", return_value=({"steps": [None] * 43}, None, 43, None, None, None, None)),
                patch.object(audit, "load_json", side_effect=[plan, manifest]),
                patch.object(audit, "verify_teaching_plan", return_value=[]),
                patch.object(audit, "validate_manifest_binding", return_value=([6, 7], 2, 2)),
                patch.object(audit, "source_meshes", return_value=raycast),
                patch.object(audit, "_read_row_files", side_effect=files),
                patch.object(audit, "sha", return_value="plan"),
            ):
                runtime = audit._view_runtime("cache", Path(temporary), Path(temporary), plan_path, None)

        self.assertEqual(set(runtime["decoded"]), {(6, 42), (7, 43)})
        self.assertEqual(int(runtime["decoded"][(6, 42)][0, 0, 0]), 1)
        self.assertEqual(int(runtime["decoded"][(7, 43)][0, 0, 0]), 2)
        self.assertEqual(runtime["report"]["summary"]["hit"], 2)


NATIVE_ROOT = Path(
    os.environ.get(
        "N19_ANCHOR_NATIVE_ROOT",
        r"C:\Users\zhujieling11\AppData\Local\Temp\motion-studio-01a2b664-native",
    )
)
REAL_STEPS = [422, 425, 438, 458, 466, 475, 485, 493, 539, 541, 543]


@unittest.skipUnless(
    (NATIVE_ROOT / "anchor-iteration/original/frame-manifest.json").is_file(),
    "verified native original/side-0 sample is not present",
)
class TestVerifiedOriginalAndSide0(unittest.TestCase):
    def test_original_is_all_missing_and_side0_is_all_true_hits(self):
        sample = NATIVE_ROOT / "anchor-iteration"
        original_plan = ROOT / "build/arachne-proof-20261227-n19-255-544/camera-plan.json"
        original = audit._view_runtime(
            "original", sample / "input-s1", sample / "original", original_plan, REAL_STEPS
        )
        side = audit._view_runtime(
            "side-0", sample / "input-s3", sample / "side-0", None, REAL_STEPS
        )
        self.assertEqual(original["report"]["summary"]["missing-anchor"], 11)
        self.assertEqual(original["report"]["summary"]["hit"], 0)
        self.assertFalse(original["report"]["passed"])
        self.assertEqual(side["report"]["summary"]["hit"], 11)
        self.assertEqual(side["report"]["summary"]["wrong-target"], 0)
        self.assertEqual(side["report"]["summary"]["transparent-anchor"], 0)
        self.assertEqual({row["alpha"] for row in side["report"]["rows"]}, {255})
        self.assertEqual({row["firstHitStep"] for row in side["report"]["rows"]}, set(REAL_STEPS))
        self.assertTrue(all(row["margins"]["inside"] for row in side["report"]["rows"]))

        cross = audit.cross_view_report([original, side])
        self.assertEqual(len(cross["commonSteps"]), 11)
        self.assertEqual(cross["reprojectionCounts"]["original->side-0"]["missing-anchor"], 11)
        self.assertEqual(cross["reprojectionCounts"]["side-0->original"]["wrong-target"], 11)

    @unittest.skipUnless(os.environ.get("N19_AUDIT_SIDE_64") == "1", "64-step side audit not requested")
    def test_side1_and_side2_have_true_anchors(self):
        sample = NATIVE_ROOT / "anchor-iteration"
        for name in ("side-1", "side-2"):
            report = audit.audit_view(name, sample / "input-s3", sample / name)
            self.assertEqual(report["summary"]["selected"], 32)
            self.assertEqual(report["summary"]["hit"], 32)
            self.assertEqual(report["summary"]["wrong-target"], 0)
            self.assertEqual(report["summary"]["transparent-anchor"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
