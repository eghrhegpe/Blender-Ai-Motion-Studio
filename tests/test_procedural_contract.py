# test-suite: unit
"""Full procedural event record vs. sparse film samples and immutable binding."""
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from procedural_contract import build_chapters, load_bound, validate_records  # noqa: E402


def fixture(count=2675):
    # First and last events may be unsampled. Repeated source lines are valid.
    script = "def build(nb):\n    nb.terrain()\n    nb.part()\n"
    events = [
        {"index": i, "name": "terrain" if i == 0 else f"part{i:04}", "line": 2 if i == 0 else 3,
         "parts": i + 1, "triangles": (i + 1) * 12}
        for i in range(count)
    ]
    shots = [
        {"shot": i, "frame": i * 2 + 1, "step": step,
         **{key: events[step][key] for key in ("name", "line", "parts", "triangles")}}
        for i, step in enumerate(range(0, count, 5))
    ]
    frames = len(shots) * 2 + 2
    return script, {"events": events, "parts": count, "triangles": count * 12}, {
        "shots": shots, "frames": frames, "fps": 20, "seconds": frames / 20,
    }


class ProceduralContractTests(unittest.TestCase):
    def test_all_events_including_unsampled_edges(self):
        script, payload, timeline = fixture()
        events, shots = validate_records(payload, timeline, script)
        chapters = build_chapters(events, shots, timeline["fps"], 200)
        self.assertEqual(len(events), 2675)
        self.assertEqual(len(shots), 535)
        self.assertEqual(sum(c["count"] for c in chapters), 2675)
        self.assertEqual(sum(c["shots"] for c in chapters), 535)
        self.assertEqual(chapters[0]["steps"][0], 0)
        self.assertEqual(chapters[-1]["steps"][1], 2674)
        self.assertEqual(chapters[-1]["partsTo"], 2675)
        self.assertEqual(sum(c["partsDelta"] for c in chapters), 2675)
        self.assertEqual(shots[-1]["step"], 2670)

    def test_unsampled_group_has_no_fabricated_time(self):
        script, payload, timeline = fixture(12)
        payload["events"][1]["name"] = "unsampled"
        events, shots = validate_records(payload, timeline, script)
        chapters = build_chapters(events, shots, timeline["fps"], 200)
        row = next(c for c in chapters if c["title"] == "unsampled")
        self.assertEqual(row["steps"], [1, 1])
        self.assertIsNone(row["at"])
        self.assertIsNone(row["firstFrame"])
        self.assertEqual(row["shots"], 0)

    def test_all_shot_fields_must_match(self):
        script, payload, timeline = fixture(12)
        for field, value in (("line", 2), ("parts", 10), ("triangles", 999), ("name", "fake"),
                             ("line", True), ("parts", 6.0)):
            with self.subTest(field=field, value=value):
                bad = copy.deepcopy(timeline)
                bad["shots"][1][field] = value
                with self.assertRaisesRegex(ValueError, f"shot 1 {field}"):
                    validate_records(payload, bad, script)

    def test_invalid_records(self):
        script, payload, timeline = fixture(12)
        mutations = [
            ("event gap", lambda p, t: p["events"][1].update(index=2)),
            ("source line", lambda p, t: p["events"][1].update(line=99)),
            ("nonfinite", lambda p, t: p["events"][1].update(observationMs=float("inf"))),
            ("wrong final total", lambda p, t: p.update(parts=99)),
            ("bad shot index", lambda p, t: t["shots"][1].update(shot=0)),
            ("missing event", lambda p, t: t["shots"][1].update(step=99)),
            ("frame overflow", lambda p, t: t["shots"][1].update(frame=t["frames"])),
            ("frame order", lambda p, t: t["shots"][1].update(frame=0)),
            ("bad seconds", lambda p, t: t.update(seconds=999)),
            ("bad duration", lambda p, t: t.update(seconds=float("nan"))),
        ]
        for name, mutate in mutations:
            with self.subTest(name=name):
                p, t = copy.deepcopy(payload), copy.deepcopy(timeline)
                mutate(p, t)
                with self.assertRaises(ValueError):
                    validate_records(p, t, script)
        with self.assertRaisesRegex(ValueError, "source.entry"):
            validate_records(payload, timeline, script, "missing")

    def test_repeated_step_nonuniform_frames(self):
        script, payload, timeline = fixture(12)
        repeated = copy.copy(timeline["shots"][1])
        repeated["frame"] += 1
        timeline["shots"].insert(2, repeated)
        for i, shot in enumerate(timeline["shots"]):
            shot["shot"] = i
        events, shots = validate_records(payload, timeline, script)
        self.assertEqual(sum(c["shots"] for c in build_chapters(events, shots, 20, 1)), len(shots))

    def test_cli_preserves_exact_files_and_rejects_corruption(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            for file in ("tools/import_build_film.py", "engine/procedural_contract.py"):
                (root / file).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / file, root / file)
            script, payload, timeline = fixture(12)
            originals = {"script.py": script.encode(), "film.json": json.dumps(payload, indent=2).encode(),
                         "timeline.json": json.dumps(timeline, indent=3).encode(),
                         # Fixture exercises byte integrity, not media decoding.
                         "video.mp4": b"synthetic media digest fixture"}
            for file, content in originals.items():
                (root / file).write_bytes(content)
            if shutil.which("ffprobe"):
                if not shutil.which("ffmpeg"):
                    self.skipTest("ffprobe present but ffmpeg unavailable for real media fixture")
                subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-y", "-f", "lavfi",
                                "-i", "color=size=64x64:rate=20", "-frames:v", str(timeline["frames"]),
                                "-an", "-c:v", "libx264", str(root / "video.mp4")], check=True)
                originals["video.mp4"] = (root / "video.mp4").read_bytes()
            command = [sys.executable, str(root / "tools/import_build_film.py"),
                       "--script", str(root / "script.py"), "--film-json", str(root / "film.json"),
                       "--timeline", str(root / "timeline.json"), "--mp4", str(root / "video.mp4"),
                       "--slug", "test-build", "--title", "Test"]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            course = root / "courses/test-build/test-build.json"
            report = load_bound(course, require_media=True)
            self.assertTrue(report["media_verified"])
            self.assertEqual(report["media_metrics_verified"], bool(shutil.which("ffprobe")))
            for file, source in (("events.json", "film.json"), ("timeline.json", "timeline.json"),
                                 ("test-build_build.py", "script.py")):
                self.assertEqual((course.parent / file).read_bytes(), originals[source])
            original_course = course.read_bytes()
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            broken = copy.deepcopy(timeline)
            broken["shots"][1]["triangles"] = 999
            (root / "timeline.json").write_text(json.dumps(broken))
            result = subprocess.run(command + ["--force"], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(course.read_bytes(), original_course)
            # Tamper with persisted event bytes, then restore them.
            event_path = course.parent / "events.json"
            event_path.write_bytes(originals["film.json"] + b" ")
            with self.assertRaisesRegex(ValueError, "events evidence"):
                load_bound(course)
            event_path.write_bytes(originals["film.json"])
            movie = report["media_path"]
            movie.write_bytes(b"other")
            with self.assertRaisesRegex(ValueError, "film evidence"):
                load_bound(course)
            movie.unlink()
            self.assertFalse(load_bound(course)["media_verified"])
            self.assertTrue(load_bound(course, media_path=root / "video.mp4", require_media=True)["media_verified"])
            with self.assertRaises(OSError):
                load_bound(course, require_media=True)
            # Actual video totals must match even when metadata/hash are internally consistent.
            if shutil.which("ffprobe"):
                wrong = copy.deepcopy(timeline)
                wrong["frames"] += 20
                wrong["seconds"] += 1
                (root / "timeline.json").write_text(json.dumps(wrong))
                result = subprocess.run(command + ["--force"], capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                # The existing output movie was deliberately removed above.
                self.assertIn("MP4 frame count", result.stderr)
                self.assertEqual(course.read_bytes(), original_course)
            # Metadata cannot omit unsampled steps or change real frame times.
            data = json.loads(original_course)
            data["chapters"][-1]["steps"][1] -= 1
            course.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "chapter"):
                load_bound(course)
