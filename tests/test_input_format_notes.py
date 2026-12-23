# -*- coding: utf-8 -*-
"""Guards for docs/INPUT-FORMAT-NOTES.md.

The document records a third-party claim (360° video + front view should replace
triview as a modelling input).  These assertions protect two things that are easy to
lose later:

1. the claim must stay labelled as *unverified opinion*, not as a project fact;
2. it must keep saying what would be needed to turn it into a testable statement.

If someone ever promotes it to a "current source of truth" after doing the measurements,
this test should fail and force a deliberate update instead of a silent one.
"""
from __future__ import annotations
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOC = REPO / "docs" / "INPUT-FORMAT-NOTES.md"
INDEX = REPO / "docs" / "index.d" / "evidence.md"


class InputFormatNotesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = DOC.read_text(encoding="utf-8")

    def test_doc_exists_and_is_linked_from_the_index(self):
        self.assertTrue(DOC.is_file())
        index = INDEX.read_text(encoding="utf-8")
        self.assertIn("INPUT-FORMAT-NOTES.md", index)
        self.assertIn("研究资料（观点记录，未验证）", index)

    def test_claim_stays_labelled_unverified(self):
        self.assertIn("观点记录（第三方），未在本项目验证", self.text)
        self.assertIn("声称三视图已被淘汰", self.text)   # inside a "本页不…" disclaimer
        self.assertIn("也", self.text)
        self.assertIn("作者身份、样本量、复现条件均未知", self.text)

    def test_records_both_the_claim_and_the_capture_recipe(self):
        for needle in ("视频上传 + 正面图", "一致性", "360°", "T 字形姿势", "旋转一圈",
                       "竖版", "人物占满", "不改变原图人物"):
            self.assertIn(needle, self.text)

    def test_states_the_measurements_needed_before_it_can_be_a_fact(self):
        for needle in ("覆盖度", "盲区", "一致性", "轮廓 IoU", "Chamfer"):
            self.assertIn(needle, self.text)
        # three groups of readings are required, and the doc must say none exist yet
        self.assertIn("目前一组都没有", self.text)

    def test_does_not_touch_the_shipped_pipeline(self):
        self.assertIn("不改变任何既有管线或门禁", self.text)


if __name__ == "__main__":
    unittest.main()