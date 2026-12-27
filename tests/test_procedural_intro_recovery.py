# test-suite: unit
"""Verify historical intro recovery against actual decoded body frames."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import prepare_procedural_intro_recovery as pr
from scripts.attach_procedural_intro import attach


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "media tools required")
class HistoricalIntroRecoveryTest(unittest.TestCase):
    def test_rejects_changed_body_despite_new_self_consistent_container_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cid = "quarry-procedural"
            source = root / "courses" / cid / f"{cid}.json"
            source.parent.mkdir(parents=True)
            evidence = {}
            for role, name in (("script", "build.py"), ("events", "events.json"), ("timeline", "timeline.json")):
                f = source.parent / name
                f.write_text(role)
                evidence[role] = {"file": f.relative_to(root).as_posix()}
            course = {"kind": "procedural", "film": {"fps": 30, "frames": 30}, "evidence": evidence}
            source.write_text(json.dumps(course))
            fixture = root / "draft"
            fixture.mkdir()

            def clip(path, filter_, frames):
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", filter_,
                                "-frames:v", str(frames), "-c:v", "libx264", "-threads", "1",
                                "-pix_fmt", "yuv420p", str(path)], check=True)
            geom = fixture / "lesson-geometry.mp4"
            clip(geom, "testsrc2=size=80x80:rate=30", 30)
            lead = root / "lead.mp4"
            clip(lead, "color=c=white:size=80x80:rate=30", 90)
            other = root / "other.mp4"
            clip(other, "color=c=black:size=80x80:rate=30", 30)
            shutil.copyfile(geom, fixture / "lesson.mp4")
            old = {"course": cid, "source": {"tag": "course-quarry-procedural-V1"},
                   "course_sha256": pr.meta(source)["sha256"],
                   "assets": {n: pr.meta(fixture / n) for n in ("lesson.mp4", "lesson-geometry.mp4")}}
            for name in ("index.html", "poster.webp", "poster.webp.json"):
                (fixture / name).write_text("historical asset")

            def stage_body(body, dest):
                attach(lead, body, dest, fps=30, lead_frames=90, geometry_frames=30,
                       geometry_sha256=pr.meta(body)["sha256"])
                shutil.copyfile(dest / "lesson-intro.mp4", fixture / "lesson-intro.mp4")
                binding = json.loads((dest / "intro-binding.json").read_text())
                # Impersonate the genuine geometry despite the actual different decoded tail.
                binding["geometrySha256"] = old["assets"]["lesson-geometry.mp4"]["sha256"]
                pr.write_json(fixture / "intro-binding.json", binding)
                with zipfile.ZipFile(fixture / "source-evidence.zip", "w") as z:
                    for name in [source.relative_to(root).as_posix()] + [x["file"] for x in evidence.values()]:
                        z.write(root / name, name)
                    z.write(fixture / "intro-binding.json", "intro-binding.json")
                return {p.name: pr.meta(p)["sha256"] for p in fixture.iterdir()}

            with patch.object(pr, "load_bound", return_value={"course": course}):
                pin = stage_body(geom, root / "good")
                with patch.object(pr, "DRAFT_HASHES", pin):
                    _, _, proof = pr.verify_draft(fixture, old, root)
                    self.assertEqual(proof["geometryFramesIdentical"], 30)
                    (fixture / "index.html").write_text("bad")
                    with self.assertRaisesRegex(ValueError, "draft asset digest mismatch"):
                        pr.verify_draft(fixture, old, root)
                pin = stage_body(other, root / "bad")
                with patch.object(pr, "DRAFT_HASHES", pin):
                    with self.assertRaisesRegex(ValueError, "preserve every original geometry frame"):
                        pr.verify_draft(fixture, old, root)


if __name__ == "__main__":
    unittest.main()
