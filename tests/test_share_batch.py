# test-suite: unit order=77
"""Fast synthetic-video checks for single-decode share batch encoding (no Blender)."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import share  # noqa: E402


def _stream_md5(path, stream):
    return subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(path), "-map", stream, "-f", "md5", "-"],
        text=True).strip()


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is required for share batch encoding tests")
class ShareBatchEncodingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.source = cls.root / "batch.json"
        cls.source.write_text("{}", encoding="utf8")
        out = cls.root / "output" / "batch"
        out.mkdir(parents=True)
        subprocess.run([
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=1440x810:rate=30:duration=1",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(out / "lesson.mp4"),
        ], check=True)
        steps = []
        for index in range(2):
            steps.append({
                "index": index, "chapter": 0, "title": f"步骤 {index + 1}", "op": "S",
                "keys": "S → X → 1.4 → Enter", "hints": ["缩放", "沿 X 轴", "目标比例", "确认"],
                "start": index * 15, "length": 15,
                "cues": [[0, 0, "缩放"], [5, 1, "沿 X 轴"], [10, 2, "目标比例"]],
            })
        meta = {"title": "批量验证", "chapters": ["形状"], "fps": 30, "steps": steps}
        (out / "lesson.meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf8")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_square_batch_matches_single_path_md5_and_decodes_once(self):
        video = self.root / "output" / "batch" / "lesson.mp4"
        meta = json.loads((self.root / "output" / "batch" / "lesson.meta.json").read_text(encoding="utf8"))
        original = share._stage_frames
        calls = []

        def counting(*args, **kwargs):
            calls.append((args[1], args[2]))
            return original(*args, **kwargs)

        with mock.patch.object(share, "_stage_frames", side_effect=counting):
            report = share.build_share(self.source, only="square")
        self.assertEqual(len(calls), 2, "one source decode per step; merged output must reuse frames")
        self.assertEqual([e["square_frames"] for e in report["steps"]], [15, 15])
        self.assertEqual(report["merged"]["square_frames"], 30)
        out = self.root / "output" / "batch"
        # Compare decoded audio/video with the old single-output calls (container bytes may differ).
        steps = meta["steps"]
        ref_dir = self.root / "ref-square"
        ref_dir.mkdir(exist_ok=True)
        fps = meta["fps"]
        refs = []
        for st in steps:
            path = ref_dir / f"step-{st['index'] + 1:02d}.mp4"
            share.encode_square(video, [(st, st["start"] / fps, st["length"] / fps)], path, len(steps), meta)
            refs.append(path)
        full_ref = ref_dir / "full.mp4"
        share.encode_square(video, [(st, st["start"] / fps, st["length"] / fps) for st in steps],
                            full_ref, len(steps), meta)
        for ref, entry in zip(refs, report["steps"]):
            got = out / "share" / entry["square"]
            for stream in ("0:v:0", "0:a:0?"):
                self.assertEqual(_stream_md5(ref, stream), _stream_md5(got, stream), (entry["square"], stream))
        merged = out / "share" / report["merged"]["square"]
        for stream in ("0:v:0", "0:a:0?"):
            self.assertEqual(_stream_md5(full_ref, stream), _stream_md5(merged, stream), ("merged", stream))

    def test_gif_batch_is_byte_identical_and_decodes_once(self):
        video = self.root / "output" / "batch" / "lesson.mp4"
        meta = json.loads((self.root / "output" / "batch" / "lesson.meta.json").read_text(encoding="utf8"))
        out = self.root / "output" / "batch"
        before = (out / "share").exists() and {p.name: p.read_bytes() for p in (out / "share").glob("*.gif")}
        original = share._stage_frames
        calls = []

        def counting(*args, **kwargs):
            calls.append(1)
            return original(*args, **kwargs)

        with mock.patch.object(share, "_stage_frames", side_effect=counting):
            report = share.build_share(self.source, only="gif")
        self.assertEqual(len(calls), 2)
        self.assertEqual([e["frames"] for e in report["steps"]], [6, 6])
        self.assertEqual(report["merged"]["frames"], 12)
        geo = share.compact_geometry()
        ref_dir = self.root / "ref-gif"
        ref_dir.mkdir(exist_ok=True)
        fps = meta["fps"]
        for st in meta["steps"]:
            g, w = ref_dir / f"step-{st['index'] + 1:02d}.gif", ref_dir / f"step-{st['index'] + 1:02d}.webp"
            share.encode_gif(video, [(st, st["start"] / fps, st["length"] / fps)],
                             share.GIF_WIDTH, geo, len(meta["steps"]), meta, g, w)
            self.assertEqual(g.read_bytes(), (out / "share" / f"step-{st['index'] + 1:02d}.gif").read_bytes())
            self.assertEqual(w.read_bytes(), (out / "share" / f"step-{st['index'] + 1:02d}.webp").read_bytes())
        fg, fw = ref_dir / "full.gif", ref_dir / "full.webp"
        share.encode_gif(video, [(st, st["start"] / fps, st["length"] / fps) for st in meta["steps"]],
                         share.GIF_WIDTH, geo, len(meta["steps"]), meta, fg, fw)
        self.assertEqual(fg.read_bytes(), (out / "share" / "full.gif").read_bytes())
        self.assertEqual(fw.read_bytes(), (out / "share" / "full.webp").read_bytes())


if __name__ == "__main__":
    unittest.main()
