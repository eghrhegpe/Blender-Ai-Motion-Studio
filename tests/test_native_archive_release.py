# test-suite: unit
"""Release wrapping controls use real FFmpeg movies; archive capture is isolated."""
import copy
import os
import functools
import http.server
import threading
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
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import prepare_native_archive_release as p
from scripts.attach_procedural_intro import attach
from tests.test_procedural_player import fixture, RangeFixtureHandler
from engine.procedural_contract import build_chapters, file_record
from PIL import Image


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def clip(path, kind, n):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", kind + ":size=160x90:rate=24"
                    if kind.startswith("color=") else kind + "=size=160x90:rate=24",
                    "-frames:v", str(n), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-threads", "1", str(path)], check=True)


class PathContract(unittest.TestCase):
    def test_relocation_only_changes_native_path_prefix(self):
        old = {"rows": [{"png": r"D:\runner\native\state-001.png", "hold": 4}]}
        new = {"rows": [{"png": "/tmp/new/native/state-001.png", "hold": 4}]}
        self.assertEqual(p.relocate_plan(old, new), new)
        altered = copy.deepcopy(old)
        altered["rows"][0]["hold"] = 5
        self.assertNotEqual(p.relocate_plan(altered, new), new)
        altered["rows"][0]["png"] = "/tmp/native/state-002.png"
        with self.assertRaisesRegex(ValueError, "relocation"):
            p.relocate_plan(altered, new)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class NativeArchiveRelease(unittest.TestCase):
    def test_real_sequence_and_same_duration_wrong_movie(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            intro, body, bad = (root / name for name in ("intro.mp4", "body.mp4", "bad.mp4"))
            clip(intro, "color=c=white", 72)
            clip(body, "color=c=red", 12)
            clip(bad, "color=c=blue", 12)
            good = attach(intro, body, root / "combined", fps=24, lead_frames=72,
                          geometry_frames=12, geometry_sha256=p.digest(body))
            p.verify_sequence(intro, body, root / "combined/lesson-intro.mp4", good, 12)
            forged = attach(intro, bad, root / "wrong", fps=24, lead_frames=72,
                            geometry_frames=12, geometry_sha256=p.digest(bad))
            forged["geometrySha256"] = p.digest(body)
            with self.assertRaisesRegex(ValueError, "decoded intro/body"):
                p.verify_sequence(intro, body, root / "wrong/lesson-intro.mp4", forged, 12)
            red, blue = (root / name for name in ("red.png", "blue.png"))
            Image.new("RGB", (160, 90), "red").save(red)
            Image.new("RGB", (160, 90), "blue").save(blue)
            p.verify_decoded(body, 12, {0: red, 6: red})
            with self.assertRaisesRegex(ValueError, "retained composites"):
                p.verify_decoded(body, 12, {0: blue})
            with self.assertRaisesRegex(ValueError, "frame clock"):
                p.verify_sequence(intro, body, root / "combined/lesson-intro.mp4", good, 13)

    def test_reject_shifted_pts_despite_identical_duration_rate_and_pixels(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, shifted = root / "source.mp4", root / "shifted.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "color=c=white:size=160x90:rate=24", "-frames:v", "12",
                            "-c:v", "libx264", "-bf", "0", "-pix_fmt", "yuv420p",
                            "-threads", "1", str(source)], check=True)
            # Stream-copy only: exactly one presentation timestamp changes;
            # image data, duration, average rate and frame count stay intact.
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(source),
                            "-map", "0:v:0", "-c", "copy", "-bsf:v",
                            r"setts=pts=if(eq(PTS\,512)\,768\,PTS):dts=DTS:duration=DURATION",
                            str(shifted)], check=True)
            self.assertEqual(p.probe(source), p.probe(shifted))
            self.assertEqual(p.hashes(source), p.hashes(shifted))
            p.verify_pts(source, 12)
            with self.assertRaisesRegex(ValueError, "frame PTS differs"):
                p.verify_pts(shifted, 12)

    def test_package_preserves_old_evidence_and_frozen_recheck(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source, media = fixture(root)
            cid = source.parent.name
            events = p.read(source.parent / "events.json")["events"]
            timeline = p.read(source.parent / "timeline.json")
            timeline.update(fps=24, frames=24, seconds=1.0)
            for shot, frame in zip(timeline["shots"], (0, 6, 12, 18)):
                shot["frame"] = frame
            write(source.parent / "timeline.json", timeline)
            media.unlink()
            clip(media, "color=c=red", 24)
            course = p.read(source)
            course["film"].update(fps=24, frames=24, seconds=1.0)
            course["chapters"] = build_chapters(events, timeline["shots"], 24, 200)
            for key, path in (("timeline", source.parent / "timeline.json"), ("film", media)):
                course["evidence"][key] = file_record(path, path.relative_to(root))
            write(source, course)
            write(source.parent / "catalog-entry.json", {"display": "Test"})
            original = root / "old"
            original.mkdir()
            shutil.copyfile(media, original / "lesson.mp4")
            (original / "index.html").write_text("old")
            (original / "completion-frame.webp").write_text("old poster")
            (original / "completion-frame.webp.json").write_text("old poster receipt")
            (original / "final.glb").write_bytes(b"example GLB")
            with zipfile.ZipFile(original / "final.arcd", "w") as z:
                z.write(original / "final.glb", "registration/model.glb")
            with zipfile.ZipFile(original / "source-evidence.zip", "w") as z:
                for item in source.parent.rglob("*"):
                    if item.is_file():
                        z.write(item, item.relative_to(root).as_posix())
            (original / "section-proof.png").write_bytes(b"old proof")
            old = dict(course=cid, version="V1", source=dict(kind="github-release", repo=p.REPO,
                       tag=f"course-{cid}-V1"), publication_kind="procedural", native_archive_in_release=True,
                       course_sha256=p.digest(source), viewer=dict(html="index.html", video="lesson.mp4",
                           poster="completion-frame.webp"), assets={q.name: p.meta(q) for q in original.iterdir()})
            preview = root / "preview"
            preview.mkdir()
            (preview / "intro-combined").mkdir()
            lead = preview / "lead.mp4"
            body = preview / "body.mp4"
            clip(lead, "color=c=white", 72)
            clip(body, "color=c=blue", 24)
            # Emulate the runner's lossless stream-copy payload and retained evidence.
            original_bind = attach(lead, body, preview / "merged", fps=24, lead_frames=72,
                                   geometry_frames=24, geometry_sha256=p.digest(body))
            merged = preview / "merged/lesson-intro.mp4"
            shutil.copyfile(preview / "merged/intro-binding.json", preview / "intro-combined/intro-binding.json")
            (preview / "hero-intro").mkdir()
            shutil.copyfile(lead, preview / "hero-intro/intro.mp4")
            evidence = {"hero-intro/intro.mp4", "intro-combined/intro-binding.json"}
            dest = root / "new"
            with patch.object(p.ri, "load_index", return_value={"artifacts": [old]}), \
                 patch.object(p, "verify_preview", return_value=(body, merged, original_bind, evidence)):
                result = p.prepare(old["source"]["tag"], "V2", original, preview, dest, root=root)
                self.assertEqual(set(result["viewer"]), {"html", "video", "geometry", "intro", "poster"})
                self.assertEqual(result["cover_provenance"]["frame"], 0)
                self.assertEqual(result["intro_frames"], 72)
                for name in ("final.arcd", "final.glb", "source-evidence.zip", "lesson.mp4", "section-proof.png"):
                    self.assertEqual(result["assets"][name], old["assets"][name])
                self.assertEqual(result, p.prepare(old["source"]["tag"], "V2", original, preview, dest, root=root, check=True))
                # Re-registration independently reads the public third cut, actual
                # standalone title and geometry body; it must not trust only the
                # producer's duration or the signed metadata.
                import migrate_artifact_releases as migration
                with patch.object(migration, "verify_public", return_value=7), \
                     patch.object(migration, "download", side_effect=lambda tag,name:(dest/name).read_bytes()), \
                     patch.object(migration.ri, "write_index") as register:
                    migration.register_existing(root,result)
                    register.assert_called_once()
                    # Exact byte proof remains the first guard even if a Release
                    # lists a new attachment with the same name.
                    binding_path=dest/"intro-binding.json"
                    original_data=binding_path.read_bytes()
                    binding_path.write_bytes(b"forged")
                    with self.assertRaisesRegex(ValueError,"public evidence digest mismatch"):
                        migration.register_existing(root,result)
                    binding_path.write_bytes(original_data)
                path = original / "source-evidence.zip"
                before = path.read_bytes()
                path.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "old registered asset mismatch"):
                    p.prepare(old["source"]["tag"], "V2", original, preview, dest, root=root, check=True)
                path.write_bytes(before)
                (original / "section-proof.png").unlink()
                with self.assertRaisesRegex(ValueError, "missing or unsafe"):
                    p.prepare(old["source"]["tag"], "V2", original, preview, dest, root=root, check=True)


@unittest.skipUnless(os.environ.get("BAMS_NATIVE_PACKAGE"), "requires actual native release package")
class NativeArchivePageQA(unittest.TestCase):
    def test_actual_three_cut_player(self):
        from playwright.sync_api import sync_playwright
        folder = Path(os.environ["BAMS_NATIVE_PACKAGE"]).resolve()
        timeline = p.read(folder / "timeline.json")
        shots = timeline["shots"]
        # Cover all normal apparel steps and representative checkpoints in a large course.
        sample = sorted({i * (len(shots)-1) // max(1,min(len(shots),32)-1)
                         for i in range(min(len(shots),32))})
        self.assertTrue(sample)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0),
            functools.partial(RangeFixtureHandler, directory=str(folder)))
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        cuts = (("原始成片", "lesson.mp4", 0), ("原生操作教学", "lesson-geometry.mp4", 0),
                ("完整教学（含片头）", "lesson-intro.mp4", 72))
        count = 0
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.environ.get("BAMS_CHROMIUM"),
                                             args=["--no-sandbox"])
                try:
                    for url in (f"http://127.0.0.1:{server.server_port}/index.html",
                                (folder/"index.html").as_uri()):
                        page = browser.new_page(viewport={"width":1280,"height":800})
                        errors = []
                        page.on("pageerror", lambda error: errors.append(str(error)))
                        page.goto(url)
                        page.wait_for_function("document.querySelector('#preview-image').naturalWidth > 0")
                        page.locator("#start-lesson").click()
                        page.wait_for_function("document.querySelector('#film').readyState >= 2")
                        page.locator("#film").evaluate("v=>v.pause()")
                        for label, asset, offset in cuts:
                            page.get_by_role("button",name=label,exact=True).click()
                            page.wait_for_function("(n)=>{const v=document.querySelector('#film');return v.src.endsWith(n)&&v.readyState>=2&&!v.seeking}",arg=asset)
                            page.locator("#film").evaluate("v=>v.pause()")
                            for index in sample:
                                shot = shots[index]
                                expected = (shot["frame"] + offset)/timeline["fps"]
                                page.locator("#step-number").fill(str(shot["step"] + 1))
                                page.locator("#lookup button").click()
                                page.wait_for_function("""(x)=>{const v=document.querySelector('#film');
                                  return !v.seeking&&Math.abs(v.currentTime-x[0])<0.03&&
                                    document.querySelector('#shot-counter').textContent.includes('帧 '+x[1])}""",
                                    arg=[expected,shot["frame"]])
                                self.assertEqual(page.locator(".code-row.active").get_attribute("id"),
                                                 f"source-line-{shot['line']}")
                                count +=1
                            for width in (390,1280):
                                page.set_viewport_size({"width":width,"height":800})
                                self.assertTrue(page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
                        self.assertFalse(errors,errors)
                        page.close()
                finally:
                    browser.close()
        finally:
            server.shutdown();server.server_close();thread.join(2)
        self.assertEqual(count,2*len(cuts)*len(sample))
        print(f"actual native player: {count} HTTP/file cut source-line and PTS jumps")


if __name__ == "__main__":
    unittest.main()
