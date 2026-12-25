# test-suite: unit geometry
"""Evidence manifest contract for `docs/media/evidence/body-gt`.

The report tests (`test_body_e*`, `test_body_r1*`, `test_x*_evidence`) ask
`tests/evidence_index.py` where an evidence file lives. That only stays
trustworthy if the manifest itself is checked: every listed file must exist with
the recorded size and digest, and every file in the tree must be listed.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evidence_manifest as em  # noqa: E402

BODY_GT = ROOT / "docs" / "media" / "evidence" / "body-gt"


class EvidenceManifestTest(unittest.TestCase):
    def test_manifest_matches_every_file(self):
        self.assertEqual(em.check(BODY_GT), [])

    def test_archived_entries_resolve_inside_the_repo(self):
        data = em.load(BODY_GT)
        archived = {rel: entry for rel, entry in data["files"].items()
                    if entry.get("archived")}
        for rel, entry in archived.items():
            path = em.resolve(BODY_GT, rel, data)
            self.assertTrue(path.is_file(), f"{rel} -> {path}")
            self.assertTrue(path.is_relative_to(ROOT), f"{rel} resolves outside the repo")

    def test_manifest_rejects_a_swapped_file(self):
        """A same-size replacement must be caught; a size check alone would not."""
        data = em.load(BODY_GT)
        rel, entry = next((rel, entry) for rel, entry in data["files"].items()
                          if rel.endswith(".webp"))
        path = em.resolve(BODY_GT, rel, data)
        original = path.read_bytes()
        try:
            # Same length, different bytes: flip the last byte.
            path.write_bytes(original[:-1] + bytes([original[-1] ^ 0xFF]))
            problems = em.check(BODY_GT)
            self.assertTrue(any(rel in line and "sha256" in line for line in problems),
                            f"sha256 drift on {rel} was not reported: {problems}")
        finally:
            path.write_bytes(original)
        self.assertEqual(em.check(BODY_GT), [])


if __name__ == "__main__":
    unittest.main()