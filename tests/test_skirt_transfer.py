# test-suite: unit order=96
"""Source transfer contract, separate from the Arachne integration experiment."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("skirt_transfer",ROOT/"workbench/arachne-course/skirt_transfer.py")
transfer=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(transfer)


class SkirtTransferTests(unittest.TestCase):
    def test_two_derivatives_never_change_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            for n in (12,16):
                out=Path(tmp)/str(n)
                manifest=transfer.prepare(out,n)
                self.assertEqual(manifest["original"],transfer.PINS)
                self.assertEqual(manifest["kind"],"source-derivative-not-execution")
                src=(out/"create_skirt.py").read_text()
                verify=(out/"validate_skirt.py").read_text()
                self.assertIn(f"PLEATS={n}",src)
                self.assertIn("SEG=4*PLEATS",src)
                self.assertIn("f'加深{PLEATS}个真实折返",src)
                self.assertIn("f'下摆织带：分配{SEG}个实际面组",src)
                self.assertIn("np.array_equal(np.flatnonzero(adv<0),np.arange(1,segments,4))",verify)
                compile(src,"create_skirt.py","exec")
                compile(verify,"validate_skirt.py","exec")
                for name in ("native_studio.py","native_rows.mjs","face_rows.mjs"):
                    self.assertEqual(manifest["derived"][name],transfer.PINS[name])
                with self.assertRaises(FileExistsError):
                    transfer.prepare(out,n)
        for name, sha in transfer.PINS.items():
            self.assertEqual(transfer.digest((transfer.SOURCE/name).read_bytes()),sha)

    def test_invalid_counts_and_changed_source_fail_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst=Path(tmp)/"output"
            for n in (True,0,20,12.0):
                with self.assertRaises(ValueError):
                    transfer.prepare(dst,n)
                self.assertFalse(dst.exists())
            with mock.patch.object(transfer,"PINS",{**transfer.PINS,"create_skirt.py":"0"*64}):
                with self.assertRaises(ValueError):
                    transfer.prepare(dst,12)
                self.assertFalse(dst.exists())
            with self.assertRaises(ValueError):
                transfer.prepare(transfer.SOURCE/"never-write-here",12)
