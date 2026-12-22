"""Pure helpers for the closed-loop encoder overlap verification script."""
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import verify_encoder_overlap as verify


class VerifyEncoderOverlapTest(unittest.TestCase):
    def test_balanced_arm_sequence_crosses_order(self):
        self.assertEqual(verify.arm_sequence(4), ["sync", "overlap", "overlap", "sync"])
        self.assertEqual(verify.arm_sequence(6),
                         ["sync", "overlap", "overlap", "sync", "sync", "overlap"])
        self.assertEqual(verify.arm_sequence(1), ["sync"])

    def test_percentile_and_summary(self):
        values = [4, 1, 3, 2, 5]
        self.assertEqual(verify.percentile(values, 0), 1)
        self.assertEqual(verify.percentile(values, 1), 5)
        self.assertEqual(verify.percentile(values, 0.5), 3)
        self.assertAlmostEqual(verify.percentile([1, 2, 3, 4], 0.95), 3.85)
        summary = verify.summarize(values)
        self.assertEqual(summary["n"], 5)
        self.assertEqual(summary["p50"], 3.0)
        self.assertAlmostEqual(summary["p95"], 4.8)
        self.assertEqual(summary["span"], 4.0)
        self.assertIsNone(verify.summarize([]))

    def test_parse_stage_and_render_stats(self):
        log = (
            "[studio] render: start\n"
            "[studio] blender-export: done in 1.25s\n"
            "[render-stats] {\"frames\": 3, \"frame_s\": 0.5}\n"
            "[studio] render: done in 4.50s\n"
        )
        stages = verify.parse_stages(log)
        self.assertEqual(stages["blender-export"], {"seconds": 1.25, "status": "done"})
        self.assertEqual(stages["render"]["seconds"], 4.5)
        self.assertEqual(verify.parse_render_stats(log), {"frames": 3, "frame_s": 0.5})
        self.assertIsNone(verify.parse_render_stats("no stats"))

    def test_media_compare_flags_frame_and_audio_differences(self):
        base_summary = {
            "format_duration": "1.0", "streams": [{"codec_type": "video"}],
            "audio_decoded_sha256": "a" * 64, "has_audio": True, "file_sha256": "f" * 64,
        }
        base_arrays = {
            "video_frame_hashes": ["1", "2"], "video_frame_trace_sha256": "t1",
            "video_timestamps": ["0", "1"], "audio_timestamps": ["0"],
        }
        overlap_summary = dict(base_summary, file_sha256="e" * 64)
        overlap_arrays = dict(base_arrays, video_frame_hashes=["1", "3"],
                              video_timestamps=["0", "1"], audio_timestamps=["0"])
        result = verify.compare_media(base_summary, base_arrays, overlap_summary, overlap_arrays)
        self.assertFalse(result["video_frames_equal"])
        self.assertEqual(result["first_decoded_frame_difference"], 1)
        self.assertTrue(result["video_timestamps_equal"])
        self.assertTrue(result["audio_decoded_equal"])
        self.assertFalse(result["container_equal"])

    def test_timing_summary_and_markdown_shape(self):
        def record(arm, wall):
            return {
                "arm": arm, "wall_s": wall, "child_cpu_s": wall * 0.8,
                "stages": {"render": {"seconds": wall * 0.9, "status": "done"}},
                "render_stats": {"frame_s": wall * 0.7, "pipe_write_s": 0.1,
                                 "pipe_wait_s": 0.05 if arm == "overlap" else None},
            }
        records = [record("sync", 10.0), record("overlap", 9.0),
                   record("overlap", 9.4), record("sync", 10.6)]
        timing = verify.collect_timing_metrics(records)
        self.assertEqual(set(timing["metrics"]), {
            "wall_s", "child_cpu_s", "stage_render_s", "frame_s", "rgb_bytes_s",
            "pipe_write_s", "pipe_wait_s", "encoder_drain_s", "raw_hash_s"})
        self.assertEqual(timing["metrics"]["wall_s"]["sync"]["p50"], 10.3)
        self.assertEqual(timing["metrics"]["wall_s"]["overlap"]["p50"], 9.2)
        self.assertAlmostEqual(timing["wall_p50_gain_s"], 1.1)
        self.assertAlmostEqual(timing["sync_wall_p50_span_s"], 0.6)
        report = {
            "courses": [{
                "course": "cup", "correctness": {
                    "equivalent": True,
                    "checks": {"raw_rgb_frame_count": 10,
                               "lesson": {"video_frame_count": 10}}},
                "timing": timing,
            }],
            "all_equivalent": True,
        }
        text = verify.markdown_summary(report)
        self.assertIn("| cup | PASS | 10 | 10 | 10.30s | 9.20s | 1.10s | 0.60s | 是 |", text)

    def test_read_frame_hash_file_keeps_order(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.sha256"
            path.write_text("0 aa\n1 bb\n\n", encoding="utf-8")
            self.assertEqual(verify.read_frame_hashes(path), ["aa", "bb"])


if __name__ == "__main__":
    unittest.main()
