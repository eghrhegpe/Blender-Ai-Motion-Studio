# test-suite: unit order=96
"""One browser theme across independently verified course presentation adapters."""
import json
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import os
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "engine"), str(ROOT / "scripts"),
                str(ROOT / "tools"), str(ROOT)]
import presentation
import theme
import arachne_scene_presentation as scene
import site_presentation
import build_procedural_player as procedural


class SharedWebThemeTests(unittest.TestCase):
    def test_actual_adapter_stylesheets_equal_canonical_theme(self):
        for name in presentation.THEME_IDS:
            expected = theme.css_text(theme.load(name))
            loaded = site_presentation._load_presentation_themes(ROOT)[name]
            self.assertEqual(expected, theme.css_text(loaded))
            self.assertEqual(site_presentation._presentation_theme_rule(loaded),
                ";".join(f"--p-{k[2:]}:{v}" for k,v in theme.css_vars(theme.load(name)).items()))
        expected = theme.css_text(theme.load("studio"))
        self.assertEqual(expected, procedural.theme_css())
        self.assertEqual(expected, scene.shared_assets(ROOT)[scene.THEME_OUT].decode().strip())
        self.assertIn("--font-body:", expected)
        self.assertIn("--font-mono:", expected)

    def test_invalid_palette_or_shape_refused_by_both_web_adapters(self):
        original = json.loads((ROOT / "engine/themes/studio.json").read_text(encoding="utf8"))
        for key, value in (("primary", "red;display:none"), ("radius", True), ("key_radius", 65)):
            with self.subTest(key=key), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                target = root / "engine/themes/studio.json"
                target.parent.mkdir(parents=True)
                for name in presentation.THEME_IDS:
                    shutil.copyfile(ROOT / f"engine/themes/{name}.json", target.parent/f"{name}.json")
                doc = json.loads(json.dumps(original))
                doc["colors" if key == "primary" else "shape"][key] = value
                target.write_text(json.dumps(doc), encoding="utf8")
                with self.assertRaises(ValueError):
                    scene.shared_assets(root)
                with patch.object(procedural, "ROOT", root), self.assertRaises(ValueError):
                    procedural.theme_css()


@unittest.skipUnless(os.environ.get("BAMS_BROWSER_QA") == "1", "set BAMS_BROWSER_QA=1")
class SharedWebThemeBrowserTest(unittest.TestCase):
    def test_real_short_and_synthetic_full_procedural(self):
        from playwright.sync_api import sync_playwright
        from tests.test_procedural_player import fixture as procedural_fixture
        from tests.test_arachne_full_player import fixture, digest, j
        import arachne_full_player
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            for path, raw in scene.shared_assets(ROOT).items():
                target = out / path
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(raw)
            # Real archived short scene; preserve source bytes, generate only online shell.
            archive = ROOT / "docs/media/arachne"
            item = next(item for item in json.loads((archive/"catalog.json").read_text())["works"] if item["id"]=="n19")
            folder = out / "docs/media/arachne/n19";folder.mkdir(parents=True)
            source = archive / "n19"
            for name in ("lesson-steps.js","player.js","portrait.mp4","landscape.mp4"):
                shutil.copyfile(source/name,folder/name)
            (folder/"view.html").write_text(scene.short_page((source/"player.html").read_text(encoding="utf8"),item),encoding="utf8")
            # Preserve verified fixture event semantics and decode actual fixture video.
            course,_=procedural_fixture(out/"procedural-source")
            procedural.build_player(course,out/"procedural")
            # Actual silent test clip with exactly the two fixture source steps.
            r,m,s,_=fixture(); vid=out/"arachne/full"/r["video"]["file"]
            vid.parent.mkdir(parents=True,exist_ok=True)
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=640x360:rate=24",
                            "-frames:v","48","-an","-c:v","libx264","-pix_fmt","yuv420p","-movflags","+faststart",str(vid)],check=True)
            video={"file":vid.name,"bytes":vid.stat().st_size,"sha256":digest(vid.read_bytes())}
            m.update(video=video,width=640,height=360);r.update(video=video,width=640,height=360,manifestSHA256=digest(j(m)))
            mp=out/"manifest.json";mp.write_bytes(j(m));sp=out/"steps.json";sp.write_bytes(j(s))
            nav=arachne_full_player.navigation(r,mp,sp)
            e={"row":r,"mirror":vid,"navigation":nav,"out":vid.relative_to(out).as_posix(),"download":r["url"]}
            for name,raw in arachne_full_player.build_player({"id":"n19","title":"合成播放器测试"},[e]).items():
                target=out/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
            with sync_playwright() as playwright:
                browser=playwright.chromium.launch(executable_path=os.environ.get("BAMS_CHROMIUM"),
                                                     args=["--no-sandbox"])
                try:
                    surfaces=[("short",folder/"view.html",".scene-card-panel","#play","#video"),
                               ("full",out/"arachne/full/n19.html",".scene-card-panel","#play","#video"),
                               ("procedural",out/"procedural/index.html",".panel.media-panel","#previous","#film")]
                    for mode,entry,panel,control,video in surfaces:
                        for width in (390,1280):
                            with self.subTest(mode=mode,width=width):
                                page=browser.new_page(viewport={"width":width,"height":900})
                                errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                                page.goto(entry.as_uri())
                                page.wait_for_function(f"document.querySelector('{video}').readyState >= 2")
                                if mode=="full":
                                    page.wait_for_function("!document.querySelector('#next').disabled")
                                got=page.evaluate("""([panel,control]) => ({vars:Object.fromEntries(
                                    ['--bg','--primary','--radius','--key-radius','--font-body','--font-mono'].map(k=>[k,getComputedStyle(document.documentElement).getPropertyValue(k).trim()])),
                                    panel:getComputedStyle(document.querySelector(panel)).borderTopLeftRadius,
                                    button:getComputedStyle(document.querySelector(control)).borderTopLeftRadius,
                                    overflow:document.documentElement.scrollWidth>innerWidth} )""",[panel,control])
                                expect=theme.css_vars(theme.load("studio"))
                                self.assertEqual(got["vars"],{k:expect[k] for k in got["vars"]})
                                self.assertEqual(got["panel"],expect["--radius"]);self.assertEqual(got["button"],expect["--key-radius"])
                                self.assertFalse(got["overflow"])
                                self.assertEqual(page.locator(video).evaluate("v=>getComputedStyle(v).objectFit"),"contain")
                                if mode=="procedural":
                                    page.wait_for_function("!document.querySelector('#shot-range').disabled")
                                    before=page.locator(video).evaluate("v=>v.currentTime")
                                    page.locator("#step-number").fill("4") # actual unsampled source event
                                    page.locator("#lookup button").click()
                                    self.assertIn("未单独拍摄",page.locator("#lookup-notice").inner_text())
                                    self.assertEqual(page.locator(video).evaluate("v=>v.currentTime"),before)
                                self.assertEqual(errors,[])
                                screenshot=os.environ.get("BAMS_THEME_SCREENSHOT_DIR")
                                if screenshot:page.screenshot(path=str(Path(screenshot)/f"{mode}-{width}.png"))
                                page.close()
                finally:
                    browser.close()


if __name__ == "__main__": unittest.main()
