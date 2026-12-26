# -*- coding: utf-8 -*-
"""Static checks for the op-recorder feasibility spike.

No Blender runtime: the measured numbers live in a checked-in evidence JSON, and
`vocab_map` is pure Python so the coverage number can be recomputed here.  The
point is that the spike's verdict cannot silently decay into "a plugin can just
read Blender's history" or into "the vocabulary already covers a human session".
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence" / "op-recorder" / "roundtrip.json"
DOC = ROOT / "docs" / "OP-RECORDER-SPIKE.md"
WB = ROOT / "workbench" / "op-recorder"
sys.path.insert(0, str(WB))
import vocab_map  # noqa: E402


def load():
    return json.loads(EV.read_text(encoding="utf-8"))


class HistoryApiTest(unittest.TestCase):
    def setUp(self):
        self.p = load()["probe_history_api"]

    def test_operators_buffer_is_empty_everywhere(self):
        self.assertEqual(set(self.p["wm_operators_len"].values()), {0})

    def test_last_used_props_are_not_recoverable(self):
        self.assertEqual(self.p["wm_operator_properties_last_after_explicit_call"], {})

    def test_edit_mode_count_is_stale(self):
        stale = self.p["edit_mode_stale_count"]["subdivide_number_cuts_2"]
        self.assertEqual((stale["verts_read_in_edit_mode"], stale["verts_after_mode_set_object"]), (8, 56))


class RoundTripTest(unittest.TestCase):
    def setUp(self):
        self.rt = load()["roundtrip_probe_session"]

    def test_ops_only_diverges(self):
        ops = self.rt["ops_only"]
        self.assertEqual(ops["per_step_matched"], "11/13")
        self.assertEqual(ops["final"], "DIFFERENT")
        self.assertGreater(ops["max_delta_m"], 0.1, "a lost modifier value must show up as a real error")

    def test_state_capture_makes_replay_exact(self):
        st = self.rt["ops_plus_property_state"]
        self.assertEqual(st["per_step_matched"], "13/13")
        self.assertEqual(st["final"], "IDENTICAL")
        self.assertEqual(st["max_delta_m"], 0.0)

    def test_traps_are_recorded(self):
        traps = load()["measurement_traps"]
        self.assertTrue(traps["bbox_needs_view_layer_update"])
        self.assertEqual(traps["json_tuple_to_list"]["verdict"], "normalize before comparing")
        self.assertEqual(traps["vector_props_skipped"]["bbox_error_m"], 0.2)


class VerticalSliceTest(unittest.TestCase):
    def setUp(self):
        self.v = load()["vertical_slice_freehand_mug"]

    def test_coverage_numbers(self):
        self.assertEqual((self.v["operator_calls"], self.v["mapped_to_vocabulary"]), (20, 17))
        self.assertEqual(self.v["step_coverage"], 0.85)

    def test_gaps_are_object_level_only(self):
        self.assertEqual(self.v["unmapped"], ["object.delete", "object.join", "object.origin_set"])
        for sid in self.v["unmapped"]:
            self.assertFalse(sid.startswith("mesh."), "a modelling op slipped out of the vocabulary")

    def test_whole_session_replays_exact(self):
        self.assertEqual(self.v["replay"]["per_step_matched"], "20/20")
        self.assertEqual(self.v["replay"]["final"], "IDENTICAL")

    def test_silent_edits_are_foldable(self):
        self.assertEqual(self.v["silent_edits"], self.v["silent_foldable"])
        self.assertEqual(self.v["silent_unfoldable"], 0)


class MapperTest(unittest.TestCase):
    def test_mapper_only_emits_real_vocabulary_tokens(self):
        src = (ROOT / "engine" / "export.py").read_text(encoding="utf-8") + \
              (ROOT / "engine" / "mesh_ops.py").read_text(encoding="utf-8")
        tokens = set()
        for m in re.finditer(r"op\s*(?:==|in)\s*(\([^)]*\)|'[A-Z_]+')", src):
            tokens.update(re.findall(r"'([A-Z_]+)'", m.group(1)))
        emitted = set(vocab_map.EXACT.values()) | set(vocab_map.MODIFIER_CMD.values())
        emitted |= {"ALL", "DESEL", "TAB", "EXIT"}
        self.assertTrue(emitted <= tokens, f"mapper invented tokens: {sorted(emitted - tokens)}")

    def test_silent_edit_folding(self):
        def st(width):
            return {"A": {"loc": [0, 0, 0], "rot": [0, 0, 0], "scale": [1, 1, 1],
                          "mods": [["BEVEL", "Bevel", {"width": width}]]}}

        steps = [{"id": "object.modifier_add", "kwargs": {"type": "BEVEL"}, "after_state": st(0.1)},
                 {"id": "object.modifier_apply", "kwargs": {"modifier": "Bevel"}, "before_state": st(0.006)}]
        rep = vocab_map.report({"steps": steps})
        self.assertEqual(rep["silent_edits"], 1)
        self.assertEqual(rep["silent_foldable"], 1)
        self.assertEqual(rep["step_coverage"], 1.0)


class TraceToLessonTest(unittest.TestCase):
    """The converter is pure Python, so the closed-loop grammar can be tested here."""

    def setUp(self):
        import trace_to_lesson
        self.t2l = trace_to_lesson

    def _step(self, sid, **kw):
        kw.setdefault("kwargs", {})
        return {"id": sid, **kw}

    def test_primitive_keeps_vertex_count(self):
        row = self.t2l.step_to_cmd(self._step("mesh.primitive_cylinder_add", kwargs={"vertices": 32}))
        self.assertEqual((row["cmd"], row["vertices"]), ("CYL", 32))

    def test_inset_and_extrude_carry_numbers(self):
        inset = self.t2l.step_to_cmd(self._step("mesh.inset", kwargs={"thickness": 0.25}))
        self.assertEqual(inset["cmd"], "I 0.25")
        ext = self.t2l.step_to_cmd(self._step("mesh.extrude_region_move",
                                             kwargs={"TRANSFORM_OT_translate": {"value": [0.0, 0.0, -1.6]}}))
        self.assertEqual(ext["cmd"], "E Z -1.6")

    def test_unmappable_is_a_hard_error_not_a_drop(self):
        with self.assertRaises(ValueError):
            self.t2l.step_to_cmd(self._step("object.join"))

    def test_redundant_mode_calls_are_dropped_with_state(self):
        steps = [self._step("mesh.primitive_cylinder_add", kwargs={"vertices": 32}),
                 self._step("object.mode_set", kwargs={"mode": "OBJECT"}),
                 self._step("object.mode_set", kwargs={"mode": "EDIT"}),
                 self._step("object.mode_set", kwargs={"mode": "OBJECT"}),
                 self._step("object.mode_set", kwargs={"mode": "OBJECT"})]
        body, dropped = self.t2l.strip_prep(steps)
        kept, redundant = self.t2l.drop_redundant_modes(body)
        self.assertEqual([r["cmd"] for _, r in kept], ["CYL", "TAB", "EXIT"])
        self.assertEqual(redundant, 2)

    def test_lesson_shape_is_replayable(self):
        payload = {"steps": [self._step("object.select_all", kwargs={"action": "SELECT"}),
                             self._step("object.delete"),
                             self._step("mesh.primitive_cylinder_add", kwargs={"vertices": 32}),
                             self._step("object.shade_smooth")]}
        lesson = self.t2l.lesson_from_trace(payload)
        chap = lesson["chapters"][0]
        self.assertEqual(len(chap["steps"]), 2)
        self.assertTrue(all(s["title"].strip() and s["cmd"] for s in chap["steps"]))
        self.assertNotIn("_dropped", lesson)


    def test_vectors_keep_axes_or_refuse_loss(self):
        def convert(op, value):
            return self.t2l.step_to_cmd(self._step(op, kwargs={"value": value}))["cmd"]
        self.assertEqual(convert("transform.resize", [1, .053, 1]), "S Y 0.053")
        self.assertEqual(convert("transform.resize", [2, 2, 2]), "S 2")
        for value in ([1, 2, 0], [0, 0, .00001]):
            with self.assertRaises(ValueError):
                convert("transform.translate", value)

    def test_source_hints_fail_closed(self):
        from source_steps import keys
        step = dict(id="mesh.select_all", args=[], kwargs={"action": "SELECT"}, ret=["FINISHED"])
        self.assertEqual(keys(step, "EDIT_MESH"), "A")
        self.assertIsNone(keys(dict(step, ret=["CANCELLED"]), "EDIT_MESH"))
        self.assertIsNone(keys(dict(step, kwargs={"action": "INVERT"}), "EDIT_MESH"))
        self.assertIsNone(keys(dict(step, id="mesh.primitive_cylinder_add",
                                   kwargs={"radius": .5}), "OBJECT"))

class ClosedLoopEvidenceTest(unittest.TestCase):
    def test_recorded_session_becomes_a_matching_lesson(self):
        loop = load()["closed_loop"]
        self.assertEqual((loop["recorded_calls"], loop["lesson_steps"]), (12, 9))
        self.assertEqual(loop["geometry"]["bbox_delta_m"], 0.0)
        self.assertEqual(loop["geometry"]["recorded"], loop["geometry"]["replayed"])

    def test_conversion_losses_are_named(self):
        loop = load()["closed_loop"]
        self.assertEqual(loop["dropped_prep_steps"] + loop["dropped_redundant_mode_calls"] +
                         loop["lesson_steps"], loop["recorded_calls"],
                         "every recorded call is either kept as a step or dropped for a named reason")
        self.assertEqual(loop["synthesized_titles"], loop["lesson_steps"])

    def test_negative_case_does_not_drop_silently(self):
        neg = load()["closed_loop"]["negative_case"]
        self.assertIn("object.join", neg["result"])
        self.assertFalse(neg["silent_drop"])


class DocTest(unittest.TestCase):
    def setUp(self):
        self.doc = DOC.read_text(encoding="utf-8")

    def test_doc_declares_status_and_verdict(self):
        self.assertIn("实验记录", self.doc[:400])
        self.assertIn("调用边界", self.doc)

    def test_doc_names_the_four_probes_and_traps(self):
        for token in ("wm.operators", "operator_properties_last", "编辑模式", "idname_py",
                      "view_layer.update", "relative_offset_displace"):
            self.assertIn(token, self.doc)

    def test_doc_keeps_capture_frontend_boundary(self):
        self.assertIn("采集前端", self.doc)
        self.assertIn("不是教程作者", self.doc)
        self.assertIn("1e-6 m", self.doc)

    def test_spike_stays_out_of_the_engine(self):
        for name in ("recorder.py", "roundtrip.py", "freehand.py", "vocab_map.py",
                     "body_session.py", "trace_to_lesson.py"):
            self.assertTrue((WB / name).is_file(), name)
        for name in ("recorder.py", "vocab_map.py"):
            src = (WB / name).read_text(encoding="utf-8")
            for banned in ("import scene", "from scene", "import timeline", "import lesson_ir"):
                self.assertNotIn(banned, src)

    def test_index_entry_exists(self):
        index = (ROOT / "docs" / "index.d" / "evidence.md").read_text(encoding="utf-8")
        self.assertIn("OP-RECORDER-SPIKE.md", index)


if __name__ == "__main__":
    unittest.main()