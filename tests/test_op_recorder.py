# -*- coding: utf-8 -*-
"""Static checks for the op-recorder feasibility spike.

No Blender runtime: the measured numbers live in checked-in evidence JSON, and the
point of these tests is that the spike's verdict cannot silently decay into
"a plugin can just read Blender's history".
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence" / "op-recorder" / "roundtrip.json"
DOC = ROOT / "docs" / "OP-RECORDER-SPIKE.md"
WB = ROOT / "workbench" / "op-recorder"


class OpRecorderEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.ev = json.loads(EV.read_text(encoding="utf-8"))
        self.doc = DOC.read_text(encoding="utf-8")

    def test_history_api_is_empty_everywhere(self):
        lens = self.ev["probe_history_api"]["wm_operators_len"]
        self.assertEqual(set(lens.values()), {0}, "wm.operators must stay empty in all probed contexts")
        self.assertEqual(self.ev["probe_history_api"]["wm_operator_properties_last_after_explicit_call"], {})

    def test_edit_mode_count_is_stale(self):
        stale = self.ev["probe_history_api"]["edit_mode_stale_count"]["subdivide_number_cuts_2"]
        self.assertEqual(stale["verts_read_in_edit_mode"], 8)
        self.assertEqual(stale["verts_after_mode_set_object"], 56)

    def test_ops_only_replay_diverges_and_state_replay_matches(self):
        rt = self.ev["roundtrip"]
        self.assertEqual(rt["steps"], 13)
        self.assertEqual(rt["ops_only"]["per_step_matched"], "9/13")
        self.assertEqual(rt["ops_only"]["final"], "DIFFERENT")
        self.assertEqual(rt["ops_only"]["first_divergence"], "object.modifier_apply")
        self.assertEqual(rt["ops_plus_property_state"]["per_step_matched"], "13/13")
        self.assertEqual(rt["ops_plus_property_state"]["final"], "IDENTICAL")

    def test_lesson_census_is_the_other_half(self):
        c = self.ev["lesson_census"]
        self.assertEqual((c["courses"], c["chapters"], c["steps"], c["distinct_cmd_tokens"]),
                         (55, 219, 1847, 68))
        self.assertEqual(c["steps_with_human_title"], c["steps"])


class OpRecorderDocTest(unittest.TestCase):
    def setUp(self):
        self.doc = DOC.read_text(encoding="utf-8")

    def test_doc_declares_status_and_verdict(self):
        head = self.doc[:400]
        self.assertIn("实验记录", head)
        self.assertIn("调用边界", self.doc)

    def test_doc_names_the_four_empty_probes(self):
        for token in ("wm.operators", "operator_properties_last", "编辑模式", "idname_py"):
            self.assertIn(token, self.doc)

    def test_doc_keeps_capture_frontend_boundary(self):
        self.assertIn("采集前端", self.doc)
        self.assertIn("不是教程作者", self.doc)
        self.assertIn("映射覆盖率", self.doc)

    def test_spike_scripts_stay_out_of_the_engine(self):
        for name in ("recorder.py", "roundtrip.py"):
            self.assertTrue((WB / name).is_file(), name)
        src = (WB / "recorder.py").read_text(encoding="utf-8")
        for banned in ("import scene", "from scene", "import timeline", "import lesson_ir"):
            self.assertNotIn(banned, src)

    def test_index_entry_exists(self):
        index = (ROOT / "docs" / "index.d" / "evidence.md").read_text(encoding="utf-8")
        self.assertIn("OP-RECORDER-SPIKE.md", index)


if __name__ == "__main__":
    unittest.main()
