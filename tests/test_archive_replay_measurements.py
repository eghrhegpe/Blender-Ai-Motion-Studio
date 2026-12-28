# test-suite: unit
"""Actual published archive report measurements; no native executable or media."""
import ast
import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from engine.procedural_contract import load_bound
from scripts.teaching_facts import archive_replay_context
from scripts.archive_replay_measurements import (
    archive_replay_measurements, _read_report, _targets, _existing_material_color,
)

ROOT = Path(__file__).resolve().parents[1]
COURSES = {"n22-native-espresso": (48,7), "n23-native-lamp": (37,7),
           "n24-native-radio": (58,6), "n25-native-fan": (111,20)}


def source(slug):
    course = ROOT / "courses" / slug / f"{slug}.json"
    bound = load_bound(course, source_only=True)
    checked = archive_replay_context(course,bound)
    return course,bound,checked


class ArchiveReplayMeasurementsTests(unittest.TestCase):
    def test_all_public_events_have_actual_target_dimensions(self):
        for slug,(count,colors) in COURSES.items():
            with self.subTest(slug=slug):
                course,bound,checked = source(slug)
                rows = archive_replay_measurements(course,bound,checked)
                self.assertEqual(len(rows),len(checked))
                self.assertEqual(len(rows),count)
                self.assertTrue(all(row["boundsScope"]=="world-aabb" and len(row["boundsMm"])==3
                                    and "targetNames" in row for row in rows.values()))
                self.assertEqual(sum("existingMaterialColor" in row for row in rows.values()),colors)

    def test_duplicate_uses_new_object_not_old_source_and_axes(self):
        p,b,c=source("n24-native-radio")
        row=archive_replay_measurements(p,b,c)[14]
        self.assertEqual((row["sourceNodes"],row["targetNodes"]),([3],[4]))
        self.assertEqual(row["targetNames"],["胡桃木左侧嵌件"])
        self.assertEqual(row["boundsMm"],[12.,98.,150.])
        self.assertEqual(row["sourceBoundsMm"],row["boundsMm"])
        p,b,c=source("n25-native-fan")
        rows=archive_replay_measurements(p,b,c)
        self.assertEqual(rows[43]["sourceNodes"],[14])
        self.assertEqual(rows[43]["targetNodes"],[15])
        self.assertEqual(rows[43]["boundsMm"],[83.112,13.344,51.091])
        self.assertEqual(rows[44]["beforeBoundsMm"],rows[43]["boundsMm"])
        self.assertEqual(rows[44]["boundsMm"],[51.091,13.344,83.112])

    def test_report_bindings_and_unavailable_target_fail_closed(self):
        p,b,c=source("n22-native-espresso")
        bad=copy.deepcopy(c);bad[2]["checkpointSha256"]="0"*64
        self.assertEqual(archive_replay_measurements(p,b,bad),{})
        payload=json.loads((p.parent/"events.json").read_bytes())
        payload["historicalReplayReportSha256"]="0"*64
        with self.assertRaises(ValueError):_read_report(p,payload)
        # Losing the new object may not return the source object as the target.
        with self.assertRaises(ValueError):
            _targets({"type":"duplicateObjects","nodes":[0],"offset":[0,0,0]},
                     {0:{}},{0:{}},{"visibleDifference":{"added":[],"removed":[]}})

    def test_optional_swatch_requires_real_unique_after_material(self):
        p,b,c=source("n22-native-espresso")
        payload=json.loads((p.parent/"events.json").read_bytes())
        report, _, _=_read_report(p,payload)
        idx=next(i for i,e in enumerate(b["events"],1)
                 if e["nativeType"]=="assignMaterial" and ast.literal_eval(e["sourceText"].strip().rstrip(",")).get("mode")=="existing")
        st=report["states"][idx];op=st["nativeNormalizedTail"]
        a={n["node"]:n for n in report["states"][idx-1]["geometry"]["nodes"]}
        z={n["node"]:n for n in st["geometry"]["nodes"]}
        targets=op["nodes"]
        self.assertIsNotNone(_existing_material_color(op,a,z,targets))
        bad=copy.deepcopy(z)
        bad[targets[0]]["primitives"][0]["materialName"]="wrong target"
        self.assertIsNone(_existing_material_color(op,a,bad,targets))
        bad=copy.deepcopy(z)
        bad[targets[0]]["primitives"][0]["baseColorFactor"]=[1,0,0,1]
        self.assertIsNone(_existing_material_color(op,a,bad,targets))
