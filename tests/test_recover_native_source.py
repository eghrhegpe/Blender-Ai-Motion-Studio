# test-suite: unit
"""A recovered source ZIP has a single exact identity and bounded inventory."""
import hashlib
import io
import json
import stat
import unittest
from unittest.mock import patch
import zipfile

from scripts import recover_native_source as recovery


class RecoveryZipTests(unittest.TestCase):
    @staticmethod
    def archive(names, extra=None):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for n in names:
                z.writestr(n, b"fixture")
            if extra:
                z.writestr(*extra)
        return buf.getvalue()

    def unpack_fixture(self, data):
        with patch.object(recovery, "ZIP_BYTES", len(data)), patch.object(
                recovery, "ZIP_SHA", hashlib.sha256(data).hexdigest()):
            return recovery.unpack(data)

    def test_approved_source_is_exact_and_matches_v1_registry(self):
        path = recovery.ROOT / "workbench/arachne-course/source-recovery/n28-native-sailor-V1.zip"
        blobs = recovery.unpack(path.read_bytes())
        manifest = json.loads(blobs["recovery-manifest.json"])
        old = recovery.old_row(recovery.ROOT, recovery.TAG)
        self.assertEqual(recovery.sha(blobs["recovery-manifest.json"]), recovery.MANIFEST_SHA)
        self.assertEqual(manifest["historicalAssets"], old["assets"])
        self.assertEqual(manifest["historicalCourseSha256"], old["course_sha256"])
        self.assertFalse(old["native_archive_in_release"])
        for name, asset in manifest["recovered"].items():
            self.assertEqual(recovery.record(blobs[name]), asset)
        with zipfile.ZipFile(io.BytesIO(blobs["final.arcd"])) as z:
            self.assertEqual(z.read("registration/model.glb"), blobs["final.glb"])

    def test_pinned_bytes_before_zip_parse(self):
        with self.assertRaisesRegex(ValueError, "pinned"):
            recovery.unpack(b"not the original ZIP")

    def test_strict_members_and_archive_modes(self):
        names = sorted(recovery.MEMBERS)
        self.assertEqual(set(self.unpack_fixture(self.archive(names))), recovery.MEMBERS)
        for changed in (names[:-1], names + ["extra"], names[:-1] + ["../evil"],
                        names[:-1] + ["native-report.json"]):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.unpack_fixture(self.archive(changed))
        link = zipfile.ZipInfo(names[-1])
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        with self.assertRaisesRegex(ValueError, "unsafe"):
            self.unpack_fixture(self.archive(names[:-1], (link, b"target")))
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.unpack_fixture(self.archive(names[:-1], (names[-1], b"x" * 2_000_001)))
