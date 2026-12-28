# test-suite: unit
"""Native first-batch inventory uses only exact approved inputs and the single index."""
from pathlib import Path
import json
import unittest
import zipfile
import io

from scripts import native_first_batch as batch
from scripts import prepare_native_archive_first as first


class NativeFirstBatchTests(unittest.TestCase):
    def test_every_pinned_bundle_and_unbounded_matrix(self):
        all_courses = set(first.PINS)
        result = batch.plan(first.ROOT, index={"artifacts": []})
        self.assertEqual(result["planned"], len(all_courses))
        self.assertEqual({row["course"] for row in result["matrix"]["include"]}, all_courses)
        self.assertEqual(result["scanned"], len(all_courses))
        for row in result["matrix"]["include"]:
            self.assertEqual(first.course_for_tag(row["tag"]), row["course"])
            raw = first.file(first.ROOT, first.pin_for(row["course"])["bundle"]).read_bytes()
            _, _, _, events, _ = first.unpack(raw, row["course"])
            self.assertEqual(len(events), row["operations"])

    def test_skip_and_reject_unreviewed_or_duplicate(self):
        course = first.DEFAULT_COURSE
        result = batch.plan(first.ROOT, [course], index={"artifacts":[{"course":course}]})
        self.assertEqual(result["matrix"], {"include": []})
        self.assertEqual(result["skipped"][0]["course"], course)
        for source in (["not-approved"], [course,course], ["../"+course]):
            with self.assertRaises(ValueError):
                batch.plan(first.ROOT, source, index={"artifacts": []})
        for tag in ("course-"+course+"-V2", "course-not-approved-V1", "../V1"):
            with self.assertRaises(ValueError):
                first.course_for_tag(tag)

    def test_legacy_and_derived_comparison_reject_mutation(self):
        for course, pin in first.PINS.items():
            if pin["comparisonSchema"] == "canonical-v1":
                continue
            content = first.file(first.ROOT, pin["bundle"]).read_bytes()
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                blobs = {n:z.read(n) for n in z.namelist()}
            manifest = json.loads(blobs["source-manifest.json"])
            first.comparison_rows(blobs,pin,manifest)
            if pin["comparisonSchema"] == "legacy-two-way-v1":
                cmp = json.loads(blobs["checkpoint-comparison.json"])
                cmp["missingStates"] = [1]
                blobs["checkpoint-comparison.json"] = json.dumps(cmp).encode()
            else:
                hashes = json.loads(blobs["original-author-checkpoint-hashes.json"])
                hashes[0]["sha256"] = "f"*64
                blobs["original-author-checkpoint-hashes.json"] = json.dumps(hashes).encode()
            with self.assertRaises(ValueError):
                first.comparison_rows(blobs,pin,manifest)

    def test_batch_shares_producer_and_limits_only_concurrency(self):
        workflow = (first.ROOT/".github/workflows/native-first-batch.yml").read_text()
        single = (first.ROOT/".github/workflows/procedural-cover-release.yml").read_text()
        self.assertIn("max-parallel: 2", workflow)
        self.assertIn("fail-fast: false", workflow)
        self.assertIn("uses: ./.github/workflows/procedural-cover-release.yml", workflow)
        self.assertIn("batch_mode: true", workflow)
        self.assertIn("workflow_call:", single)
        self.assertIn("format('procedural-cover-package-{0}', inputs.old_tag)", single)
        self.assertIn("inputs.publish && !inputs.batch_mode", single)
        self.assertNotIn("course-n24-native-radio-V1", single)
