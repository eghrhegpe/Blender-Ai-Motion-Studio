# test-suite: unit
"""R8 convergence contracts: one step source, one visible trial, light layout, defensive player."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"


class R8ConvergenceContractTests(unittest.TestCase):
    def setUp(self):
        self.practice = (ENGINE / "practice.js").read_text(encoding="utf-8")
        self.playback = (ENGINE / "playback.js").read_text(encoding="utf-8")
        self.lab = (ENGINE / "lab.js").read_text(encoding="utf-8")
        self.viewer = (ENGINE / "viewer.js").read_text(encoding="utf-8")
        self.css = (ENGINE / "viewer.css").read_text(encoding="utf-8")

    def test_player_step_change_drives_workbench_without_reseeking(self):
        self.assertIn("function wbPracticeOnStep(index)", self.practice)
        self.assertIn("activatePracticeStep(index,{fromPlayer:true})", self.practice)
        self.assertIn("wbPracticeOnStep(i,ending)", self.playback)
        self.assertIn("const fromPlayer=!!(opts&&opts.fromPlayer)", self.practice)
        self.assertIn("if(seek)wbSeekStepStart(step);else v.pause()", self.practice)
        # The old guard used to exit practice on an outside seek; that silently
        # dropped practice state when #jump changed the step.
        self.assertNotIn("exitPractice()\n displayed=-1;previousPose=undefined", self.practice)
        self.assertIn("return !!(practice&&practice.loading)", self.practice)

    def test_upstream_wbLab_is_disabled_and_r7_lab_remains_visible(self):
        self.assertIn("function wbDisableLab()", self.practice)
        self.assertIn("function wbSetupLab(){wbDisableLab();return false}", self.practice)
        self.assertIn("resetTrial:clearTrial", self.lab)
        self.assertIn("window.practiceLab.resetTrial", self.practice)
        self.assertIn("#wbLab{display:none!important}", self.css)
        self.assertNotIn('html[data-study-mode="practice"] #practiceLab{display:none}', self.css)
        self.assertIn('html[data-study-mode="practice"] #practiceLab{display:grid', self.css)
        self.assertIn("viewport.setTrial(null)", self.practice)

    def test_practice_css_merges_navigation_and_compacts_layout(self):
        for token in (
            'html[data-study-mode="practice"] .lab-chapters',
            'html[data-study-mode="practice"] .lab-nav-actions',
            'html[data-study-mode="practice"] #phaseRail{display:none}',
            "height:clamp(360px,54vh,480px)",
            "position:sticky;top:0",
            "scroll-padding-top:270px",
            'html[data-study-mode="practice"] #practiceLab{order:2',
            'html[data-study-mode="practice"] #practiceWorkbench{order:3',
            'html:not([data-study-mode="practice"]) .pair>section:nth-child(2)>.stage{aspect-ratio:16 / 9;min-height:0}',
        ):
            self.assertIn(token, self.css, token)
        self.assertIn("repeat(auto-fit,minmax(min(100%,230px),1fr))", self.css)

    def test_lab_is_secondary_in_watch_and_target_hides_when_unannotated(self):
        self.assertIn("const el=document.querySelector('#progress')", self.lab)
        self.assertNotIn("root.querySelector('#progress')", self.lab)
        self.assertIn("const aside=root.querySelector('aside')", self.lab)
        self.assertIn("root.insertBefore(lab,anchor.nextSibling)", self.lab)
        self.assertIn("card.hidden=true", self.lab)
        self.assertIn("card.hidden=false;card.open=true", self.lab)
        self.assertNotIn("setInterval(", self.lab)
        self.assertIn("结构/拓扑变更，参数试验只读", self.lab)

    def test_viewer_missing_frame_and_edge_guards(self):
        self.assertIn("const rawAll=pose?(pose[2]?frames[pose[2]-1]:[]):frames.at(-1)", self.viewer)
        self.assertIn("const all=Array.isArray(rawAll)?rawAll:[]", self.viewer)
        self.assertIn("if(!Array.isArray(edge)||edge.length<2)continue", self.viewer)
        self.assertIn("if(edge.some(k=>!Number.isInteger(k)||!verts[k]))continue", self.viewer)

    def test_chunk_miss_counter_is_live(self):
        block = self.playback[self.playback.index("function __loadChunk("):self.playback.index("function __ensureStep(")]
        token = "__chunkState.stats.misses++" if "__chunkState.stats.misses++" in block else "st.stats.misses++"
        self.assertIn(token, block)
        self.assertLess(block.index(token), block.index("const c=__chunks[i]"))


if __name__ == "__main__":
    unittest.main()