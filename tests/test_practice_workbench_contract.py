# test-suite: unit order=75
"""Static contracts for the workbench lab, expect export and override-aware geometry diff."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
sys.path.insert(0, str(ENGINE))
import presentation  # noqa: E402


class PracticeWorkbenchContractTests(unittest.TestCase):
    def test_workbench_markup_exposes_lab_and_chapter_acceptance(self):
        html = presentation.practice_workbench_html()
        for ident in ("wbLab", "wbLabRange", "wbLabValue", "wbLabReset", "wbLabNote",
                      "wbContractBlock", "wbContractState", "wbVerifyChapter", "wbContractList"):
            self.assertIn(f'id="{ident}"', html, ident)
        self.assertIn('id="wbLab" hidden', html)

    def test_runtime_injects_expect_contract_in_both_entry_points(self):
        shell = (ENGINE / "viewer_shell.py").read_text(encoding="utf8")
        page = (ENGINE / "page.py").read_text(encoding="utf8")
        split = (ENGINE / "viewer_split.py").read_text(encoding="utf8")
        self.assertIn('"const EXPECT_CONTRACT=" + expect_js', shell)
        self.assertIn('expect_js="(data.contract||{schema:1,supportedTypes:[],chapters:[]})"', shell)
        self.assertIn("expect_contract.export_contract(R)", page)
        self.assertIn('data["contract"] = expect_contract.export_contract', split)

    def test_workbench_reads_track_overrides_and_both_visual_evidence_apis(self):
        js = (ENGINE / "practice.js").read_text(encoding="utf8")
        for token in ("function wbPose", "row&&row[3]?row[3]:null", "wbPose(step,false)",
                      "wbPose(step,true)", "const before=wbStats(bp),after=wbStats(ap)", "function wbApplyGhost",
                      "verts:pose.override,key:pose.key", "function wbCheckContract",
                      "function wbApplyLab", "function wbVerifyCurrent",
                      "局部形状变化", "需 Blender 端校验"):
            self.assertIn(token, js, token)
        viewer = (ENGINE / "viewer.js").read_text(encoding="utf8")
        for token in ("function setGhost(spec)", "spec.verts", "override&&key===activeKey?override:g.base",
                      "center=[0,0,0]", "gridScene([-1,-.005,-1],[1,.005,1])"):
            self.assertIn(token, viewer, token)
        css = (ENGINE / "viewer.css").read_text(encoding="utf8")
        for token in (".wb-block[hidden]", "#wbLabRange", ".contract-list li.ok",
                      ".contract-list li.bad", ".contract-list li.build"):
            self.assertIn(token, css, token)


if __name__ == "__main__":
    unittest.main(verbosity=2)
