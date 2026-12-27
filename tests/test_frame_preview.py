# test-suite: manual
"""A title-only edit uses proven draft snapshots, not the publish chain."""
from pathlib import Path
import json, os, shutil, subprocess, sys, tempfile, unittest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


class FramePreviewTest(unittest.TestCase):
    def test_quick_frames_reuse_geometry_and_never_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / "engine", root / "engine", ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copy2(ROOT / "studio.py", root)
            source = root / "courses" / "cube" / "cube.json"
            source.parent.mkdir(parents=True)
            lesson = dict(title="方块", chapters=[dict(title="形状", steps=[
                dict(cmd="ADD", title="添加方块"), dict(cmd="S Z 0.3", title="压薄方块"),
            ])])

            def save():
                source.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")

            def run(*args, fail=False):
                p = subprocess.run([sys.executable, "studio.py", *args], cwd=root,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   encoding="utf-8", errors="replace", timeout=100)
                self.assertEqual(p.returncode == 0, not fail, p.stdout)
                return p.stdout

            save()
            first = run("frames", "cube", "--frame", "30", "120")
            base = root / "build/cube"
            before, = sorted(base.glob("draft-frames/*/frame-000030.png"))
            with Image.open(before) as image:
                self.assertEqual(image.size, (1440, 810))
            info = json.loads((before.parent / "frames.json").read_text())
            self.assertEqual([row["frame"] for row in info["frames"]], [30, 120])
            self.assertTrue(info["renderer"])
            self.assertIn("draft-blender-export", first)
            frozen, = list(base.glob("draft-cache/*/engine"))
            self.assertFalse((frozen / "viewer.css").exists())
            self.assertTrue((frozen / "cut.py").is_file())
            lesson["title"] = "新的方块标题"
            lesson["chapters"][0]["steps"][0]["title"] = "新操作标题"
            lesson["chapters"][0]["steps"][0]["narration"] = "先添加一个方块。"
            save()
            impossible = str(root / "blender-must-not-start")
            second = run("frames", "cube", "--frame", "30", "120", "--blender", impossible)
            self.assertNotIn("draft-blender-export", second)
            pictures = list(base.glob("draft-frames/*/frame-000030.png"))
            after, = [p for p in pictures if p != before]
            self.assertNotEqual(before.read_bytes(), after.read_bytes())
            browser_style = root / "engine" / "viewer.css"
            browser_style.write_bytes(browser_style.read_bytes() + b"\n/* browser layout only */\n")
            old = set(base.glob("draft-frames/*/frame-000030.png"))
            web_only = run("frames", "cube", "--frame", "30", "--blender", impossible)
            self.assertNotIn("draft-blender-export", web_only)
            same, = set(base.glob("draft-frames/*/frame-000030.png")) - old
            self.assertEqual(same.read_bytes(), after.read_bytes())
            mode = browser_style.stat().st_mode
            try:
                browser_style.chmod(0)
                if not os.access(browser_style, os.R_OK):
                    inaccessible = run("frames", "cube", "--frame", "30", "--blender", impossible)
                    self.assertNotIn("draft-blender-export", inaccessible)
            finally:
                browser_style.chmod(mode)
            # The frozen execution tree must not acquire excluded assets afterwards.
            injected = frozen / "viewer.css"
            injected.write_text("unexpected asset", encoding="utf-8")
            self.assertIn("Invalid draft snapshot",
                          run("frames", "cube", "--frame", "30", "--blender", impossible, fail=True))
            injected.unlink()
            cut = root / "engine" / "cut.py"
            original = cut.read_bytes()
            cut.write_bytes(original + b"\n# changes the draft engine identity\n")
            self.assertIn("draft-blender-export",
                          run("frames", "cube", "--frame", "30", "--blender", impossible, fail=True))
            cut.write_bytes(original)
            self.assertFalse((base / "output").exists())
            self.assertIn("Build this version", run("pack", "cube", "--version", "V1", fail=True))
            self.assertIn("out of range", run("frames", "cube", "--frame", "999999", "--blender", impossible, fail=True))
            self.assertIn("nonnegative", run("frames", "cube", "--frame", "-1", fail=True))
            cached, = list(base.glob("draft-cache/*/output/cube/mesh.json"))
            cached.write_text("{}", encoding="utf-8")
            self.assertIn("draft snapshot", run("frames", "cube", "--frame", "30", "--blender", impossible, fail=True))
            lesson["chapters"][0]["steps"][1]["cmd"] = "S Z 0.6"
            save()
            self.assertIn("draft-blender-export", run("frames", "cube", "--frame", "30", "--blender", impossible, fail=True))


if __name__ == "__main__":
    unittest.main()
