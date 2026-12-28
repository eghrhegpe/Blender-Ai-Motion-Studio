# test-suite: unit order=95
"""Procedural player contract and optional actual Chromium smoke tests.

Set BAMS_BROWSER_QA=1 to exercise HTTP playback and an unpacked file:// bundle.
The bundled tiny silent H.264 fixture is deliberately synthetic; generate it
with:
    ffmpeg -f lavfi -i testsrc2=size=32x32:rate=10:duration=4 -an -c:v libx264 \
      -pix_fmt yuv420p -threads 1 -movflags +faststart fixture.mp4
    # Store base64 output in procedural_player_fixture.MP4_BASE64.

The checked-in bytes let the Fast gate run without FFmpeg/FFprobe. Real FFprobe
metrics are still validated when available; browser QA decodes the same MP4.
Production rendering is verified independently by its source/film evidence.
"""
from __future__ import annotations

import base64
import functools
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from build_procedural_player import build_player, json_script, player_event  # noqa: E402
from engine.procedural_contract import build_chapters, file_record, load_bound  # noqa: E402
from scripts.attribution_display import (attribution_summary_text, render_attribution_summary,
                                         render_attribution_details)  # noqa: E402


from tests.procedural_player_fixture import MP4_BASE64  # noqa: E402

FIXTURE_SHA256 = "4df7da5d0ee41ec551ca1e822adda72b96fc2d5316c03e5e9f128d45a2144242"
PNG_FIXTURE = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO5m58sAAAAASUVORK5CYII=")


def fixture(root: Path):
    cid = "test-procedural"
    folder = root / "courses" / cid
    folder.mkdir(parents=True)
    script = folder / f"{cid}_build.py"
    script.write_text('def build(nb):\n    # </script><img id="bad-image" src=x>\n    nb.terrain()\n    nb.part()\n    nb.finish()\n', encoding="utf-8")
    rows = [
        ("terrain", 3, 1, 80),
        ("part001", 4, 2, 90),
        ("part002", 4, 3, 102),
        ("verify", 5, 3, 102),  # no sampled frame in this chapter
        ("detail004", 4, 4, 120),
        ("finish", 5, 4, 120),  # unsampled trailing event
    ]
    events = [dict(index=i, name=n, line=line, parts=p, triangles=t)
              for i, (n, line, p, t) in enumerate(rows)]
    payload = {"events": events, "parts": 4, "triangles": 120, "buildSeconds": 1.0}
    shots = [{"shot": i, "frame": frame, "step": step,
              **{k: events[step][k] for k in ("name", "line", "parts", "triangles")}}
             for i, (frame, step) in enumerate([(0, 0), (10, 2), (20, 2), (30, 4)])]
    timeline = {"fps": 10, "frames": 40, "seconds": 4.0, "shots": shots}
    event_path = folder / "events.json"
    timeline_path = folder / "timeline.json"
    event_path.write_text(json.dumps(payload), encoding="utf-8")
    timeline_path.write_text(json.dumps(timeline), encoding="utf-8")
    media = root / "build" / cid / "output" / cid / "lesson.mp4"
    media.parent.mkdir(parents=True)
    encoded = MP4_BASE64.encode("ascii")
    pixels = base64.b64decode(b"".join(encoded.split()), validate=True)
    if hashlib.sha256(pixels).hexdigest() != FIXTURE_SHA256:
        raise ValueError("procedural player fixture SHA-256 mismatch")
    media.write_bytes(pixels)
    evidence = {"version": 1}
    for role, path in (("script", script), ("events", event_path),
                       ("timeline", timeline_path), ("film", media)):
        evidence[role] = file_record(path, path.relative_to(root))
    lesson = {
        "kind": "procedural", "title": "SYNTHETIC PLAYER TEST / 合成测试",
        "source": {"script": evidence["script"]["file"], "entry": "build", "parts": 4,
                   "triangles": 120, "steps": 6, "buildSeconds": 1.0, "observationMs": 0},
        "film": {"file": "lesson.mp4", "seconds": 4.0, "frames": 40, "fps": 10, "shots": 4},
        "chapters": build_chapters(events, shots, 10, 200), "evidence": evidence}
    path = folder / f"{cid}.json"
    path.write_text(json.dumps(lesson), encoding="utf-8")
    return path, media


class ProceduralPlayerTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "optional Node runtime for JS event contract")
    def test_js_frame_contract(self):
        subprocess.run(["node", str(ROOT / "tests/procedural_player_runtime.cjs")],
                       check=True, capture_output=True, timeout=30)

    def test_registered_recipe_cards_activate_real_player_policy(self):
        # Synthetic video / event fixture, with the source verification boundary
        # mocked: this tests the generated player, not native model replay.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            course, movie = fixture(root)
            bound = load_bound(course, media_path=movie, require_media=True)
            bound["course"]["source"]["entry"] = "make"
            for i, event in enumerate(bound["events"]):
                event.update(nativeType="loft", nativeRevision=i+1, nativeStateIndex=i+1,
                             requestSha256="a"*64, receiptSha256="b"*64, checkpointSha256="c"*64)
            ops = {i:{"type":"loft","sections":[[],[]],"segments":32} for i in range(len(bound["events"]))}
            with mock.patch("build_procedural_player.load_bound",return_value=bound), mock.patch(
                    "build_procedural_player.registered_native_ops",return_value=ops):
                out = root/"registered"
                build_player(course,out,media_path=movie,archive_replay_projection=True,
                             registered_archive=root/"mock.arcd",registered_entry={},require_archive_teaching=True)
            text = (out/"index.html").read_text()
            self.assertIn('const card=ev?.archiveTeaching;',text)
            data = json.loads(re.search(r'<script type="application/json" id="player-data">(.*?)</script>',text,re.S)[1])
            self.assertEqual(data["events"][0]["archiveTeaching"]["parameters"][:2],["截面 2","分段 32"])
            if shutil.which("node"):
                # Run the actual inserted policy, not a parallel implementation.
                policy = text[text.index(' el("event-evidence").textContent=fact?.granularity==='):
                              text.index('\n}\nel("direct-line").addEventListener', text.index(' el("event-evidence").textContent=fact?.granularity==='))]
                js = "const ev="+json.dumps(data["events"][0])+";const fact=ev.teachingFact;const d={source:[]};const els={};const el=k=>els[k]??=( {textContent:''} );\n"+policy+"\nif(!els['native-op'].textContent.includes('分段 32'))process.exit(1);"
                subprocess.run(["node","-e",js],check=True,capture_output=True,timeout=15)

    def test_attribution_is_presentation_only_and_never_promotes_revision(self):
        credit = {"creators": [{"name": "Dot", "model": None, "source": "源记录"},
                               {"name": "共同作者", "model": "模型 X", "source": "记录 2"}],
                  "contributors": [{"name": "修订者<script>", "model": "模型 Y",
                                    "role": "modeling_revision", "source": "记录 <not-url>",
                                    "commit": "c"*40, "note": "不替换创建"}],
                  "evidence": ["出处 <注释>"]}
        compact = render_attribution_summary(credit)
        full = render_attribution_details(credit)
        self.assertEqual(attribution_summary_text(credit),
                         "创建：Dot · 模型未登记；共同作者 · 模型：模型 X")
        self.assertNotIn("修订者", compact)
        self.assertNotIn("模型 Y", compact)
        self.assertIn("模型 Y", full)
        self.assertIn("建模修订", full)
        self.assertIn("不替代创建者", full)
        self.assertIn("修订者&lt;script&gt;", full)
        self.assertNotIn("<script>", full)
        self.assertNotIn("<not-url>", full)
        self.assertIn("出处 &lt;注释&gt;", full)
        self.assertIn("创建：未登记 · 模型未登记", render_attribution_summary(None))
        contributor_only = {"creators": [], "contributors": credit["contributors"] + [
            {"name": "git-author", "model": None, "role": "source_registration", "source": "首次提交"},
            {"name": "git-editor", "model": None, "role": "source_revision", "source": "后续提交"},
        ]}
        self.assertNotIn("修订者", render_attribution_summary(contributor_only))
        self.assertNotIn("git-author", render_attribution_summary(contributor_only))
        self.assertNotIn("git-editor", render_attribution_summary(contributor_only))
        self.assertIn("首次入库（Git 署名）", render_attribution_details(contributor_only))
        self.assertIn("课程源修订（Git 署名）", render_attribution_details(contributor_only))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            course, movie = fixture(root)
            out = root / "with-credit"
            report = build_player(course, out, attribution=credit)
            page = (out / "index.html").read_text()
            self.assertIn("创建：Dot · 模型未登记；共同作者 · 模型：模型 X", page)
            self.assertIn('<details class="details attribution-details">', page)
            self.assertIn("修订者&lt;script&gt;", page)
            self.assertNotIn("修订者<script>", page)
            self.assertEqual((out / "lesson.mp4").read_bytes(), movie.read_bytes())
            self.assertEqual(json.loads((out / "course.json").read_bytes()), json.loads(course.read_bytes()))
            self.assertEqual(report["events"], 6)
            plain = root / "without-credit"
            build_player(course, plain)
            self.assertIn("创建：未登记 · 模型未登记", (plain / "index.html").read_text())
            self.assertEqual((out / "events.json").read_bytes(), (plain / "events.json").read_bytes())
            self.assertEqual((out / "timeline.json").read_bytes(), (plain / "timeline.json").read_bytes())
            self.assertEqual((out / "source.py").read_bytes(), (plain / "source.py").read_bytes())

    def test_embed_escaping(self):
        value = {"source": "</script><img>\u2028&"}
        encoded = json_script(value)
        self.assertNotIn("</script", encoded)
        self.assertEqual(json.loads(encoded), value)

    def test_evidence_records_use_portable_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "courses" / "portable" / "portable_build.py"
            source.parent.mkdir(parents=True)
            source.write_text("def build(nb):\n    nb.finish()\n", encoding="utf-8")
            for relative in (Path("courses/portable/portable_build.py"),
                             Path("courses\\portable\\portable_build.py")):
                self.assertEqual(file_record(source, relative)["file"],
                                 "courses/portable/portable_build.py")

    def test_bundle_bound_bytes_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            course, movie = fixture(root)
            out = root / "bundle"
            report = build_player(course, out)
            self.assertEqual((report["events"], report["shots"], report["sampled_events"]), (6, 4, 3))
            self.assertEqual((out / "lesson.mp4").read_bytes(), movie.read_bytes())
            self.assertEqual((out / "source.py").read_bytes(), course.with_name("test-procedural_build.py").read_bytes())
            self.assertNotIn("</script><img", (out / "index.html").read_text())
            page = (out / "index.html").read_text()
            self.assertIn((ROOT / "scripts/media_frame_cursor.js").read_text(), page)
            self.assertNotIn("__FRAME_CURSOR__", page)
            with self.assertRaises(FileExistsError):
                build_player(course, out)

    def test_geometry_cut_is_default_and_switchable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            course, movie = fixture(root)
            geometry = root / "lesson-geometry.mp4"
            geometry.write_bytes(movie.read_bytes() + b"\n# panel-free cut\n")
            out = root / "bundle-cuts"
            build_player(course, out, geometry_path=geometry)
            page = (out / "index.html").read_text()
            # The page opens on the panel-free cut and still ships the bound film.
            self.assertIn('src="lesson-geometry.mp4"', page)
            self.assertEqual((out / "lesson.mp4").read_bytes(), movie.read_bytes())
            self.assertEqual((out / "lesson-geometry.mp4").read_bytes(), geometry.read_bytes())
            cuts = json.loads(page.split('id="player-data">', 1)[1].split("</script>", 1)[0])["cuts"]
            self.assertEqual([cut["src"] for cut in cuts], ["lesson-geometry.mp4", "lesson.mp4"])
            plain = root / "bundle-plain"
            build_player(course, plain)
            self.assertIn('src="lesson.mp4"', (plain / "index.html").read_text())
            self.assertNotIn("lesson-geometry.mp4", (plain / "index.html").read_text())

    def test_real_fixture_without_media_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            course, movie = fixture(root)
            self.assertEqual(hashlib.sha256(movie.read_bytes()).hexdigest(), FIXTURE_SHA256)
            normal = load_bound(course, require_media=True)
            self.assertTrue(normal["media_verified"])
            self.assertEqual(normal["media_metrics_verified"], shutil.which("ffprobe") is not None)
            # Force the ordinary Fast-gate environment without either media tool.
            with mock.patch.dict(os.environ, {"PATH": str(root / "empty-bin")}):
                self.assertIsNone(shutil.which("ffmpeg"))
                self.assertIsNone(shutil.which("ffprobe"))
                bound = load_bound(course, require_media=True)
                self.assertTrue(bound["media_verified"])
                self.assertFalse(bound["media_metrics_verified"])
                out = root / "bundle-without-media-tools"
                build_player(course, out)
                self.assertEqual((out / "lesson.mp4").read_bytes(), movie.read_bytes())

    def test_verified_cover_has_independent_identity_and_bound_movie_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            course, movie = fixture(root)
            # A genuine tiny PNG only as a transport fixture, not an artwork.
            cover = root / "hero.png"
            cover.write_bytes(PNG_FIXTURE)
            binding = {"sha256": hashlib.sha256(cover.read_bytes()).hexdigest(),
                       "size": cover.stat().st_size}
            out = root / "bundle"
            report = build_player(course, out, poster_path=cover, poster_binding=binding)
            self.assertEqual(report["poster"], {"file": "poster.png", **binding})
            self.assertEqual((out / "poster.png").read_bytes(), cover.read_bytes())
            self.assertEqual((out / "lesson.mp4").read_bytes(), movie.read_bytes())
            page = (out / "index.html").read_text()
            self.assertIn("不是第 1 步的画面", page)
            self.assertIn('id="source-panel" aria-labelledby="source-heading" hidden', page)
            for kwargs in ({"poster_path": cover},
                           {"poster_path": cover, "poster_binding": {**binding, "sha256": "0"*64}}):
                bad = root / "bad"
                with self.assertRaises(ValueError):
                    build_player(course, bad, **kwargs)
                self.assertFalse(bad.exists())

    def test_intro_binding_preserves_trace_and_rejects_wrong_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            course, movie = fixture(root)
            intro = root / "lesson-intro.mp4"
            intro.write_bytes(movie.read_bytes() + b"synthetic transport fixture")
            binding = {"sha256": hashlib.sha256(intro.read_bytes()).hexdigest(),
                       "size": intro.stat().st_size, "source_sha256": FIXTURE_SHA256}
            # Simulate static-site build with no FFprobe. SHA binding and original
            # source identity still apply; the report must not claim metrics QA.
            with mock.patch.dict(os.environ, {"PATH": str(root / "empty-bin")}):
                out = root / "bundle"
                report = build_player(course, out, geometry_path=movie, intro_path=intro,
                                      intro_binding=binding, intro_frames=30)
                self.assertFalse(report["intro"]["metricsVerified"])
                self.assertEqual((report["intro"]["leadFrames"], report["intro"]["totalFrames"],
                                  report["intro"]["seconds"]), (30, 70, 7.0))
                self.assertEqual((out / "lesson.mp4").read_bytes(), movie.read_bytes())
                self.assertEqual((out / "lesson-geometry.mp4").read_bytes(), movie.read_bytes())
                self.assertEqual((out / "lesson-intro.mp4").read_bytes(), intro.read_bytes())
                page = (out / "index.html").read_text()
                self.assertIn('src="lesson-intro.mp4"', page)
                data = json.loads(page.split('id="player-data">', 1)[1].split("</script>", 1)[0])
                self.assertEqual([c["leadFrames"] for c in data["cuts"]], [30, 0, 0])
                self.assertEqual([s["frame"] for s in data["shots"]], [0, 10, 20, 30])
                self.assertEqual(data["frames"], 40)
                changed = root / "same-spec-different.mp4"
                changed.write_bytes(movie.read_bytes() + b"different bytes")
                for kwargs in (
                    {"geometry_path": changed},
                    {"geometry_path": None},
                    {"intro_binding": {**binding, "sha256": "0"*64}},
                    {"intro_binding": {k:v for k,v in binding.items() if k!="source_sha256"}},
                    {"intro_frames": 0},
                ):
                    inputs = {"geometry_path": movie, "intro_path": intro,
                              "intro_binding": binding, "intro_frames": 30}
                    inputs.update(kwargs)
                    bad = root / "bad"
                    with self.assertRaises(ValueError):
                        build_player(course, bad, **inputs)
                    self.assertFalse(bad.exists())

    def test_explicit_geometry_alias_uses_one_bound_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            course, movie = fixture(root)
            intro = root / "intro.mp4"
            intro.write_bytes(movie.read_bytes() + b"synthetic transport fixture")
            binding = {"sha256": hashlib.sha256(intro.read_bytes()).hexdigest(),
                       "size": intro.stat().st_size, "source_sha256": FIXTURE_SHA256}
            with mock.patch.dict(os.environ, {"PATH": str(root / "empty-bin")}):
                out = root / "alias"
                build_player(course, out, geometry_path=movie, geometry_alias=True,
                             intro_path=intro, intro_binding=binding, intro_frames=30)
                self.assertEqual((out / "lesson.mp4").read_bytes(), movie.read_bytes())
                self.assertFalse((out / "lesson-geometry.mp4").exists())
                page = (out / "index.html").read_text()
                data = json.loads(page.split('id="player-data">', 1)[1].split("</script>", 1)[0])
                self.assertEqual([(c["id"], c["src"], c["leadFrames"]) for c in data["cuts"]],
                                 [("intro", "lesson-intro.mp4", 30), ("geometry", "lesson.mp4", 0)])
                different = root / "different.mp4"
                different.write_bytes(movie.read_bytes() + b"not the source")
                for geometry in (None, different):
                    with self.assertRaises(ValueError):
                        build_player(course, root / "bad-alias", geometry_path=geometry, geometry_alias=True)
                    self.assertFalse((root / "bad-alias").exists())

    def test_only_recorded_native_fields_and_exact_source_line(self):
        event = {"index": 0, "name": "截面", "line": 1, "parts": 1, "triangles": 2,
                 "nativeType": "loft", "nativeRevision": 1, "receiptSha256": "c"*64,
                 "directNativeOperationLine": 2, "directNativeOperationText": "loft()",
                 "addedFaces": 7, "movedFaces": 0, "removedFaces": -1,
                 "keys": ["A"]}  # arbitrary sidecar keys may never be presented as GUI actions
        row = player_event(event, ["make()", "loft()"])
        self.assertEqual((row["nativeType"], row["nativeRevision"], row["directLine"]), ("loft", 1, 2))
        self.assertEqual((row["addedFaces"], row["movedFaces"]), (7, 0))
        self.assertNotIn("removedFaces", row)
        self.assertNotIn("keys", row)
        self.assertNotIn("directLine", player_event(event, ["make()", "different()"]))

    def test_missing_or_changed_movie_and_legacy_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            course, movie = fixture(root)
            out = root / "bundle"
            movie.write_bytes(b"wrong version")
            with self.assertRaises(ValueError):
                build_player(course, out)
            self.assertFalse(out.exists())
            data = json.loads(course.read_bytes())
            del data["evidence"]
            course.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                build_player(course, out)
            self.assertFalse(out.exists())


class RangeFixtureHandler(http.server.SimpleHTTPRequestHandler):
    """Serve the tiny movie with HTTP byte ranges like a static media host.

    Python's default handler ignores Range, so Chromium cannot reliably seek
    over HTTP. This handler is a test fixture only, not a production server.
    """
    def send_head(self):
        requested = self.headers.get("Range")
        if not requested or self.path not in ("/lesson.mp4", "/lesson-geometry.mp4", "/lesson-intro.mp4"):
            return super().send_head()
        path = Path(self.translate_path(self.path))
        size = path.stat().st_size
        match = re.fullmatch(r"bytes=(\d+)-(\d*)", requested)
        if not match:
            self.send_error(416)
            return None
        first = int(match.group(1))
        last = min(size - 1, int(match.group(2))) if match.group(2) else size - 1
        if not 0 <= first <= last:
            self.send_error(416)
            return None
        stream = path.open("rb")
        stream.seek(first)
        self.send_response(206)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
        self.send_header("Content-Length", str(last-first+1))
        self.end_headers()
        self._range_length = last-first+1
        return stream

    def copyfile(self, source, outputfile):
        remaining = getattr(self, "_range_length", None)
        if remaining is None:
            return super().copyfile(source, outputfile)
        while remaining:
            chunk = source.read(min(65536, remaining))
            if not chunk:
                break
            outputfile.write(chunk)
            remaining -= len(chunk)


@unittest.skipUnless(os.environ.get("BAMS_BROWSER_QA") == "1", "set BAMS_BROWSER_QA=1 for Chromium test")
class ProceduralPlayerBrowserTest(unittest.TestCase):
    def test_actual_playback_http_and_file(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            course, _ = fixture(root)
            out = root / "bundle"
            cover = root / "hero.png"
            cover.write_bytes(PNG_FIXTURE)
            build_player(course, out, poster_path=cover, poster_binding={
                "sha256": hashlib.sha256(PNG_FIXTURE).hexdigest(), "size": len(PNG_FIXTURE)},
                attribution={"creators": [{"name": "示例作者", "model": None, "source": "示例证据"}],
                             "contributors": [{"name": "示例修订者", "model": "示例版本",
                                               "role": "source_revision", "source": "示例提交",
                                               "commit": "c"*40}]})
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0),
                         functools.partial(RangeFixtureHandler, directory=str(out)))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with sync_playwright() as p:
                    executable = os.environ.get("BAMS_CHROMIUM") or shutil.which("chromium") or shutil.which("chromium-browser")
                    browser = p.chromium.launch(executable_path=executable,
                                                args=["--no-sandbox"])
                    try:
                        page = browser.new_page(viewport={"width": 1000, "height": 720})
                        errors = []
                        page.on("pageerror", lambda e: errors.append(str(e)))
                        page.goto(f"http://127.0.0.1:{server.server_port}/index.html")
                        page.wait_for_function("document.querySelector('#preview-image').naturalWidth > 0")
                        self.assertTrue(page.locator("#preview").is_visible())
                        self.assertFalse(page.locator("#playback").is_visible())
                        self.assertEqual(page.locator(".credit-summary").inner_text(), "创建：示例作者 · 模型未登记")
                        credit = page.locator(".attribution-details")
                        self.assertFalse(credit.locator("li").first.is_visible())
                        credit.locator("summary").click()
                        self.assertIn("课程源修订（Git 署名）", credit.inner_text())
                        self.assertIn("示例修订者 · 模型：示例版本", credit.inner_text())
                        page.set_viewport_size({"width": 320, "height": 720})
                        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                        credit.locator("summary").click()
                        page.set_viewport_size({"width": 1000, "height": 720})
                        self.assertIn("不是第 1 步", page.locator("#preview").inner_text())
                        page.locator("#start-lesson").click()
                        page.wait_for_function("document.querySelector('#film').readyState >= 2 && !document.querySelector('#shot-range').disabled")
                        self.assertIn("6 个真实事件", page.locator("#summary").inner_text())
                        self.assertIn("4 个拍摄点", page.locator("#summary").inner_text())
                        self.assertIn("3 个独立采样事件", page.locator("#summary").inner_text())
                        self.assertEqual(page.locator("#bad-image").count(), 0)
                        self.assertFalse(page.locator("#source-panel").is_visible())
                        self.assertTrue(page.locator("#film").is_visible())
                        focused_width = page.locator(".media-panel").bounding_box()["width"]
                        page.locator("#source-toggle").click()
                        self.assertTrue(page.locator("#source-panel").is_visible())
                        self.assertGreater(focused_width, page.locator(".media-panel").bounding_box()["width"])
                        self.assertIn("</script><img", page.locator("#source-line-2").inner_text())
                        frames = []
                        for number, shot, frame, line in [(1, 1, 0, 3), (3, 2, 10, 4), (5, 4, 30, 4)]:
                            page.locator("#step-number").fill(str(number))
                            page.locator("#lookup button").click()
                            page.wait_for_function(
                                f"document.querySelector('#shot-counter').textContent.includes('拍摄点 {shot} / 4 · 帧 {frame}') && !document.querySelector('#film').seeking && Math.abs(document.querySelector('#film').currentTime - {frame/10}) < 0.03")
                            self.assertEqual(page.locator(".code-row.active").get_attribute("id"), f"source-line-{line}")
                            frames.append(page.evaluate("""() => {const v=document.querySelector('video'),c=document.createElement('canvas');c.width=v.videoWidth;c.height=v.videoHeight;c.getContext('2d').drawImage(v,0,0);return c.toDataURL()}"""))
                        self.assertEqual(len(set(frames)), 3, "decoded frames must differ")
                        before = page.locator("#film").evaluate("v=>v.currentTime")
                        page.locator("#step-number").fill("4")  # not sampled
                        page.locator("#lookup button").click()
                        self.assertIn("未单独拍摄", page.locator("#lookup-notice").inner_text())
                        self.assertEqual(before, page.locator("#film").evaluate("v=>v.currentTime"))
                        self.assertIn("其后 1 个事件", page.locator("#gap-notice").inner_text())
                        self.assertEqual(page.locator("#chapter option[disabled]").count(), 2)
                        page.locator("#previous").click()
                        page.wait_for_function("document.querySelector('#shot-counter').textContent.includes('拍摄点 3 / 4 · 帧 20')")
                        page.locator("#chapter-start").click()
                        page.wait_for_function("document.querySelector('#shot-counter').textContent.includes('拍摄点 2 / 4 · 帧 10')")
                        for width in (320, 390, 480, 1000):
                            page.set_viewport_size({"width": width, "height": 720})
                            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                            page.wait_for_function("""() => {const r=document.querySelector('.code-row.active').getBoundingClientRect(),c=document.querySelector('#code').getBoundingClientRect();return r.top>=c.top-1&&r.bottom<=c.bottom+1}""")
                            if width<=760:
                                self.assertTrue(page.locator("#mobile-current").is_visible())
                                self.assertIn("nb.part()", page.locator("#mobile-line").inner_text())
                        self.assertFalse(errors, errors)
                        saved_time = page.locator("#film").evaluate("v=>v.currentTime")
                        page.locator("#preview-open").click()
                        self.assertTrue(page.locator("#preview").is_visible())
                        self.assertFalse(page.locator("#source-panel").is_visible())
                        page.locator("#start-lesson").click()
                        self.assertEqual(saved_time, page.locator("#film").evaluate("v=>v.currentTime"))
                        direct = browser.new_page()
                        direct.goto((out / "index.html").as_uri())
                        direct.locator("#start-lesson").click()
                        direct.wait_for_function("document.querySelector('#film').readyState >= 2 && !document.querySelector('#shot-range').disabled")
                        direct.locator("#next").click()
                        direct.wait_for_function("document.querySelector('#shot-counter').textContent.includes('拍摄点 2 / 4 · 帧 10')")
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(2)


    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg needed to create real concat fixture")
    def test_intro_autoplay_boundary_and_logical_time(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            course, movie = fixture(root)
            source_list = root / "concat.txt"
            source_list.write_text(f"file '{movie}'\nfile '{movie}'\n", encoding="utf-8")
            intro = root / "lesson-intro.mp4"
            subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-f", "concat", "-safe", "0",
                            "-i", str(source_list), "-c", "copy", "-movflags", "+faststart",
                            str(intro)], check=True)
            cover = root / "hero.png"; cover.write_bytes(PNG_FIXTURE)
            out = root / "bundle"
            report = build_player(course, out, geometry_path=movie, intro_path=intro,
                                  intro_frames=40, intro_binding={
                                      "sha256": hashlib.sha256(intro.read_bytes()).hexdigest(),
                                      "size": intro.stat().st_size, "source_sha256": FIXTURE_SHA256},
                                  poster_path=cover, poster_binding={
                                      "sha256": hashlib.sha256(PNG_FIXTURE).hexdigest(),
                                      "size": len(PNG_FIXTURE)})
            self.assertTrue(report["intro"]["metricsVerified"])
            self.assertEqual(report["intro"]["totalFrames"], 80)
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0),
                         functools.partial(RangeFixtureHandler, directory=str(out)))
            thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
            try:
                with sync_playwright() as p:
                    executable = os.environ.get("BAMS_CHROMIUM") or shutil.which("chromium") or shutil.which("chromium-browser")
                    browser = p.chromium.launch(executable_path=executable,args=["--no-sandbox"])
                    try:
                        page = browser.new_page(viewport={"width": 1000, "height": 720})
                        errors = []
                        page.on("pageerror", lambda e: errors.append(str(e)))
                        page.goto(f"http://127.0.0.1:{server.server_port}/index.html")
                        page.locator("#start-lesson").click()
                        page.wait_for_function("document.querySelector('#film').currentTime>0.1 && !document.querySelector('#film').paused")
                        page.locator("#film").evaluate("v=>v.pause()")
                        self.assertIn("片头", page.locator("#shot-counter").inner_text())
                        self.assertEqual(page.locator(".code-row.active").count(), 0)
                        self.assertTrue(page.locator("#source-panel").is_hidden())
                        self.assertIn("非建模事件", page.locator("#event-evidence").inner_text())
                        # First-step button skips intro, then normal event query
                        # addresses the original frame 10 at physical t=5s.
                        page.locator("#next").click()
                        page.wait_for_function("document.querySelector('#shot-counter').textContent.includes('帧 0') && Math.abs(document.querySelector('#film').currentTime-4)<0.03")
                        page.locator("#step-number").fill("3")
                        page.locator("#lookup button").click()
                        page.wait_for_function("document.querySelector('#shot-counter').textContent.includes('帧 10') && Math.abs(document.querySelector('#film').currentTime-5)<0.03")
                        page.get_by_role("button", name="只看模型").click()
                        page.wait_for_function("document.querySelector('#film').src.endsWith('lesson-geometry.mp4') && !document.querySelector('#film').seeking && Math.abs(document.querySelector('#film').currentTime-1)<0.03 && document.querySelector('#shot-counter').textContent.includes('帧 10')")
                        page.get_by_role("button", name="完整教学（含片头）").click()
                        page.wait_for_function("document.querySelector('#film').src.endsWith('lesson-intro.mp4') && !document.querySelector('#film').seeking && Math.abs(document.querySelector('#film').currentTime-5)<0.03 && document.querySelector('#shot-counter').textContent.includes('帧 10')")
                        # Actual continuous media autoplay (no source switch)
                        # transitions from the prologue into event 1 automatically.
                        page.locator("#intro-replay").click()
                        page.wait_for_function("document.querySelector('#film').currentTime<2 && !document.querySelector('#film').paused && document.querySelector('#shot-counter').textContent.includes('片头')")
                        page.locator("#film").evaluate("v=>{v.currentTime=3.8;v.play()}")
                        page.wait_for_function("document.querySelector('#film').currentTime>=4 && document.querySelector('#shot-counter').textContent.includes('帧 0')")
                        page.locator("#film").evaluate("v=>v.pause()")
                        self.assertEqual(page.locator(".code-row.active").get_attribute("id"), "source-line-3")
                        # From the intro, switching straight to a raw cut resets to
                        # the trace beginning; it never keeps the media offset.
                        page.locator("#intro-replay").click()
                        page.wait_for_function("document.querySelector('#film').currentTime<2 && document.querySelector('#shot-counter').textContent.includes('片头')")
                        page.locator("#film").evaluate("v=>v.pause()")
                        page.get_by_role("button", name="原始成片").click()
                        page.wait_for_function("document.querySelector('#film').src.endsWith('/lesson.mp4') && Math.abs(document.querySelector('#film').currentTime)<0.03 && document.querySelector('#shot-counter').textContent.includes('帧 0')")
                        for w in (320,390,480,1000):
                            page.set_viewport_size({"width":w,"height":720})
                            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                        self.assertFalse(errors, errors)
                    finally:
                        browser.close()
            finally:
                server.shutdown(); server.server_close(); thread.join(2)


if __name__ == "__main__":
    unittest.main()
