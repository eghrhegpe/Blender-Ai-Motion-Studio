# test-suite: unit
import copy
from pathlib import Path
import tempfile
import unittest
import zipfile

from engine.procedural_contract import load_bound
from scripts import course_artifacts
from scripts.archive_recipe_parameters import archive_recipe_cards
from scripts.archive_replay_measurements import archive_replay_measurements
from scripts.registered_archive_teaching import registered_native_ops

ROOT = Path(__file__).resolve().parents[1]


class RegisteredArchiveTeachingTests(unittest.TestCase):
    def test_public_recovery_archive_and_negative_controls(self):
        entries = course_artifacts.artifact_entries(course_artifacts.load_public_manifest(ROOT))
        for cid,count in (("n26-native-boots",51),("n28-native-sailor",39)):
            with self.subTest(cid=cid), tempfile.TemporaryDirectory() as tmp:
                e = entries[cid]
                self.assertTrue(course_artifacts.native_teaching_archive(e))
                self.assertIn("final.arcd",course_artifacts.mirrored_names(e))
                self.assertNotIn("native-presentation-evidence.zip",course_artifacts.mirrored_names(e))
                p = ROOT/"courses"/cid/(cid+".json")
                b = load_bound(p,source_only=True)
                a = Path(tmp)/"final.arcd"
                with zipfile.ZipFile(ROOT/"workbench/arachne-course/source-recovery"/(cid+"-V1.zip")) as z:
                    a.write_bytes(z.read("final.arcd"))
                ops = registered_native_ops(p,b,a,e)
                self.assertEqual(len(ops),count)
                cards = archive_recipe_cards(b,{},native_ops=ops)
                self.assertEqual(len(cards),count)
                self.assertTrue(all("keys" not in x for x in cards.values()))
                self.assertEqual(len(archive_replay_measurements(p,b,{},native_ops=ops,registered_entry=e)),count)
                corrupt = copy.deepcopy(ops)
                corrupt[0]["type"]="vertexPatch"
                self.assertEqual(archive_recipe_cards(b,{},native_ops=corrupt),{})
                altered = copy.deepcopy(b)
                altered["events"][0]["sourceText"]="fake"
                self.assertEqual(registered_native_ops(p,altered,a,e),{})
                self.assertEqual(archive_recipe_cards(b,{},native_ops={0:ops[0]}),{})
                wrong = copy.deepcopy(e)
                wrong["assets"]["final.glb"]["sha256"]="0"*64
                self.assertEqual(registered_native_ops(p,b,a,wrong),{})
                a.write_bytes(a.read_bytes()+b"x")
                self.assertEqual(registered_native_ops(p,b,a,e),{})

    def test_unregistered_archive_is_not_mirrored(self):
        e={"viewer":{"video":"lesson.mp4"},"assets":{"final.arcd":{},"final.glb":{}},
           "entry":{"publication_kind":"procedural","native_archive_in_release":False}}
        self.assertEqual(course_artifacts.mirrored_names(e),{"lesson.mp4"})
