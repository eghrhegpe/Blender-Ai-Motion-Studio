"""Full navigation is optional, digest-bound and never substitutes short timing."""
import copy
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import arachne_full_player as player
import arachne_release_index as index
import site_build
import course_attribution

def j(obj):
    return json.dumps(obj, ensure_ascii=False).encode()

def digest(raw):
    return sha256(raw).hexdigest()


def fixture(scene="n19", annex=False):
    steps = []
    frames = []
    for i in range(2):
        name = f"part{i + 1}"
        steps.append({"node": i, "name": name, "chapter": i+1, "chapterTitle": f"章{i+1}",
                      "params": {"name": name, "shape": "cube", "size": [1, 2, 3]},
                      "gui": {"status": "candidate-not-executed", "menu": None},
                      "teaching": {"perPartReplayVerified": True, "status": "candidate-not-executed",
                                   "singlePartCLI": {"shell": f"arachne example-{i+1}"}}})
        frames.append({"step": i+1, "visible": i+1, "name": name, "node": i,
                       "glassApplied": False, "hasHistoricalKeys": False})
    glass = None
    if annex:
        glass = {"kind": "material-transform-not-native-part-add", "chapter": 3,
                 "chapterTitle": "材质派生", "status": "GUI 未核验", "nodeIndices": [0, 1],
                 "opaqueMaterial": {}, "derivedMaterial": {}}
        frames.append({"step": 3, "visible": 2, "name": "材质派生", "node": None,
                       "glassApplied": True, "hasHistoricalKeys": False})
    total = len(frames)
    steps_obj = {"schema":"arachne-full-derived-v1", "scene":scene, "sourceArchive":{"sha256":"a"*64},
                 "coordinateFrame":"Y-up", "perPartReplayVerified": True, "steps":steps, "glassAnnex":glass,
                 "chapters":[{"index":i, "title":f"章{i}", "chapterCue":"", "partCount":int(i>0),
                              "endPartCount":i} for i in range(3)]}
    movie = b"fixture"
    video = {"file": f"{scene}-full-landscape.mp4", "bytes":len(movie), "sha256":digest(movie)}
    manifest = {"schema":"arachne-native-v8-merged-v1", "scene":scene, "layout":"landscape", "mode":"full",
                "source":{"archiveSha256":"a"*64, "stepsSha256":digest(j(steps_obj))}, "complete":True, "video":video,
                "totalSteps":total, "renderedSteps":total, "fps":24, "encodedFrameCount":total*24,
                "width":1280, "height":720, "frames":frames}
    tag=f"arachne-full-v8-{scene}-landscape-{'b'*40}"
    row={"scene":scene,"format":"landscape","video":video,"tag":tag,"url":f"{index.GITHUB}/releases/tag/{tag}",
         "sourceArchiveSha256":"a"*64,"sourceCommit":"b"*40,
         "totalSteps":total,"durationSeconds":total,"fps":24,"width":1280,"height":720,
         "manifestSHA256":digest(j(manifest)),"releaseId":1}
    return row, manifest, steps_obj, movie


class FullPlayerTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "optional Node runtime for JS event contract")
    def test_js_event_contract(self):
        subprocess.run(["node", str(ROOT / "tests/arachne_full_player_runtime.cjs")],
                       check=True, capture_output=True, timeout=30)

    def write(self, folder, row, manifest, steps):
        pp=folder/"frame-manifest.json"; ss=folder/"steps.json"
        pp.write_bytes(j(manifest)); ss.write_bytes(j(steps))
        return pp, ss

    def test_verified_projection_and_annex(self):
        for has in (False, True):
            with self.subTest(annex=has), tempfile.TemporaryDirectory() as d:
                r,m,s,_=fixture("n21" if has else "n19",has); pp,ss=self.write(Path(d),r,m,s)
                n=player.navigation(r,pp,ss)
                self.assertEqual(n["totalSteps"],len(n["parts"]))
                self.assertEqual(n["timing"]["introFrameCount"],0)
                self.assertEqual(n["timing"]["steps"][0],dict(step=1,startFrame=0,endFrame=24))
                self.assertEqual(len(n["chapters"]),3 if has else 2)
                self.assertEqual(n["chapters"][1]["start"],1)
                self.assertEqual(n["parts"][0]["params"]["size"],[1,2,3])
                self.assertFalse("keys" in n["parts"][0]["gui"])
                self.assertEqual(n["parts"][-1].get("annex",False),has)

    def test_tamper_rejected_even_when_self_rehashed(self):
        for case in ("bytes", "order", "time", "chapter", "gui", "wrong-video"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as d:
                r,m,s,_=fixture()
                if case=="order":m["frames"].reverse()
                if case=="time":m["encodedFrameCount"]-=1
                if case=="chapter":s["chapters"][2]["endPartCount"]=1
                if case=="gui":s["steps"][0]["gui"]["keys"]=["fake"]
                if case=="wrong-video":m["video"]["file"]="preview.mp4";r["video"]=copy.deepcopy(r["video"]);r["video"]["file"]="full.mp4"
                if case!="bytes":
                    m["source"]["stepsSha256"]=digest(j(s));r["manifestSHA256"]=digest(j(m))
                else:s["steps"].reverse()
                pp,ss=self.write(Path(d),r,m,s)
                with self.assertRaises(ValueError):player.navigation(r,pp,ss)

    def test_directed_projection_and_duplicate_capture_guards(self):
        for case in ("ok", "identity", "gap", "intro", "duration", "visible", "false_gui", "index_schema", "index_count", "proof_only", "missing_eligible"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as d:
                r,m,s,_=fixture()
                first,second=m["frames"]
                m.update(schema="arachne-native-v8-directed-merged-v1", publicReleaseEligible=True,
                         range={"start":1,"end":2}, introFrameCount=12,
                         introFrames=[{"startFrame":0,"endFrame":12}],
                         encodedFrameCount=54, durationSeconds=54/24,
                         renderedDistinctStates=2, frameCount=3,
                         frames=[dict(first,startFrame=12,endFrame=24),
                                 dict(first,startFrame=24,endFrame=48),
                                 dict(second,startFrame=48,endFrame=54)])
                r.update(durationSeconds=54/24, timingSchema=m["schema"], encodedFrameCount=54)
                if case=="identity": m["frames"][1]["name"]="wrong"
                if case=="gap": m["frames"][1]["startFrame"]+=1
                if case=="intro": m["introFrames"][0]["step"]=1
                if case=="duration": r["durationSeconds"]=2
                if case=="visible": m["frames"][1]["visible"]=2
                if case=="false_gui": m["frames"][1]["hasHistoricalKeys"]=True
                if case=="index_schema": r.pop("timingSchema")
                if case=="index_count": r["encodedFrameCount"]=55
                if case=="proof_only": m["publicReleaseEligible"]=False
                if case=="missing_eligible": m.pop("publicReleaseEligible")
                r["manifestSHA256"]=digest(j(m))
                pp,ss=self.write(Path(d),r,m,s)
                if case!="ok":
                    with self.assertRaises(ValueError): player.navigation(r,pp,ss)
                else:
                    n=player.navigation(r,pp,ss)
                    self.assertEqual(n["observationRates"],[1,1])
                    self.assertEqual(n["timing"]["introFrameCount"],12)
                    self.assertEqual(n["timing"]["sourceSchema"],m["schema"])
                    self.assertEqual(n["timing"]["steps"],[
                        dict(step=1,startFrame=12,endFrame=48),
                        dict(step=2,startFrame=48,endFrame=54)])
                    self.assertEqual(n["totalSteps"],2)

    def test_directed_preferred_over_legacy_portrait_without_false_format_sync(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            r,m,s,movie=fixture()
            video=folder/"movie.mp4";video.write_bytes(movie)
            def entry(row, manifest):
                row=dict(row,manifestSHA256=digest(j(manifest)))
                pp,ss=self.write(folder,row,manifest,s)
                nav=player.navigation(row,pp,ss)
                return {"row":row,"mirror":video,"navigation":nav,
                        "download":row["url"],"out":"arachne/full/"+row["format"]+".mp4"}
            portrait=entry(dict(r,format="portrait",width=720,height=1280),
                           dict(m,layout="portrait",width=720,height=1280))
            first,second=m["frames"]
            directed=dict(m,schema="arachne-native-v8-directed-merged-v1",publicReleaseEligible=True,
                          range={"start":1,"end":2},introFrameCount=0,introFrames=[],
                          encodedFrameCount=36,durationSeconds=1.5,renderedDistinctStates=2,frameCount=2,
                          frames=[dict(first,startFrame=0,endFrame=30),dict(second,startFrame=30,endFrame=36)])
            landscape=entry(dict(r,timingSchema=directed["schema"],encodedFrameCount=36,durationSeconds=1.5),directed)
            landscape["observation"]={"plan":{}}  # defensive: no second acceleration on a directed film
            def data(entries):
                outputs=player.build_player({"id":"n19","title":"fixture"},entries)
                code=outputs["arachne/full/n19-data.js"].decode()
                return json.loads(code.split(" = ",1)[1].rstrip(";\n"))
            got=data([portrait,landscape])
            self.assertEqual(got["defaultFormat"],"landscape")
            self.assertEqual(set(got["formats"]),{"landscape"})
            self.assertNotIn("observation",got)
            html=player.build_player({"id":"n19","title":"fixture"},[portrait,landscape])["arachne/full/n19.html"].decode()
            self.assertNotIn('id="observe"',html)
            self.assertIn('id="observeInfo"',html)
            # Unavailable/rejected directed navigation does not hide a valid legacy portrait.
            bad=dict(landscape,navigation=None)
            self.assertEqual(data([portrait,bad])["defaultFormat"],"portrait")

    def test_stage_stale_navigation_never_hides_retained_mp4(self):
        r,m,s,movie=fixture()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);assets=root/"assets";dest=assets/r["tag"];dest.mkdir(parents=True)
            videos=dest/r["video"]["file"];videos.write_bytes(movie)
            payloads={"frame-manifest.json":j(m),"steps.json":j(s),r["video"]["file"]:movie}
            base=f"{index.GITHUB}/releases/download/{r['tag']}/"
            def asset(name,raw):
                return {"name":name,"state":"uploaded","size":len(raw),"digest":"sha256:"+digest(raw),
                        "browser_download_url":base+name}
            release={"id":1,"draft":False,"tag_name":r["tag"],"html_url":r["url"],
                     "assets":[asset(k,v) for k,v in payloads.items()]}
            def fetch(url):
                if "/releases/tags/" in url:return io.BytesIO(j(release))
                return io.BytesIO(payloads[url.rsplit("/",1)[1]])
            with patch.object(index,"read_index",return_value=[r]),patch.object(index,"open_public",side_effect=fetch):
                index.stage(ROOT,assets)
                entry=index.inspect(ROOT,[{"id":"n19"}],assets)["n19"][0]
                self.assertEqual(entry["mirror"],videos);self.assertIsNotNone(entry["navigation"])
                (dest/"steps.json").write_bytes(b"bad")
                entry=index.inspect(ROOT,[{"id":"n19"}],assets)["n19"][0]
                self.assertEqual(entry["mirror"],videos);self.assertIsNone(entry["navigation"])
                index.stage(ROOT,assets)  # rebind exact metadata
                release["assets"]=[a for a in release["assets"] if a["name"]!="steps.json"]
                index.stage(ROOT,assets)
                entry=index.inspect(ROOT,[{"id":"n19"}],assets)["n19"][0]
                self.assertEqual(entry["mirror"],videos);self.assertIsNone(entry["navigation"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "media tools required")
    def test_directed_gallery_one_actual_frame_zero_for_all_page_surfaces(self):
        r,m,s,_=fixture()
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);video=folder/"movie.mp4";cover=folder/"cover-frame0.png"
            subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",
                            "color=c=navy:s=1280x720:r=24:d=5","-c:v","libx264","-threads","1",
                            "-pix_fmt","yuv420p",str(video)],check=True,timeout=45)
            subprocess.run(["ffmpeg","-nostdin","-v","error","-threads","1","-i",str(video),
                            "-frames:v","1","-threads","1",str(cover)],check=True,timeout=30)
            cover_record={"file":"cover-frame0.png","sha256":digest(cover.read_bytes()),"bytes":cover.stat().st_size,
                          "width":1280,"height":720,"frame":0}
            r["video"].update(sha256=digest(video.read_bytes()),bytes=video.stat().st_size)
            m["video"]=copy.deepcopy(r["video"])
            m.update(schema="arachne-native-v8-directed-merged-v1",publicReleaseEligible=True,
                range={"start":1,"end":2},introFrameCount=72,introFrames=[{"startFrame":0,"endFrame":72}],
                encodedFrameCount=120,durationSeconds=5,renderedDistinctStates=2,frameCount=2,
                frames=[dict(f,startFrame=72+i*24,endFrame=96+i*24) for i,f in enumerate(m["frames"])],
                introProof={"coverFrame":0,"coverSha256":cover_record["sha256"]})
            r.update(timingSchema=m["schema"],encodedFrameCount=120,durationSeconds=5,
                     introFrameCount=72,bodyFrameCount=48,productionProofSHA256="c"*64,cover=cover_record)
            r["manifestSHA256"]=digest(j(m));pp,ss=self.write(folder,r,m,s)
            nav=player.navigation(r,pp,ss)
            for changed in (dict(r,bodyFrameCount=47),dict(r,cover={**cover_record,"sha256":"d"*64})):
                with self.assertRaisesRegex(ValueError,"intro/cover"):
                    player.navigation(changed,pp,ss)
            entry={"row":r,"mirror":video,"navigation":nav,"out":"arachne/full/n19-landscape.mp4",
                   "download":r["url"],"cover":cover,"coverOut":"arachne/full/n19-landscape-cover-frame0.png"}
            with patch("arachne_release_index.inspect",return_value={"n19":[entry],"n20":[],"n21":[]}):
                files=site_build.build(ROOT,use_releases=False)
            self.assertEqual(files[entry["coverOut"]],cover.read_bytes())
            self.assertIn(b'poster="n19-landscape-cover-frame0.png"',files["arachne/full/n19.html"])
            self.assertIn(b'poster="../full/n19-landscape-cover-frame0.png"',files["arachne/n19/index.html"])
            self.assertIn(b'src="../full/n19-landscape-cover-frame0.png"',files["arachne/n19/index.html"])
            detail=files["arachne/n19/index.html"].decode()
            self.assertLess(detail.index("n19-landscape-cover-frame0.png"),detail.index("历史阶段导览与跟练"))
            self.assertIn('embed.html',detail)
            self.assertIn(b'src="full/n19-landscape-cover-frame0.png"',files["arachne/index.html"])
            card=next(piece for piece in files["courses/index.html"].decode().split('<article')
                      if 'arachne/n19/index.html' in piece).split('</article>',1)[0]
            self.assertIn('src="../arachne/full/n19-landscape-cover-frame0.png"',card)
            self.assertNotIn('cover.webp',card)

    def test_generated_page_separate_from_archived_short_player(self):
        r,m,s,movie=fixture()
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);pp,ss=self.write(folder,r,m,s)
            vid=folder/"movie.mp4";vid.write_bytes(movie)
            entry={"row":r,"mirror":vid,"navigation":player.navigation(r,pp,ss),
                   "out":"arachne/full/n19-landscape.mp4","download":r["url"]}
            credits=course_attribution.load(ROOT,course_attribution.ids_for_root(ROOT))["n19"]
            outputs=player.build_player({"id":"n19","title":"雨夜书店"},[entry],attribution=credits)
            html=outputs["arachne/full/n19.html"].decode()
            self.assertIn("完整画幅",html);self.assertIn("第",html)
            self.assertIn('href="../scene-theme.css"',html)
            self.assertIn('src="native-route.js"',html)
            self.assertIn("创建：Dot（协同） · 模型未登记",html)
            self.assertIn('src="n19-landscape.mp4"',html);self.assertNotIn('data-format="portrait"',html)
            with patch("arachne_release_index.inspect",return_value={"n19":[entry],"n20":[],"n21":[]}):
                result=site_build.build(ROOT,use_releases=False)
            self.assertEqual(result["arachne/full/n19.html"],outputs["arachne/full/n19.html"])
            self.assertIn(b'../full/n19.html',result["arachne/n19/index.html"])
            catalog = result["courses/index.html"].decode()
            card = next(piece for piece in catalog.split('<article') if 'arachne/n19/index.html' in piece).split('</article>',1)[0]
            self.assertIn("完整逐件回放",card)
            self.assertIn("<li>2 章</li>",card)  # verified navigation, not archived 13 chapters
            self.assertNotIn("38.5 秒",card)

            self.assertEqual(result["arachne/full/n19-landscape.mp4"],movie)
            for scene in ("n19","n20","n21"):
                for name in ("player.html","player.js","lesson-steps.js","portrait.mp4","landscape.mp4","source.zip","scene.arcd"):
                    path=f"{index.BASE}/{scene}/{name}"
                    self.assertEqual(result[path],(ROOT/path).read_bytes())


if __name__=="__main__":unittest.main()
