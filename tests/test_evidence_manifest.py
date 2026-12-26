# test-suite: unit geometry
"""Evidence manifest contract for `docs/media/evidence/body-gt`.

The report tests (`test_body_e*`, `test_body_r1*`, `test_x*_evidence`) ask
`tests/evidence_index.py` where an evidence file lives. That only stays
trustworthy if the manifest itself is checked: every listed file must exist with
the recorded size and digest, and every file in the tree must be listed.
"""
import sys
import tempfile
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

    def test_used_by_matches_a_fresh_scan(self):
        """`used_by` is generated data; a hand edit that drifts from reality fails here."""
        data = em.load(BODY_GT)
        fresh = em.scan_usage(BODY_GT)
        for rel, entry in data["files"].items():
            recorded = {k: sorted(v) for k, v in (entry.get("used_by") or {}).items() if v}
            expected = {k: sorted(v) for k, v in fresh.get(rel, {}).items() if v}
            self.assertEqual(recorded, expected, rel)

    def test_glob_references_respect_evidence_paths(self):
        """Nearby workbench globs are not evidence; explicit families still are."""
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            root = repo / "docs/media/evidence/body-gt"
            for rel in ("e8_synthetic_probe.png", "e1_sample_report.json",
                        "e6/sock.webp", "x3_A_boot_fixture.webp"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_bytes(b"sample")
            other = repo / "workbench/randoseru/README.md"
            other.parent.mkdir(parents=True)
            other.write_text(
                "mogrify renders/*.png; engine/themes/*.json; *.png; "
                "docs/media/covers/*.webp; wrong/e1*_report.json",
                encoding="utf-8")
            report = repo / "docs/report.md"
            report.write_text(
                "docs/media/evidence/body-gt/e8*.png; "
                "media/evidence/body-gt/e6/*.webp; e1*_report.json; "
                "…/x3_A_boot_*.webp", encoding="utf-8")
            usage = em.scan_usage(root, repo)
            self.assertTrue(all(row["mention"] == ["docs/report.md"]
                                for row in usage.values()), usage)

    def test_conclusion_page_figures_are_marked_live(self):
        """The five figures BODY-LINE.md shows must be the live ones, not process shots."""
        data = em.load(BODY_GT)
        line = (ROOT / "docs" / "BODY-LINE.md").read_text(encoding="utf-8")
        cited = sorted({rel for rel, entry in data["files"].items()
                        if "docs/BODY-LINE.md" in ((entry.get("used_by") or {}).get("live") or [])})
        self.assertGreaterEqual(len(cited), 5, cited)
        for rel in cited:
            self.assertIn(rel.rsplit("/", 1)[-1], line, f"{rel} is marked live but absent from BODY-LINE.md")


if __name__ == "__main__":
    unittest.main()