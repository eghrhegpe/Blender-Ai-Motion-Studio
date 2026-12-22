# test-suite: unit order=89
"""Screen dedupe contract: one visible source for step title, keys, time and frame count."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
sys.path.insert(0, str(ENGINE))
import viewer_shell  # noqa: E402


class ScreenDedupeTests(unittest.TestCase):
    def setUp(self):
        self.css = (ENGINE / "viewer.css").read_text(encoding="utf8")
        self.js = (ENGINE / "playback.js").read_text(encoding="utf8")
        self.keyhud = (ENGINE / "keyhud.js").read_text(encoding="utf8")
        self.runtime = viewer_shell.player_runtime_js(setup_js="", stops_js="[]", total_js="1")

    def test_video_crop_shows_only_operation_viewport(self):
        # Master videos are 1440x810: 960x810 Blender viewport + 480x810 baked panel.
        # 960/810 = 32/27; object-position:left crops the duplicate baked panel away.
        self.assertIn("video,.stage{display:block;width:100%;aspect-ratio:var(--layout-stage-aspect,16/9)}", self.css)
        self.assertIn("video{aspect-ratio:32/27;object-fit:cover;object-position:left center}", self.css)
        # Both wide panes are a 2:3 split: video viewport on the left; 3D + live panel on the right.
        self.assertIn(".pair{display:grid;grid-template-columns:2fr 3fr;", self.css)
        self.assertIn(".pair>section:nth-child(2){display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr)", self.css)
        self.assertIn('html[data-view-layout="both"] .pair>section:nth-child(2)>.stage,html[data-view-layout="model"] .pair>section:nth-child(2)>.stage{aspect-ratio:32/27}', self.css)
        # Video-only expands to the original 16:9 render with the baked animated key panel.
        self.assertIn('html[data-view-layout="demo"] video{aspect-ratio:var(--layout-stage-aspect,16/9);object-position:center}', self.css)
        self.assertIn('html[data-view-layout="demo"] .pair,html[data-view-layout="model"] .pair{width:min(100%,max(760px,calc((100vh - 390px) * 1.7778)))}', self.css)
        # Disabling HUD collapses the side panel so the 3D canvas fills the whole section.
        self.assertIn("html.pref-no-key-hud .pair>section:nth-child(2){grid-template-columns:1fr}", self.css)
        self.assertIn("html.pref-no-key-hud .pair>section:nth-child(2)>.stage{grid-column:1;aspect-ratio:var(--layout-stage-aspect,16/9)}", self.css)
        # Short landscape laptops compact the chrome first and derive the pair width from the
        # real 2:3 pane geometry, so the scene fills the available width instead of collapsing.
        self.assertIn('@media(min-width:951px) and (max-height:820px)', self.css)
        self.assertIn('calc((100vh - 238px) * 2.9', self.css)
        self.assertIn('width:min(100%,calc((100vh - 238px) * 1.7778))', self.css)
        self.assertIn('footer{display:none}', self.css)
        # Completed practice collapses narration/prompt/hint so experiment + contract stay in view.
        self.assertIn('#practiceWorkbench.done .wb-narration,#practiceWorkbench.done #practicePrompt', self.css)
        self.assertIn('.wb-compare-hint{display:none}', self.css)
        self.assertIn('height:max(470px,calc(100vh - 110px))', self.css)
        self.assertIn('.phase-card small{display:none}', self.css)

    def test_header_does_not_repeat_hud_step_count_title_or_time(self):
        self.assertIn("$('clock').textContent='F '+String(f).padStart(5,'0')", self.js)
        self.assertNotIn("stamp(f/fps)", self.js)
        self.assertIn("$('stateLabel').textContent=index<0?'成品预览':ending?'建模完成':'同步 3D'", self.js)
        self.assertNotIn("同步 3D　·　", self.js)
        self.assertNotIn("jumpMenu.value=i", self.js)
        self.assertIn("const j=+jumpMenu.value;jumpMenu.value=-1;if(j<0){v.pause();v.currentTime=0}else go(j)", self.runtime)
        self.assertIn("#progress{margin-left:auto;font:1.2rem var(--font-mono);display:none}", self.css)
        self.assertIn("html.pref-no-key-hud #progress{display:inline}", self.css)

    def test_synced_3d_has_studio_lighting_grid_and_axis_gizmo(self):
        viewer = (ROOT / "engine" / "viewer.js").read_text(encoding="utf8")
        for token in (
            "float key=max(dot(n,keyDir),0.)",
            "float rim=pow(1.-max(dot(n,v),0.),2.4)",
            "function gridScene(lo,hi)",
            "gl.drawArrays(gl.LINES,0,grid.count)",
            "function drawAxes(s,c,g,t)",
            "drawAxes(s,c,g,t)",
        ):
            self.assertIn(token, viewer, token)
        shell = (ROOT / "engine" / "viewer_shell.py").read_text(encoding="utf8")
        for ident in ("viewAxes", "axisXLine", "axisYLine", "axisZLine"):
            self.assertIn(f'id="{ident}"', shell, ident)

    def test_idle_hud_does_not_repeat_3d_state_title(self):
        self.assertIn("metaEl.textContent='00 / '+String(list.length).padStart(2,'0')", self.keyhud)
        self.assertIn("titleEl.textContent='等待开始'", self.keyhud)
        self.assertNotIn("titleEl.textContent='成品预览'", self.keyhud)
        self.assertIn("box.style.setProperty('--hud-progress',Math.round((index+1)/Math.max(1,list.length)*100)+'%')", self.keyhud)
        self.assertIn("box.style.setProperty('--hud-progress','0%')", self.keyhud)


if __name__ == "__main__":
    unittest.main()
