# test-suite: unit order=75
"""Contract tests for the latest-player + versioned-lesson-data split viewer."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

import geometry_pool  # noqa: E402
import viewer_shell  # noqa: E402
import viewer_split  # noqa: E402


def lesson_payload():
    fps = 10
    timeline = {
        "fps": fps,
        "length": 60,
        "steps": [
            {"start": 0, "length": 40},
            {"start": 40, "length": 20},
        ],
    }
    data = {
        "schema": 1,
        "title": "示例花器",
        "chapters": ["起形与杯脚", "收口与定稿"],
        "steps": [
            {"index": 0, "chapter": 0, "title": "添加圆环起底",
             "keys": "Shift+A → 网格 → 圆环", "hints": ["打开添加菜单", "展开网格", "选圆环"],
             "at": 0.0, "d": 4.0},
            {"index": 1, "chapter": 1, "title": "应用缩放",
             "keys": "Enter → 确认", "hints": ["确认缩放"],
             "at": 4.0, "d": 2.0},
        ],
        "stops": [0.2, 4.2],
        "total": 6.0,
        "start_hint": "从空场景和原点游标开始",
        "geometry": [{}, [], timeline],
    }
    return data


def legacy_html(data):
    steps = data["steps"]
    geometry_js = "const geometry=" + json.dumps(data["geometry"], separators=(",", ":"), ensure_ascii=False)
    body = (
        "<script>" + geometry_js + "\n"
        "const stops=" + json.dumps(data["stops"], separators=(",", ":")) + "\n"
        "slider.max=" + str(data["total"]) + "</script>"
    )
    return viewer_shell.viewer_document(
        title=data["title"], chapters=data["chapters"], steps=steps,
        at=[s["at"] for s in steps], lengths=[s["d"] for s in steps],
        start_hint=data["start_hint"], layout_id="test", layout_fp="0123456789abcdef",
        body_scripts=body,
    )


class SplitViewerTests(unittest.TestCase):
    def test_split_document_loads_external_shell_and_guards_data(self):
        data = lesson_payload()
        doc = viewer_split.split_document(data, "../_viewer/abc123")
        self.assertIn('<link rel="stylesheet" href="../_viewer/abc123/viewer.css">', doc)
        self.assertIn('<script src="lesson.data.js"></script>', doc)
        self.assertIn('<script src="../_viewer/abc123/player.js"></script>', doc)
        self.assertNotIn("const geometry=", doc)
        self.assertNotIn("const stops=", doc)
        # The split HTML is an empty shell: chrome, error panel and step rows come from shared player.js + lesson.data.js.
        self.assertLess(doc.index("<header></header><main></main>"), doc.index('src="lesson.data.js"'))
        self.assertNotIn("viewerError", doc)
        self.assertNotIn("movesToggle", doc)
        self.assertNotIn("settingsToggle", doc)
        self.assertNotIn("playerSettings", doc)
        self.assertNotIn("movesDialog", doc)
        self.assertNotIn("<aside", doc)
        self.assertNotIn("操作演示", doc)
        self.assertNotIn("空格播放或暂停", doc)
        # Step text lives once in lesson.data.js; the split shell must not repeat rows.
        self.assertNotIn('data-keys="回车 → 确认"', doc)
        self.assertNotIn("<small>回车 → 确认</small>", doc)
        self.assertNotIn("添加圆环起底", doc)
        self.assertNotIn('class="move-row"', doc)
        js = viewer_shell.split_player_js()
        self.assertIn("function hydrateViewerChrome(data)", js)
        self.assertIn("hydrateViewerChrome(data)", js)
        self.assertIn("function hydrateLessonUi(data)", js)
        self.assertIn("hydrateLessonUi(data)", js)
        self.assertIn("const VIEWER_CHROME=", js)
        self.assertIn("movesToggle", js)
        self.assertIn("settingsToggle", js)
        self.assertIn("viewerError", js)
        self.assertIn("movesDialog", js)
        self.assertIn("class=\"move-row\"", js)
        self.assertIn("data-keys=", js)
        self.assertIn("move-op", js)
        self.assertIn("document.querySelector('aside')", js)
        # Offline/static documents still bring their own rows. Keys stay on a data
        # attribute instead of visible <small> text: the baked video HUD is the live
        # key readout, while the 出招表 shows the full keycap+action reference.
        static_doc = legacy_html(data)
        self.assertIn('data-keys="回车 → 确认"', static_doc)
        self.assertNotIn("<small>回车 → 确认</small>", static_doc)
        self.assertEqual(static_doc.count('class="move-row"'), 2)

    def test_validate_lesson_data_rejects_incompatible_or_malformed_payloads(self):
        good = lesson_payload()
        viewer_split.validate_lesson_data(good)
        broken = json.loads(json.dumps(good))
        broken["schema"] = 9
        with self.assertRaisesRegex(ValueError, "schema=1 or 2"):
            viewer_split.validate_lesson_data(broken)
        chunked = json.loads(json.dumps(good))
        chunked["schema"] = 2
        with self.assertRaisesRegex(ValueError, "chunks list"):
            viewer_split.validate_lesson_data(chunked)
        for mutate, pattern in (
            (lambda d: d.update(total=0), "positive total"),
            (lambda d: d["steps"].append(dict(d["steps"][1], index=2)), "timeline steps"),
            (lambda d: d["steps"][0].update(chapter=9), "invalid chapter"),
            (lambda d: d["steps"][0].update(at=1.0), "start time"),
            (lambda d: d["geometry"].pop(), "geometry"),
        ):
            case = json.loads(json.dumps(good))
            mutate(case)
            with self.assertRaisesRegex(ValueError, pattern):
                viewer_split.validate_lesson_data(case)

    def test_extract_legacy_data_recovers_payload_and_cross_checks_source_table(self):
        data = lesson_payload()
        source_steps = [dict(s, keys=s["keys"].replace("回车", "Enter")) for s in data["steps"]]
        extracted = viewer_split.extract_legacy_data(legacy_html(data), source_steps)
        self.assertEqual(extracted["title"], data["title"])
        self.assertEqual(extracted["chapters"], data["chapters"])
        self.assertEqual(extracted["stops"], data["stops"])
        self.assertEqual(extracted["total"], data["total"])
        self.assertEqual(extracted["start_hint"], data["start_hint"])
        expected = [dict(step, keys=step["keys"].replace("Enter", "回车")) for step in data["steps"]]
        self.assertEqual(extracted["steps"], expected)
        stale = [dict(s) for s in source_steps]
        stale[0]["keys"] = "X → Y"
        with self.assertRaisesRegex(ValueError, "does not match"):
            viewer_split.extract_legacy_data(legacy_html(data), stale)


    def test_extract_legacy_data_carries_authored_narration_for_latest_player(self):
        data = lesson_payload()
        note = "沿 Z 轴抬高圆环，保持底面水平。"
        steps = data["steps"]
        legacy = legacy_html(data)
        source_steps = [dict(s, keys=s["keys"].replace("回车", "Enter")) for s in steps]
        source_steps[0]["narration"] = note
        extracted = viewer_split.extract_legacy_data(legacy, source_steps)
        self.assertEqual(extracted["steps"][0]["narration"], note)
        self.assertEqual(extracted["geometry"][2]["steps"][0]["narration"], note)
        self.assertNotIn("narration", extracted["steps"][1])
        self.assertNotIn("narration", extracted["geometry"][2]["steps"][1])

    def test_extract_legacy_preserves_geometry_pool_and_validates_it(self):
        data = lesson_payload()
        points = [[i, i + 1, i + 2] for i in range(120)]
        edges = [[i, i + 1] for i in range(120)]
        tris = [[i, i + 1, i + 2] for i in range(120)]
        pieces = {name: [points, edges, tris] for name in ("a", "b", "c")}
        frames = [["a"], ["b"], ["c"]]
        ir = data["geometry"][2]
        packed_text = geometry_pool.encode_pool(pieces, frames, ir)
        packed = json.loads(packed_text)
        self.assertEqual(len(packed), 4)
        steps = data["steps"]
        body = ('<script id="lesson-geometry-pool" type="application/json">' + packed_text +
                '</script><script>const stops=' + json.dumps(data["stops"]) +
                '\nslider.max=' + str(data["total"]) + '</script>')
        html = viewer_shell.viewer_document(
            title=data["title"], chapters=data["chapters"], steps=steps,
            at=[s["at"] for s in steps], lengths=[s["d"] for s in steps],
            start_hint=data["start_hint"], layout_id="test", layout_fp="0123456789abcdef",
            body_scripts=body)
        source_steps = [dict(s, keys=s["keys"].replace("回车", "Enter")) for s in steps]
        extracted = viewer_split.extract_legacy_data(html, source_steps)
        self.assertEqual(extracted["geometry"], packed)
        self.assertEqual(geometry_pool.decode_pool(extracted["geometry"]), [pieces, frames, ir])
        compact = viewer_shell.lesson_data_js(extracted)
        expanded = json.dumps([pieces, frames, ir], ensure_ascii=False, separators=(",", ":"))
        self.assertLess(len(compact.encode("utf8")), len(expanded))
        # A packed pool with an out-of-range reference is rejected before reaching the browser.
        broken = json.loads(json.dumps(extracted))
        broken["geometry"][0]["a"][0] = 999
        with self.assertRaisesRegex(ValueError, "piece refs"):
            viewer_split.validate_lesson_data(broken)

    def test_shared_assets_and_data_serialization(self):
        css = viewer_shell.shared_css()
        js = viewer_shell.split_player_js()
        self.assertIn("--", css)
        self.assertIn("const data=window.MOTION_LESSON_DATA", js)
        self.assertIn("d.schema!==1&&d.schema!==2", js)
        self.assertIn("chunkManifestProblem", js)
        out = viewer_shell.lesson_data_js({"schema": 1, "title": "</script><x>"})
        self.assertTrue(out.startswith("window.MOTION_LESSON_DATA="))
        self.assertNotIn("</script>", out)
        self.assertIn("\\u003c/script>", out)

    def test_derive_packs_legacy_geometry_and_repeated_track_selections(self):
        shared_vertices = [[i * 0.125, 1, -1] for i in range(80)]
        pieces = {
            "Cube-1": [shared_vertices, [[0, 1], [1, 2]], []],
            "Cube-2": [shared_vertices, [[0, 1], [1, 2]], []],
        }
        selection = [[1, 2, 3, 4], [5, 6], []]
        timeline = {"fps": 30, "length": 120, "steps": [],
                    "track": [[i, 0, 0, None, [*selection]] for i in range(12)]}
        geometry = [pieces, [], timeline]
        packed = viewer_split._pack_geometry(geometry)
        self.assertEqual(len(packed), 4)
        self.assertEqual(len(packed[2]["selection_pool"]), 1)
        self.assertTrue(all(pose[4] == 0 for pose in packed[2]["track"]))
        self.assertLess(len(json.dumps(packed, separators=(",", ":"))),
                        len(json.dumps(geometry, separators=(",", ":"))))
        self.assertEqual(geometry_pool.decode_pool(json.loads(json.dumps(packed))), geometry)
        broken = json.loads(json.dumps(packed))
        broken[2]["track"][0][4] = 99
        with self.assertRaisesRegex(ValueError, "selection reference"):
            viewer_split.validate_lesson_data({
                "schema": 1, "title": "示例", "chapters": ["章"], "steps": [{"chapter": 0, "title": "步",
                 "keys": "", "at": 0.0, "d": 4.0}], "stops": [], "total": 4.0, "geometry": broken})
            # validator reaches geometry checks after metadata; ensure timeline steps align separately.

    def test_derive_packs_repeated_vertex_frames_and_rejects_bad_refs(self):
        base = [[i * 0.25, 0.5, -1.0] for i in range(60)]
        rows = []
        for i in range(12):
            row = [list(p) for p in base]
            row[i % 60] = [0.125, i * 0.5, 1.0]
            rows.append(row)
        timeline = {"fps": 30, "length": 120, "steps": [],
                    "track": [[i, 0, 0, row, [[i], [], []]] for i, row in enumerate(rows)]}
        pieces = {"Cube-1": [base, [[0, 1]], []]}
        geometry = [pieces, [], timeline]
        packed = viewer_split._pack_geometry(geometry)
        self.assertEqual(len(packed), 4)
        self.assertIn("vertex_pool", packed[2])
        self.assertIn("vertex_frames", packed[2])
        self.assertEqual(len(packed[2]["vertex_frames"]), 12)
        self.assertLess(len(json.dumps(packed, separators=(",", ":"))),
                        len(json.dumps(geometry, separators=(",", ":"))))
        self.assertEqual(geometry_pool.decode_pool(json.loads(json.dumps(packed))), geometry)
        broken = json.loads(json.dumps(packed))
        broken[2]["vertex_frames"][0] = [999999]
        with self.assertRaisesRegex(ValueError, "vertex"):
            viewer_split.validate_lesson_data({
                "schema": 1, "title": "示例", "chapters": ["章"], "steps": [{"chapter": 0, "title": "步",
                 "keys": "", "at": 0.0, "d": 4.0}], "stops": [], "total": 4.0, "geometry": broken})

    def test_split_cli_builds_pages_layout_without_touching_media_bytes(self):
        spec = importlib.util.spec_from_file_location("split_viewer_cli", ROOT / "scripts" / "split_viewer.py")
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        data = lesson_payload()
        source_steps = [dict(s, keys=s["keys"].replace("回车", "Enter")) for s in data["steps"]]
        with tempfile.TemporaryDirectory(prefix="split-cli-") as temp:
            root = Path(temp)
            media = root / "published"
            media.mkdir()
            html = media / "index.html"
            html.write_text(legacy_html(data), encoding="utf8")
            (media / "lesson.mp4").write_bytes(b"fake-mp4-bytes")
            (media / "cover.jpg").write_bytes(b"fake-jpg-bytes")
            out = root / "site"
            cli.resolve_course_source = lambda course, version, explicit: (
                json.dumps({"course": course}).encode(), "test:fixture"
            )
            original_compile = cli.viewer_split.compile_course_steps
            cli.viewer_split.compile_course_steps = lambda source, course_id: {
                "chapters": data["chapters"], "steps": source_steps,
            }
            try:
                code = cli.main([
                    "--course", "goblet", "--version", "V3", "--html", str(html),
                    "--media-dir", str(media), "--out", str(out),
                ])
            finally:
                cli.viewer_split.compile_course_steps = original_compile
            self.assertEqual(code, 0)
            manifest = json.loads((out / "manifest.json").read_text(encoding="utf8"))
            self.assertEqual(manifest["external_tools"], {"blender": 0, "ffmpeg": 0})
            self.assertEqual(manifest["data"]["steps"], 2)
            self.assertEqual(manifest["data"]["schema"], 1)
            self.assertEqual(manifest["media"]["lesson.mp4"]["sha256"],
                             cli.sha256_file(media / "lesson.mp4"))
            self.assertTrue(manifest["media"]["cover.jpg"]["unchanged"])
            fp = manifest["player"]["fingerprint"]
            self.assertTrue((out / "_viewer" / fp / "viewer.css").is_file())
            self.assertTrue((out / "_viewer" / fp / "player.js").is_file())
            page = (out / "goblet" / "index.html").read_text(encoding="utf8")
            self.assertIn(f'../_viewer/{fp}/viewer.css', page)
            self.assertIn('<script src="lesson.data.js"></script>', page)
            self.assertNotIn("const geometry=", page)
            self.assertLess(manifest["page"]["size"], 20000)


if __name__ == "__main__":
    unittest.main()