# test-suite: helper
"""Source packages are complete verified assets, not DSL tutorials or films."""
try:
    from .site_build_support import *
except ImportError:
    from site_build_support import *

import site_source_lessons


class SiteSourceLessonsTest(SiteBuildCase):

    def fixture(self, tmp):
        root = self.make_root(tmp)
        self.write_course(root, "chair", "斜背椅", 8)
        site = json.loads((root / "site.json").read_text())
        site.update(releases_index="releases.index.json", artifacts_index="releases.index.json",
                    practice={"title": "跟练中心"})
        (root / "site.json").write_text(json.dumps(site, ensure_ascii=False), encoding="utf-8")
        cid = "opus-park"
        pin = f"scripts/course_sources/{cid}.json"
        license_path = "workbench/benchmark-to-tutorial/LICENSE.upstream"
        for rel in (pin, license_path):
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((ROOT / rel).read_bytes())
        tag = f"course-{cid}-V1"
        assets_dir = root / "release-assets"
        folder = assets_dir / tag
        folder.mkdir(parents=True)
        raw = {
            "index.html": b'<!doctype html><title>Source viewer</title><a href="park.html">Park</a><a href="source.json">Source</a><a href="LICENSE.upstream">MIT</a>',
            "park.html": b'<!doctype html><title>Park</title><a href="index.html">Back</a><a href="audit.json">Audit</a>',
            "source.json": (root / pin).read_bytes(),
            "LICENSE.upstream": (root / license_path).read_bytes(),
            "course.json": json.dumps({"format": "source-viewer-v1", "pages": [
                {"title": "Voxel atlas", "file": "park.html", "steps": [{"title": "step"}]}
            ]}).encode(),
            "audit.json": b"{}",
        }
        raw["checksums.json"] = json.dumps({name: sha256(data).hexdigest() for name, data in raw.items()}).encode()
        for name, data in raw.items():
            (folder / name).write_bytes(data)
        row = dict(course=cid, version="V1", kind="source-viewer-v1",
                   source={"kind": "github-release", "repo": DEFAULT_REPO, "tag": tag},
                   viewer={"html": "index.html"},
                   assets={name: {"sha256": sha256(data).hexdigest(), "size": len(data)} for name, data in raw.items()},
                   attachments=sorted(set(raw) - {"index.html"}))
        index = releases_index.empty_index()
        index["artifacts"] = [row]
        (root / "releases.index.json").write_text(json.dumps(index), encoding="utf-8")
        return root, cid, assets_dir, folder, raw

    def test_source_package_is_listed_separately_and_byte_exact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, cid, assets_dir, _, raw = self.fixture(tmp)
            files = site_build.build(root, use_releases=False, release_assets=assets_dir,
                                     require_declared_assets=True)
            index = files["courses/index.html"].decode()
            self.assertIn("源码研习", index)
            self.assertIn('data-level="source"', index)
            self.assertIn('href="../source-lessons/opus-park/index.html"', index)
            self.assertIn("不提供 Blender 快捷键教学或成片", index)
            self.assertIn("<b>1</b> 门课程", index)  # only the actual DSL course
            self.assertNotIn(cid, files["practice/index.html"].decode())
            self.assertNotIn(f"courses/{cid}/index.html", files)
            self.assertNotIn(f"practice/{cid}/index.html", files)
            self.assertNotIn(f"learn/{cid}/index.html", files)
            expected = {f"source-lessons/{cid}/{name}": data for name, data in raw.items()}
            self.assertEqual({path: data for path, data in files.items()
                              if path.startswith(f"source-lessons/{cid}/")}, expected)
            receipt = json.loads(files["site-manifest.json"])
            self.assertNotIn(cid, receipt["mirror"])
            self.assertEqual(receipt["source_lessons"][cid]["state"], "ready")
            self.assertEqual(receipt["source_lessons"][cid]["pages"], 1)
            self.assertIn(f"scripts/course_sources/{cid}.json", receipt["inputs"])
            self.assertEqual(receipt["outputs"][f"source-lessons/{cid}/index.html"],
                             sha256(raw["index.html"]).hexdigest())
            self.assertIn('[data-level="source"]', files["site.css"].decode())

    def test_missing_or_altered_source_child_never_has_a_route(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, cid, assets_dir, folder, raw = self.fixture(tmp)
            for change in (None, b"altered"):
                path = folder / "park.html"
                if change is None:
                    path.unlink()
                else:
                    path.write_bytes(change)
                with self.subTest(change=change):
                    with self.assertRaisesRegex(ValueError, "源码研习完整包未通过核验"):
                        site_build.build(root, use_releases=False, release_assets=assets_dir,
                                         require_declared_assets=True)
                    files = site_build.build(root, use_releases=False, release_assets=assets_dir)
                    self.assertFalse(any(p.startswith(f"source-lessons/{cid}/") for p in files))
                    index = files["courses/index.html"].decode()
                    self.assertIn("完整包未核验", index)
                    self.assertNotIn("source-lessons/opus-park/index.html", index)
                    self.assertEqual(json.loads(files["site-manifest.json"])["source_lessons"][cid]["state"],
                                     "unavailable")
                path.write_bytes(raw["park.html"])

    def test_no_assets_and_conflicting_dsl_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, cid, _, _, _ = self.fixture(tmp)
            with self.assertRaisesRegex(ValueError, "源码研习完整包未通过核验"):
                site_build.build(root, use_releases=False, require_declared_assets=True)
            self.write_course(root, cid, "Collision", 8)
            with self.assertRaisesRegex(ValueError, "ID 冲突"):
                site_build.build(root, use_releases=False)

    def test_legacy_artifact_index_cannot_register_source_lessons(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, _, assets_dir, _, _ = self.fixture(tmp)
            canonical = root / "releases.index.json"
            doc = json.loads(canonical.read_text())
            (root / "artifacts.index.json").write_text(json.dumps({"schema": 1, "artifacts": doc["artifacts"]}))
            doc.pop("artifacts")
            canonical.write_text(json.dumps(doc))
            site = root / "site.json"
            config = json.loads(site.read_text())
            config["artifacts_index"] = "artifacts.index.json"
            site.write_text(json.dumps(config))
            with self.assertRaisesRegex(ValueError, "统一 releases.index.json"):
                site_build.build(root, use_releases=False, release_assets=assets_dir)

    def test_mirror_uses_only_registered_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, cid, assets_dir, folder, raw = self.fixture(tmp)
            # Unregistered extra file in a cache is never copied to the Pages tree.
            (folder / "not-public.txt").write_text("do not publish", encoding="utf-8")
            files = site_build.build(root, use_releases=False, release_assets=assets_dir,
                                     require_declared_assets=True)
            self.assertNotIn(f"source-lessons/{cid}/not-public.txt", files)
            # A later registered version cannot quietly fall back to V1.
            reg = root / "releases.index.json"
            doc = json.loads(reg.read_text())
            row = dict(doc["artifacts"][0], version="V2")
            row["source"] = dict(row["source"], tag=f"course-{cid}-V2")
            doc["artifacts"].append(row)
            reg.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "源码研习完整包未通过核验"):
                site_build.build(root, use_releases=False, release_assets=assets_dir,
                                 require_declared_assets=True)


if __name__ == "__main__":
    unittest.main()
