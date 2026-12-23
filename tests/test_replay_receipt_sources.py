"""The replay producer and consumers must use the same full input set."""
import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from engine.native_replay import SOURCES, expected_input_hashes, export_script


class ReplayReceiptSources(unittest.TestCase):
    def test_emitted_receipt_equals_consumer(self):
        root=Path(__file__).resolve().parents[1]
        course=root/"courses/skirt/skirt.json"
        with TemporaryDirectory() as work:
            out=Path(work)/"replay.py"
            export_script(course,out)
            tree=ast.parse(out.read_text(encoding="utf-8"))
            node=next(x for x in tree.body if isinstance(x,ast.Assign) and
                      any(isinstance(t,ast.Name) and t.id=="INPUT_SHA256" for t in x.targets))
            self.assertEqual(ast.literal_eval(node.value),expected_input_hashes(course))
        hashes=expected_input_hashes(course)
        self.assertEqual(set(hashes),set(SOURCES)|{course.name})
        self.assertIn("geometry_math.py",hashes)
        self.assertIn("assembly_contract.py",hashes)

    def test_course_bytes_change_receipt(self):
        with TemporaryDirectory() as work:
            course=Path(work)/"skirt.json"
            course.write_text("{}")
            first=expected_input_hashes(course)
            course.write_text('{"edited":true}')
            second=expected_input_hashes(course)
            self.assertNotEqual(first[course.name],second[course.name])
            for source in SOURCES:
                self.assertEqual(first[source],second[source])
