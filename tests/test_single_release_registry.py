"""The public registry is one Release source, with disjoint typed projections."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import shutil
from unittest.mock import patch
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import course_artifacts as ca
import releases_index as ri
import release_retention
import migrate_artifact_releases as migration


def row(cid="n29",version="V1"):
    return {"course":cid,"version":version,"source":{"kind":"github-release","repo":migration.REPO,"tag":ri.tag_name(cid,version)},
            "assets":{"index.html":{"size":1,"sha256":"a"*64},"lesson.mp4":{"size":2,"sha256":"b"*64}},
            "viewer":{"html":"index.html","video":"lesson.mp4"}}


class SingleRegistryTests(unittest.TestCase):
    def test_canonical_typed_reader_and_legacy_conflict(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            r=row()
            ri.write_index(root/ri.INDEX,{"schema":2,"releases":[],"artifacts":[r]})
            self.assertEqual(ca.load_public_manifest(root)["artifacts"],[r])
            e=ca.artifact_entries(ca.load_public_manifest(root))["n29"]
            self.assertEqual(e["files"]["lesson.mp4"],f"https://github.com/{migration.REPO}/releases/download/course-n29-V1/lesson.mp4")
            self.assertIn("course-n29-V1",release_retention.index_tags(root))
            (root/ca.INDEX).write_text(json.dumps({"schema":1,"artifacts":[r]}))
            with self.assertRaisesRegex(ValueError,"dual live"):
                ca.load_public_manifest(root)
            broken=row();broken["source"]={"kind":"git-branch","ref":"ci-artifacts","path":"course-n29-V1"}
            with self.assertRaisesRegex(ValueError,"GitHub Release"):
                ri.validate_index({"schema":2,"releases":[],"artifacts":[broken]})

    def test_completion_frame_and_evidence_are_same_release_but_not_mirrored_roles(self):
        r=row()
        r["viewer"]["poster"]="completion-frame.webp"
        r["assets"]["completion-frame.webp"]={"sha256":"c"*64,"size":4}
        r["assets"]["source-evidence.zip"]={"sha256":"d"*64,"size":5}
        r["attachments"]=["source-evidence.zip"]
        r["cover_provenance"]={"schema":"bams-film-frame-cover-v1","course":"n29","release":"V1",
                               "frame":317,"frame_role":"completion","sourceVideoSha256":"b"*64,
                               "width":1200,"height":675,"resize":"Pillow LANCZOS, RGB, 16:9 full-frame",
                               "coverSha256":"c"*64,"pixelSha256":"e"*64}
        ca.validate_manifest({"schema":1,"artifacts":[r]})
        with TemporaryDirectory() as tmp, patch.object(ca,"_download_release",return_value=None) as d:
            ca.stage(Path(tmp),{"schema":1,"artifacts":[r]},Path(tmp)/"mirror")
            names={a.args[2] for a in d.call_args_list}
            self.assertNotIn("source-evidence.zip",names)
            self.assertIn("completion-frame.webp",names)
        r["cover_provenance"]["sourceVideoSha256"]="f"*64
        with self.assertRaisesRegex(ValueError,"cover_provenance"):
            ca.validate_manifest({"schema":1,"artifacts":[r]})

    def test_cutover_dryrun_refused_and_public_digest_strict(self):
        r=row()
        live={"id":123,"tag_name":"course-n29-V1","draft":False,
              "assets":[{"name":k,"state":"uploaded","size":v["size"],"digest":"sha256:"+v["sha256"]}
                        for k,v in r["assets"].items()]}
        self.assertEqual(migration.verify_public(r,live),123)
        live["assets"][0]["digest"]=None
        with self.assertRaisesRegex(ValueError,"mismatch"):
            migration.verify_public(r,live)
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"receipt.json";p.write_text('{"executed":false}')
            with self.assertRaisesRegex(ValueError,"dry-run"):
                migration.cutover(Path(tmp),p)

    def test_migration_never_creates_or_promotes_a_release(self):
        r=row()
        with TemporaryDirectory() as tmp, patch.object(migration.subprocess,"run") as run:
            for remote in (None, {"tag_name":"course-n29-V1","draft":True,"assets":[]}):
                with patch.object(migration,"api",return_value=remote):
                    for execute in (False,True):
                        with self.assertRaisesRegex(ValueError,"existing public Release"):
                            migration.publish(Path(tmp),r,Path(tmp),execute,"commit")
            run.assert_not_called()

    def test_preflight_failure_blocks_all_uploads(self):
        rows=[row("n29"),row("n30")]
        with TemporaryDirectory() as tmp, patch.object(migration,"git",return_value=b"commit"), \
                patch.object(migration.ca,"load_manifest",return_value={"schema":1,"artifacts":rows}), \
                patch.object(migration,"prepare_entry",side_effect=rows), \
                patch.object(migration,"publish",side_effect=[{},ValueError("second mismatch")]) as publish:
            with self.assertRaisesRegex(ValueError,"second mismatch"):
                migration.migrate(Path(tmp),Path(tmp)/"result",execute=True)
            self.assertEqual([call.args[3] for call in publish.call_args_list],[False,False])

    def test_switch_preserves_dsl_and_retires_legacy_file(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            r=row()
            legacy={"schema":1,"artifacts":[r]}
            (root/ca.INDEX).write_text(json.dumps(legacy))
            ri.write_index(root/ri.INDEX,{"schema":2,"releases":[]})
            (root/"site.json").write_text(json.dumps({"artifacts_index":ca.INDEX,"releases_index":ri.INDEX}))
            receipt=root/"receipt.json"
            receipt.write_text(json.dumps({"executed":True,"legacy":legacy,"artifacts":[r],"gallery_legacy":None,"arachne_full":[]}))
            with patch.object(migration,"verify_public",return_value=123) as verify:
                migration.cutover(root,receipt)
            verify.assert_called_once_with(r)
            self.assertFalse((root/ca.INDEX).exists())
            self.assertEqual(ca.load_public_manifest(root)["artifacts"],[r])
            self.assertEqual(ri.load_index(root/ri.INDEX)["releases"],[])
            self.assertEqual(json.loads((root/"site.json").read_text())["artifacts_index"],ri.INDEX)

    def test_source_registration_checks_downloads_pin_and_immutable_version(self):
        from tests.test_course_artifacts import source_package, source_manifest
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "package"
            manifest = source_package(source)
            r = manifest["artifacts"][0]
            for name in ("scripts/course_sources/opus-park.json",
                         "workbench/benchmark-to-tutorial/LICENSE.upstream"):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, target)
            ri.write_index(root / ri.INDEX, {"schema":2,"releases":[],"artifacts":[]})
            with patch.object(migration, "verify_public", return_value=123), \
                    patch.object(migration, "download", side_effect=lambda tag, name:(source/name).read_bytes()), \
                    patch.object(migration, "load_bound") as load_bound:
                migration.register_existing(root, r)
                self.assertEqual(ri.load_index(root / ri.INDEX)["artifacts"], [r])
                migration.register_existing(root, r)
                (source/"park.html").write_bytes(b"<html>replacement</html>")
                with self.assertRaisesRegex(ValueError, "asset hash mismatch"):
                    migration.register_existing(root, r)
                changed = source_manifest(source)["artifacts"][0]
                with self.assertRaisesRegex(ValueError, "immutable"):
                    migration.register_existing(root, changed)
                (source/"source.json").write_text("{}")
                # Match the V2 inventory so the failure exercises the reviewed
                # source pin, rather than the independent preview role gate.
                (source/"preview.jpg").write_bytes(b"preview")
                changed = source_manifest(source)["artifacts"][0]
                changed.update(version="V2")
                changed["source"]["tag"] = "course-opus-park-V2"
                changed["viewer"]["preview"] = "preview.jpg"
                changed["attachments"].remove("preview.jpg")
                with self.assertRaisesRegex(ValueError, "reviewed pin"):
                    migration.register_existing(root, changed)
                self.assertEqual(ri.load_index(root / ri.INDEX)["artifacts"], [r])
                load_bound.assert_not_called()

    def test_blender_registration_preserves_typed_slice_and_rejects_version_collision(self):
        typed=row()
        base={"schema":2,"releases":[],"artifacts":[typed]}
        def dsl(cid):
            tag=ri.tag_name(cid,"V1")
            return {"course":cid,"version":"V1","tag":tag,"receipt":True,
                    "release_url":f"https://github.com/o/r/releases/tag/{tag}",
                    "inputs":{"course_sha256":"a"*64,"pipeline_sha256":"b"*64,"engine":{"scene.py":"c"*64}},
                    "files":{name:f"https://github.com/o/r/releases/download/{tag}/{name}" for name in ("index.html","lesson.mp4")},
                    "assets":typed["assets"],"viewer":{"html":"index.html","video":"lesson.mp4"}}
        newer=ri.upsert(base,dsl("cup"))
        self.assertEqual(newer["artifacts"],[typed])
        with self.assertRaisesRegex(ValueError,"duplicate published"):
            ri.upsert(base,dsl("n29"))
