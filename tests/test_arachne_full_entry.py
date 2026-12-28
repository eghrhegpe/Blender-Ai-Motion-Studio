"""Full film listing never replaces the archived short film player."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import io
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import arachne_release_index as full
import site_build

WORK = json.loads((ROOT / full.BASE / "catalog.json").read_text(encoding="utf-8"))["works"][0]


def row_fixture():
    # No actual release creation; only mocked verified metadata in isolated tests.
    commit = "a"*40
    tag = f"arachne-full-v8-n19-landscape-{commit}"
    fake_mp4 = b"test-only payload, not a public release"
    row = {"scene":"n19", "format":"landscape", "sourceCommit":commit,
           "tag":tag, "url":f"{full.GITHUB}/releases/tag/{tag}",
           "sourceZipSha256":WORK["files"]["source.zip"]["sha256"],
           "sourceArchiveSha256":WORK["files"]["scene.arcd"]["sha256"],
           "sourceTutorialZipSha256":WORK["files"]["tutorial.zip"]["sha256"],
           "video":{"file":"n19-full-landscape.mp4","bytes":len(fake_mp4),"sha256":hashlib.sha256(fake_mp4).hexdigest()},
           "totalSteps":829,"renderedSteps":829,"durationSeconds":829.0,"fps":24,"width":1280,"height":720,
           "complete":True,"publicationVerified":True,"releaseId":123}
    return row, fake_mp4


def release_fixture(row):
    return {"id":123,"draft":False,"tag_name":row["tag"],"html_url":row["url"],
            "assets":[{"name":row["video"]["file"],"state":"uploaded","size":row["video"]["bytes"],
                       "digest":"sha256:"+row["video"]["sha256"],
                       "browser_download_url":f"{full.GITHUB}/releases/download/{row['tag']}/{row['video']['file']}"}]}


class FullEntryTest(unittest.TestCase):
    def fixture(self,tmp,row):
        root=Path(tmp)/"root"
        dest=root/full.BASE/"n19"
        dest.mkdir(parents=True)
        shutil.copyfile(ROOT/full.BASE/"n19/source.zip",dest/"source.zip")
        (root/full.BASE/"catalog.json").write_text(json.dumps({"schema":1,"works":[WORK]}))
        index=root/full.INDEX
        index.write_text(json.dumps({"schema":1,"releases":[row]}))
        assets=Path(tmp)/"assets"
        folder=assets/row["tag"]
        folder.mkdir(parents=True)
        return root,index,assets,folder

    def test_canonical_gallery_projection_rejects_dual_registry(self):
        import releases_index as ri
        row,_=row_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root,index,_,_=self.fixture(tmp,row)
            ri.write_index(root/ri.INDEX,{"schema":2,"releases":[],"arachne_full":[row]})
            with self.assertRaisesRegex(ValueError,"dual live"):
                full.read_index(root,[WORK])
            # Missing typed key must not switch production back to a retired index.
            ri.write_index(root/ri.INDEX,{"schema":2,"releases":[]})
            with self.assertRaisesRegex(ValueError,"dual live"):
                full.read_index(root,[WORK])
            ri.write_index(root/ri.INDEX,{"schema":2,"releases":[],"arachne_full":[row]})
            index.unlink()
            self.assertEqual(full.read_index(root,[WORK]),[row])
            with self.assertRaisesRegex(ValueError,"duplicate"):
                ri.validate_index({"schema":2,"releases":[],"arachne_full":[row,row]})
            changed={**row,"sourceZipSha256":"b"*64}
            ri.write_index(root/ri.INDEX,{"schema":2,"releases":[],"arachne_full":[changed]})
            self.assertEqual(full.read_index(root,[WORK]),[])

    def test_registration_reuses_only_verified_public_release_and_is_idempotent(self):
        import releases_index as ri
        import migrate_artifact_releases as migration
        row,_=row_fixture()
        portrait=copy.deepcopy(row)
        portrait["format"]="portrait"
        portrait["tag"]=row["tag"].replace("-landscape-","-portrait-")
        portrait["url"]=f"{full.GITHUB}/releases/tag/{portrait['tag']}"
        portrait["video"]["file"]="n19-full-portrait.mp4"
        portrait["width"],portrait["height"]=720,1280
        with tempfile.TemporaryDirectory() as tmp:
            root,legacy,_,_=self.fixture(tmp,row)
            legacy.unlink()
            index=root/ri.INDEX
            ri.write_index(index,{"schema":2,"releases":[],"artifacts":[],"arachne_full":[]})
            releases={r["tag"]:release_fixture(r) for r in (row,portrait)}
            with patch.object(migration,"api",side_effect=lambda tag: releases.get(tag)):
                migration.register_gallery(root,row)
                first=index.read_bytes()
                migration.register_gallery(root,row)
                self.assertEqual(index.read_bytes(),first)
                migration.register_gallery(root,portrait)
                self.assertEqual(ri.load_index(index)["artifacts"],[])
                self.assertEqual(ri.load_index(index)["releases"],[])
                self.assertEqual(full.read_index(root,[WORK]),[row,portrait])
                changed={**row,"registeredAt":"different"}
                with self.assertRaisesRegex(ValueError,"existing gallery layout"):
                    migration.register_gallery(root,changed)
                releases[row["tag"]]["draft"]=True
                with self.assertRaisesRegex(ValueError,"not public"):
                    migration.register_gallery(root,row)
                self.assertEqual(full.read_index(root,[WORK]),[row,portrait])

    def test_directed_gallery_registry_uses_manifest_duration_and_compare_swap(self):
        import releases_index as ri
        import migrate_artifact_releases as migration
        row, _ = row_fixture()
        upgraded = {**row, "sourceCommit": "b"*40, "tag": row["tag"].replace("a"*40, "b"*40),
                    "timingSchema":"arachne-native-v8-directed-merged-v1",
                    "encodedFrameCount":1009, "durationSeconds":1009/24,
                    "manifestSHA256":"c"*64, "checksumManifestSHA256":"d"*64}
        upgraded["url"] = f"{full.GITHUB}/releases/tag/{upgraded['tag']}"
        live = release_fixture(upgraded)
        for file, h in (("frame-manifest.json","c"*64),("SHA256SUMS","d"*64)):
            live["assets"].append({"name":file,"digest":"sha256:"+h,"state":"uploaded","size":10,
                                   "browser_download_url":f"{full.GITHUB}/releases/download/{upgraded['tag']}/{file}"})
        with tempfile.TemporaryDirectory() as tmp:
            root, legacy, _, _ = self.fixture(tmp,row)
            legacy.unlink()
            idx = root/ri.INDEX
            ri.write_index(idx,{"schema":2,"releases":[],"arachne_full":[row]})
            with patch.object(migration,"api",return_value=live):
                with self.assertRaisesRegex(ValueError,"explicit version migration"):
                    migration.register_gallery(root,upgraded)
                with self.assertRaisesRegex(ValueError,"explicit version migration"):
                    migration.register_gallery(root,upgraded,expected_previous_tag="wrong")
                migration.register_gallery(root,upgraded,expected_previous_tag=row["tag"])
                self.assertEqual(full.read_index(root,[WORK]),[upgraded])
                self.assertEqual(ri.load_index(idx)["arachne_full"],[upgraded])
            for changed in ({"durationSeconds":829}, {"encodedFrameCount":0}, {"timingSchema":"fake"},
                            {"manifestSHA256":"wrong"}):
                with self.assertRaises(ValueError):
                    ri.validate_index({"schema":2,"releases":[],"arachne_full":[{**upgraded,**changed}]})

    def test_directed_production_cover_public_identity_and_staged_bytes(self):
        import releases_index as ri
        from PIL import Image
        row, payload = row_fixture()
        buf = io.BytesIO()
        Image.new("RGB", (1280,720), "navy").save(buf, "PNG")
        png = buf.getvalue()
        record = {"file":"cover-frame0.png", "sha256":hashlib.sha256(png).hexdigest(),
                  "bytes":len(png), "width":1280, "height":720, "frame":0}
        row.update(timingSchema=ri.DIRECTED_MERGED, encodedFrameCount=1009, durationSeconds=1009/24,
                   introFrameCount=72, bodyFrameCount=937, productionProofSHA256="e"*64,
                   manifestSHA256="c"*64, checksumManifestSHA256="d"*64, cover=record)
        idx={"schema":2,"releases":[],"arachne_full":[row]}
        ri.validate_index(idx)
        for missing in ("cover","introFrameCount","bodyFrameCount","productionProofSHA256"):
            changed=copy.deepcopy(idx);changed["arachne_full"][0].pop(missing)
            with self.subTest(missing=missing), self.assertRaisesRegex(ValueError,"production"):
                ri.validate_index(changed)
        for key,bad in (("frame",1),("width",1200),("sha256","fake"),("bytes",0),("file","poster.png")):
            changed=copy.deepcopy(idx);changed["arachne_full"][0]["cover"][key]=bad
            with self.subTest(key=key), self.assertRaisesRegex(ValueError,"production"):
                ri.validate_index(changed)
        release=release_fixture(row)
        for name,digest,size in (("frame-manifest.json","c"*64,10),("SHA256SUMS","d"*64,10),
                                 ("production-proof.json","e"*64,10),(record["file"],record["sha256"],record["bytes"])):
            release["assets"].append({"name":name,"digest":"sha256:"+digest,"state":"uploaded","size":size,
                "browser_download_url":f"{full.GITHUB}/releases/download/{row['tag']}/{name}"})
        receipt=full.validate_public(row,release)
        self.assertEqual(receipt["coverSha256"],record["sha256"])
        for name in (record["file"], "production-proof.json"):
            for field,bad in (("digest","sha256:"+"a"*64),("browser_download_url","https://example.com/wrong"),("size",0)):
                broken=copy.deepcopy(release)
                asset=next(a for a in broken["assets"] if a["name"]==name)
                asset[field]=bad
                with self.subTest(name=name,field=field), self.assertRaises(ValueError):
                    full.validate_public(row,broken)
        with tempfile.TemporaryDirectory() as tmp:
            root,legacy,assets,folder=self.fixture(tmp,row)
            legacy.unlink();ri.write_index(root/ri.INDEX,idx)
            def fetch(url):
                if "/releases/tags/" in url: return io.BytesIO(json.dumps(release).encode())
                if url.endswith(record["file"]): return io.BytesIO(png)
                raise OSError("temporary MP4 transfer failure")
            # When a real transfer fails, the verified cover remains useful
            # for a download-only Release.
            with patch.object(full,"open_public",side_effect=fetch):
                full.stage(root,assets)
            entry=full.inspect(root,[WORK],assets)["n19"][0]
            self.assertIsNone(entry["mirror"])
            self.assertEqual(entry["cover"].read_bytes(),png)
            self.assertEqual(entry["coverOut"],"arachne/full/n19-landscape-cover-frame0.png")
            # The directory and detail must show exactly the same verified frame,
            # even when full video download or chapter metadata is unavailable.
            for mirrored in (False, True):
                if mirrored:
                    vid=folder/row["video"]["file"]
                    vid.write_bytes(payload)
                    chosen={**entry,"mirror":vid}
                else:
                    chosen=entry
                with patch("arachne_release_index.inspect",return_value={"n19":[chosen],"n20":[],"n21":[]}):
                    pages=site_build.build(ROOT,use_releases=False)
                detail=pages["arachne/n19/index.html"].decode()
                card=pages["courses/index.html"].decode()
                self.assertIn('src="../full/n19-landscape-cover-frame0.png"',detail)
                self.assertIn('src="../arachne/full/n19-landscape-cover-frame0.png"',card)
                self.assertEqual(pages[entry["coverOut"]],png)
                self.assertNotIn("完整逐件回放 →",detail)
                self.assertIn("逐件索引暂不可用" if mirrored else "网站镜像暂不可用",detail)
                self.assertLess(detail.index("cover-frame0.png"),detail.index("历史阶段导览与跟练"))
                self.assertNotIn("arachne/full/n19.html",pages)
            entry["cover"].write_bytes(b"wrong")
            self.assertEqual(full.inspect(root,[WORK],assets)["n19"],[])
            with patch.object(full,"open_public",side_effect=fetch):
                full.stage(root,assets)
            self.assertEqual(full.inspect(root,[WORK],assets)["n19"][0]["cover"].read_bytes(),png)
            # A failed fresh cover fetch must not preserve a stale receipt.
            (folder/record["file"]).unlink()
            def wrong(url):
                return io.BytesIO(json.dumps(release).encode()) if "/releases/tags/" in url else io.BytesIO(b"wrong")
            with patch.object(full,"open_public",side_effect=wrong):
                full.stage(root,assets)
            self.assertEqual(full.inspect(root,[WORK],assets)["n19"],[])

    def test_only_existing_publisher_writes_and_registers_the_public_gallery(self):
        full_source=(ROOT/".github/workflows/arachne-full-release.yml").read_text(encoding="utf-8")
        proof_source=(ROOT/".github/workflows/arachne-directed-preview.yml").read_text(encoding="utf-8")
        publish_source=(ROOT/".github/workflows/arachne-publish-existing.yml").read_text(encoding="utf-8")
        self.assertNotIn("contents: write",full_source)
        self.assertNotIn("gh release create",full_source)
        self.assertIn("Direct publication retired",full_source)
        self.assertNotIn("contents: write",proof_source)
        self.assertIn("require_gallery_previous",publish_source)
        self.assertIn("expectedPreviousTag",publish_source)
        self.assertIn("--expected-previous-tag",publish_source)

    def test_empty_index_no_full_promotion_original_player_unchanged(self):
        files=site_build.build(ROOT,use_releases=False)
        detail=files["arachne/n19/index.html"].decode()
        self.assertIn("完整逐件成片：尚无已核验的当前版本公开发布",detail)
        self.assertNotIn("下载完整 MP4",detail)
        self.assertNotIn("完整逐件成片",files["arachne/index.html"].decode())
        self.assertNotIn("arachne/full/n19-landscape.mp4",files)
        catalog = files["courses/index.html"].decode()
        for scene in ("n19","n20","n21"):
            card = next(piece for piece in catalog.split('<article') if f'arachne/{scene}/index.html' in piece).split('</article>',1)[0]
            self.assertIn("章节演示",card)
            self.assertNotIn("完整逐件回放",card)
            self.assertNotIn("秒</li>",card)
        for scene in ("n19","n20","n21"):
            for name in ("player.html","player.js","lesson-steps.js","portrait.mp4","landscape.mp4","source.zip","scene.arcd"):
                rel=f"{full.BASE}/{scene}/{name}"
                self.assertEqual(files[rel],(ROOT/rel).read_bytes())

    def test_staged_public_receipt_and_mirror_are_both_required_for_online_play(self):
        row,payload=row_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root,index,assets,folder=self.fixture(tmp,row)
            self.assertEqual(full.read_index(root,[WORK]),[row])
            self.assertEqual(full.inspect(root,[WORK],assets)["n19"],[])
            rec=full.validate_public(row,release_fixture(row))
            (folder/"arachne-public-release.json").write_text(json.dumps(rec))
            item=full.inspect(root,[WORK],assets)["n19"][0]
            self.assertIsNone(item["mirror"])
            self.assertIn("/releases/download/",item["download"])
            vid=folder/row["video"]["file"]
            vid.write_bytes(payload)
            ready=full.inspect(root,[WORK],assets)["n19"][0]
            self.assertEqual(ready["mirror"],vid)
            # Site-level integration with test-only mirror bytes, no actual index modified.
            with patch("arachne_release_index.inspect",return_value={"n19":[ready],"n20":[],"n21":[]}):
                files=site_build.build(ROOT,use_releases=False)
            detail=files["arachne/n19/index.html"].decode()
            self.assertIn('src="../full/n19-landscape.mp4"',detail)
            self.assertIn("完整逐件 · 横屏 · 13:49 · 829 步",detail)
            self.assertIn("下载完整 MP4",detail)
            self.assertIn("player.html",detail)
            self.assertEqual(files["arachne/full/n19-landscape.mp4"],payload)
            catalog = files["courses/index.html"].decode()
            card = next(piece for piece in catalog.split('<article') if 'arachne/n19/index.html' in piece).split('</article>',1)[0]
            self.assertIn("完整逐件视频",card)
            self.assertNotIn("完整逐件回放",card)  # no verified navigation in fixture
            self.assertNotIn("38.5 秒",card)
            for scene in ("n20","n21"):
                other = next(piece for piece in catalog.split('<article') if f'arachne/{scene}/index.html' in piece).split('</article>',1)[0]
                self.assertIn("章节演示",other)
                self.assertNotIn("完整逐件视频",other)
            self.assertEqual(files[f"{full.BASE}/n19/lesson-steps.js"],(ROOT/full.BASE/"n19/lesson-steps.js").read_bytes())
            vid.write_bytes(b"changed")
            self.assertIsNone(full.inspect(root,[WORK],assets)["n19"][0]["mirror"])

    def test_wrong_scene_tag_commit_layout_duration_and_public_flags_rejected(self):
        row,_=row_fixture()
        for key,bad in (("scene","n20"),("format","../portrait"),("sourceCommit","main"),("tag","fake"),
                        ("durationSeconds",38.5),("totalSteps",5),("renderedSteps",5),("complete",False),("publicationVerified",False)):
            with self.subTest(key=key), tempfile.TemporaryDirectory() as tmp:
                root,index,_,_=self.fixture(tmp,row)
                changed={**row,key:bad};index.write_text(json.dumps({"schema":1,"releases":[changed]}))
                with self.assertRaises(ValueError):full.read_index(root,[WORK])

    def test_stale_source_not_promoted(self):
        row,_=row_fixture()
        for key in ("sourceZipSha256","sourceArchiveSha256","sourceTutorialZipSha256"):
            with self.subTest(key=key), tempfile.TemporaryDirectory() as tmp:
                root,index,assets,_=self.fixture(tmp,row)
                changed={**row,key:"b"*64};index.write_text(json.dumps({"schema":1,"releases":[changed]}))
                self.assertEqual(full.read_index(root,[WORK]),[])
                self.assertEqual(full.inspect(root,[WORK],assets)["n19"],[])

    def test_tutorial_only_catalog_change_invalidates_full_film(self):
        row,_=row_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root,index,assets,folder=self.fixture(tmp,row)
            rec=full.validate_public(row,release_fixture(row))
            (folder/"arachne-public-release.json").write_text(json.dumps(rec))
            current=copy.deepcopy(WORK)
            current["files"]["tutorial.zip"]["sha256"]="d"*64
            # Same source.zip and scene.arcd; stale teaching recipe must not be advertised.
            self.assertEqual(full.read_index(root,[current]),[])
            self.assertEqual(full.inspect(root,[current],assets)["n19"],[])

    def test_tutorial_binding_missing_or_malformed_rejected(self):
        row,_=row_fixture()
        for bad in (None,"","bad",123):
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as tmp:
                root,index,_,_=self.fixture(tmp,row)
                changed=dict(row)
                if bad is None: changed.pop("sourceTutorialZipSha256")
                else: changed["sourceTutorialZipSha256"]=bad
                index.write_text(json.dumps({"schema":1,"releases":[changed]}))
                with self.assertRaisesRegex(ValueError,"invalid original asset SHA"):
                    full.read_index(root,[WORK])

    def test_private_or_wrong_release_metadata_not_advertised(self):
        row,_=row_fixture()
        for path in ("draft","digest","url","size"):
            with self.subTest(path=path):
                r=release_fixture(row)
                if path=="draft":r["draft"]=True
                elif path=="digest":r["assets"][0]["digest"]="sha256:"+"c"*64
                elif path=="size":r["assets"][0]["size"]+=1
                else:r["assets"][0]["browser_download_url"]="https://example.com/not-safe"
                with self.assertRaises(ValueError):full.validate_public(row,r)

    def test_pages_staging_transient_failure_and_download_fallback(self):
        row,_=row_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root,index,assets,folder=self.fixture(tmp,row)
            (folder/"arachne-public-release.json").write_text(json.dumps(full.validate_public(row,release_fixture(row))))
            with patch("arachne_release_index.open_public",side_effect=OSError("temporary network failure")):
                full.stage(root,assets)
            self.assertEqual(full.inspect(root,[WORK],assets)["n19"],[])
            def fetch(url):
                if "/releases/tags/" in url:
                    return io.BytesIO(json.dumps(release_fixture(row)).encode())
                raise OSError("temporary MP4 transfer failure")
            with patch("arachne_release_index.open_public",side_effect=fetch) as req:
                full.stage(root,assets)
                self.assertEqual(req.call_count,2)
            entry=full.inspect(root,[WORK],assets)["n19"][0]
            self.assertIsNone(entry["mirror"])
            self.assertIn("/releases/download/",entry["download"])

    def test_newer_full_film_never_evicts_another_registered_scene(self):
        # Use real current registry identities and cached exact bytes. The updated
        # N19 plus two otherwise valid old scenes exceed the retired 64 MiB cap.
        works = json.loads((ROOT/full.BASE/"catalog.json").read_text(encoding="utf-8"))["works"]
        rows=[]
        for work in works:
            cid=work["id"]
            if cid not in {"n19","n20","n21"}:
                continue
            row,_=row_fixture()
            tag=f"arachne-full-v8-{cid}-landscape-{row['sourceCommit']}"
            row.update(scene=cid,tag=tag,url=f"{full.GITHUB}/releases/tag/{tag}",
                       manifestSHA256="c"*64,
                       sourceZipSha256=work["files"]["source.zip"]["sha256"],
                       sourceArchiveSha256=work["files"]["scene.arcd"]["sha256"],
                       sourceTutorialZipSha256=work["files"]["tutorial.zip"]["sha256"])
            row["video"]["file"]=f"{cid}-full-landscape.mp4"
            rows.append(row)
        self.assertEqual({r["scene"] for r in rows}, {"n19", "n20", "n21"})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            responses = {}
            for row in rows:
                folder = root/row["tag"]
                folder.mkdir()
                video = folder/row["video"]["file"]
                with video.open("wb") as stream:
                    stream.truncate(40*1024*1024 if row["scene"]=="n19" else 18*1024*1024)
                row["video"].update(bytes=video.stat().st_size, sha256=full.file_hash(video))
                responses[f"https://api.github.com/repos/{full.REPO}/releases/tags/{row['tag']}"] = {**release_fixture(row),"id":row["releaseId"]}
            def fetch(url):
                return io.BytesIO(json.dumps(responses[url]).encode())
            def navigation(row, release, folder):
                return {"stepsSha256":"b"*64}
            with patch.object(full,"read_index",return_value=rows), \
                 patch.object(full,"open_public",side_effect=fetch), \
                 patch.object(full,"stage_navigation",side_effect=navigation) as nav:
                full.stage(ROOT, root)
                self.assertEqual(nav.call_count,3)
            for row in rows:
                folder=root/row["tag"]
                self.assertTrue(full.valid_file(folder/row["video"]["file"],row["video"]))
                proof=json.loads((folder/"arachne-public-release.json").read_text())
                self.assertEqual(proof["navigationManifestSha256"],row["manifestSHA256"])

    def test_n21_glass_annex_counts_as_separate_state(self):
        row,_=row_fixture()
        work=next(w for w in json.loads((ROOT/full.BASE/"catalog.json").read_text(encoding="utf-8"))["works"] if w["id"]=="n21")
        cid="n21";tag=f"arachne-full-v8-{cid}-landscape-{row['sourceCommit']}"
        row.update(scene=cid,tag=tag,url=f"{full.GITHUB}/releases/tag/{tag}",
                   sourceZipSha256=work["files"]["source.zip"]["sha256"],sourceArchiveSha256=work["files"]["scene.arcd"]["sha256"],
                   sourceTutorialZipSha256=work["files"]["tutorial.zip"]["sha256"],
                   totalSteps=1505,renderedSteps=1505,durationSeconds=1505.0)
        row["video"]["file"]="n21-full-landscape.mp4"
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);dest=root/full.BASE/cid;dest.mkdir(parents=True)
            shutil.copyfile(ROOT/full.BASE/cid/"source.zip",dest/"source.zip")
            index=root/full.INDEX;index.write_text(json.dumps({"schema":1,"releases":[row]}))
            self.assertEqual(full.read_index(root,[work]),[row])
            row.update(totalSteps=1504,renderedSteps=1504,durationSeconds=1504.0)
            index.write_text(json.dumps({"schema":1,"releases":[row]}))
            with self.assertRaisesRegex(ValueError,"invalid full film timing"):
                full.read_index(root,[work])

    def test_legitimate_small_full_film_not_confused_with_smoke(self):
        row,_=row_fixture()
        small={**WORK,"parts":1}
        row.update(totalSteps=1,renderedSteps=1,durationSeconds=1)
        with tempfile.TemporaryDirectory() as tmp:
            root,index,_,_=self.fixture(tmp,row)
            self.assertEqual(full.read_index(root,[small]),[row])


if __name__=="__main__":
    unittest.main()
