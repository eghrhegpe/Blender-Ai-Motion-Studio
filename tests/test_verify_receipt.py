"""Contract for tools/verify.py inspect_receipt: preview proof schema and counts."""
import json
import tempfile
import unittest
from pathlib import Path

from tools import verify

ROOT = verify.ROOT

PRODUCER_SCHEMAS = ("arachne-directed-preview-proof-v1", "arachne-directed-hold-preview-proof-v1")


def valid_proof(**overrides):
    proof = {"schema": PRODUCER_SCHEMAS[0], "status": "passed", "encodedFrames": 48,
             "verifiedAnchorFrames": 6, "video": "preview.mp4"}
    proof.update(overrides)
    return proof


class InspectReceiptPreviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "evidence"
        self.out.mkdir()
        self.task = verify.Task("L3-preview", ["script.py", "--out", str(self.out)], ("render",), "preview")

    def inspect(self, payload):
        proof = self.out / "preview-proof.json"
        if payload is None:
            proof.write_bytes(b"")
        elif isinstance(payload, bytes):
            proof.write_bytes(payload)
        elif isinstance(payload, str):
            proof.write_text(payload, encoding="utf-8")
        else:
            proof.write_text(json.dumps(payload), encoding="utf-8")
        row = {"name": self.task.name}
        return verify.inspect_receipt(self.task, self.out.parent, row), row

    def test_valid_producer_proof_passes_and_records_counts(self):
        for schema in PRODUCER_SCHEMAS:
            status, row = self.inspect(valid_proof(schema=schema))
            self.assertEqual(status, "pass")
            self.assertEqual(row["preview"], {"encodedFrames": 48, "verifiedAnchorFrames": 6,
                                              "video": "preview.mp4"})
            self.assertEqual(row["proof"], str((self.out / "preview-proof.json").relative_to(ROOT)))

    def test_failed_status_with_valid_counts_fails(self):
        status, row = self.inspect(valid_proof(status="failed"))
        self.assertEqual(status, "fail")
        self.assertEqual(row["preview"]["encodedFrames"], 48)

    def test_missing_empty_or_malformed_evidence_fails_without_raising(self):
        for payload in (None, "", "   ", "{", "not json", b"\x00\xff", "[]", "null", "42", '"text"'):
            status, row = self.inspect(payload)
            self.assertEqual(status, "fail", payload)
            self.assertNotIn("preview", row)

    def test_schema_is_checked_first(self):
        for schema in (None, "", "unknown-v1", "arachne-directed-preview-proof-v2", 1):
            proof = valid_proof()
            proof["schema"] = schema
            self.assertEqual(self.inspect(proof)[0], "fail", schema)
        proof = valid_proof()
        del proof["schema"]
        self.assertEqual(self.inspect(proof)[0], "fail")

    def test_malformed_or_empty_counts_fail(self):
        for key in ("encodedFrames", "verifiedAnchorFrames"):
            for value in (None, True, False, "48", 48.0, -1, [], {}):
                proof = valid_proof(**{key: value})
                self.assertEqual(self.inspect(proof)[0], "fail", (key, value))
            proof = valid_proof()
            del proof[key]
            self.assertEqual(self.inspect(proof)[0], "fail", key)

    def test_impossible_count_relationships_fail(self):
        for encoded, anchors in ((0, 0), (-5, 0), (10, 11), (10, -1), (0, 1)):
            proof = valid_proof(encodedFrames=encoded, verifiedAnchorFrames=anchors)
            self.assertEqual(self.inspect(proof)[0], "fail", (encoded, anchors))

    def test_video_metadata(self):
        self.assertEqual(self.inspect(valid_proof(video={"file": "lesson.mp4"}))[0], "pass")
        self.assertEqual(self.inspect(valid_proof(video={}))[0], "fail")

    def test_invalid_video_fails(self):
        for value in (None, "", "   ", 123, ["preview.mp4"]):
            self.assertEqual(self.inspect(valid_proof(video=value))[0], "fail", value)

    def test_missing_proof_file_fails(self):
        row = {"name": self.task.name}
        self.assertEqual(verify.inspect_receipt(self.task, self.out.parent, row), "fail")
        self.assertNotIn("preview", row)


if __name__ == "__main__":
    unittest.main()