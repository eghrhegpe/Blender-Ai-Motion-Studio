# test-suite: unit order=11
"""Tests for the read-only incremental course-production planner."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import course_production  # noqa: E402
import release_check  # noqa: E402


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class CourseProductionPlanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        write(self.root / "studio.py", "# studio\n")
        write(self.root / "engine" / "mesh_ops.py", "# engine\n")
        catalog = {"courses": {"alpha": {}, "beta": {}, "hidden": {"hidden": True}}}
        write(self.root / "courses" / "catalog.json", json.dumps(catalog))
        for cid in ("alpha", "beta", "hidden"):
            write(self.root / f"courses/{cid}/{cid}.json", json.dumps({"title": cid}))

    def tearDown(self):
        self.tmp.cleanup()

    def index_entry(self, course, version):
        inputs = release_check.current_inputs(self.root, course)
        tag = f"course-{course}-{version}"
        return {
            "course": course, "version": version, "tag": tag,
            "release_url": f"https://github.com/o/r/releases/tag/{tag}",
            "receipt": True,
            "inputs": inputs,
            "files": {"index.html": f"https://github.com/o/r/releases/download/{tag}/index.html"},
        }

    def write_index(self, entries):
        write(self.root / "releases.index.json",
              json.dumps({"schema": 1, "releases": entries}, ensure_ascii=False))

    def test_matching_release_is_skipped_and_stale_course_gets_next_major(self):
        self.write_index([self.index_entry("alpha", "V2"), self.index_entry("beta", "V1")])
        # beta source diverges from its recorded release receipt; alpha stays reusable.
        write(self.root / "courses" / "beta" / "beta.json", json.dumps({"title": "beta", "edited": True}))
        result = course_production.plan(
            self.root,
            ["courses/alpha/alpha.json", "courses/beta/beta.json",
             "courses/hidden/hidden.json", "README.md"],
        )
        self.assertEqual(result["candidates"], ["alpha", "beta"])  # hidden excluded
        self.assertEqual(result["matrix"], [{"course": "beta", "version": "V2"}])
        self.assertEqual([item["course"] for item in result["skipped"]], ["alpha"])
        self.assertEqual(result["skipped"][0]["release"], "alpha-V2")

    def test_shared_engine_change_rebuilds_all_visible_courses_without_hidden(self):
        self.write_index([self.index_entry("alpha", "V1"), self.index_entry("beta", "V1")])
        write(self.root / "engine" / "mesh_ops.py", "# engine changed\n")
        result = course_production.plan(self.root, ["engine/mesh_ops.py"])
        self.assertTrue(result["impact"]["shared_production_changed"])
        self.assertEqual(result["candidates"], ["alpha", "beta"])
        self.assertEqual(result["matrix"], [
            {"course": "alpha", "version": "V2"},
            {"course": "beta", "version": "V2"},
        ])
        self.assertEqual(result["skipped"], [])

    def sidecar_catalog(self):
        write(self.root / "courses/catalog.json", json.dumps(
            {"schema": 2, "categories": [{"id": "test", "title": "Test"}]}))
        for cid in ("alpha", "beta", "hidden"):
            write(self.root / f"courses/{cid}/catalog-entry.json", json.dumps(
                {"category": "test", "status": "formal", "hidden": cid == "hidden"}))

    def set_alpha_mode(self, mode=None, label=None):
        row = {"category": "test", "status": "formal", "hidden": False}
        if mode is not None:
            row["presentation"] = mode
        if label:
            row["display"] = label
        write(self.root / "courses/alpha/catalog-entry.json", json.dumps(row))

    def test_presentation_specific_change_rebuilds_only_selected_course(self):
        import presentation_identity as p
        from unittest.mock import patch
        pin = "a" * 40
        write(self.root / "studio.py", f'SHARED_FILES=("tools/formal.py",)\nSHARED_PIN="{pin}"\n')
        write(self.root / "tools/formal.py", "first")
        self.sidecar_catalog()
        self.set_alpha_mode("shared")
        with patch.dict(p.VERIFIED_V8_SHA256, {pin: "b" * 64}):
            self.write_index([self.index_entry("alpha", "V1"), self.index_entry("beta", "V1")])
            # A mere metadata edit is in scope for checking but need not produce a film.
            self.set_alpha_mode("shared", "changed")
            result = course_production.plan(self.root, ["courses/alpha/catalog-entry.json"])
            self.assertEqual(result["matrix"], [])
            self.assertEqual(result["candidates"], ["alpha"])
            self.assertFalse(result["impact"]["fast_only"])
            # A new shared visual module affects only the precise opted-in course.
            write(self.root / "tools/formal.py", "second")
            result = course_production.plan(self.root, ["tools/formal.py"])
            self.assertEqual(result["matrix"], [{"course": "alpha", "version": "V2"}])
            self.assertEqual(result["impact"]["presentation_production_courses"], ["alpha"])
            # Going back to legacy also must republish. No shared dependency is hashed
            # for this current mode, including during the strict receipt check.
            self.set_alpha_mode("legacy")
            result = course_production.plan(self.root, ["courses/alpha/catalog-entry.json"])
            self.assertEqual(result["matrix"], [{"course": "alpha", "version": "V2"}])
            self.assertEqual(result["candidates"], ["alpha"])

    def test_switch_from_legacy_to_shared_and_metadata_only(self):
        import presentation_identity as p
        from unittest.mock import patch
        pin = "c" * 40
        write(self.root / "studio.py", f'SHARED_FILES=("tools/formal.py",)\nSHARED_PIN="{pin}"\n')
        write(self.root / "tools/formal.py", "first")
        self.write_index([self.index_entry("alpha", "V1"), self.index_entry("beta", "V1")])
        self.sidecar_catalog()
        self.set_alpha_mode(label="metadata")
        self.assertEqual(course_production.plan(self.root, ["courses/alpha/catalog-entry.json"])["candidates"], [])
        with patch.dict(p.VERIFIED_V8_SHA256, {pin: "d" * 64}):
            self.set_alpha_mode("shared")
            result = course_production.plan(self.root, ["courses/alpha/catalog-entry.json"])
            self.assertEqual(result["matrix"], [{"course": "alpha", "version": "V2"}])
            self.assertEqual(result["candidates"], ["alpha"])

    def test_mode_revert_cannot_reuse_an_older_matching_but_noncurrent_release(self):
        import presentation_identity as p
        from unittest.mock import patch
        pin = "e" * 40
        write(self.root / "studio.py", f'SHARED_FILES=("tools/formal.py",)\nSHARED_PIN="{pin}"\n')
        write(self.root / "tools/formal.py", "first")
        self.sidecar_catalog()
        legacy = self.index_entry("alpha", "V1")
        with patch.dict(p.VERIFIED_V8_SHA256, {pin: "f" * 64}):
            self.set_alpha_mode("shared")
            self.write_index([legacy, self.index_entry("alpha", "V2")])
            self.set_alpha_mode("legacy")
            # The full legacy inputs exactly match V1, not the currently
            # visible V2. A fresh V3 is necessary to switch presentation.
            self.assertEqual(release_check.collect(self.root, "alpha")["reusable"], "alpha-V1")
            result = course_production.plan(self.root, ["courses/alpha/catalog-entry.json"])
            self.assertEqual(result["matrix"], [{"course": "alpha", "version": "V3"}])

    def test_registered_procedural_source_is_site_only(self):
        write(self.root / "courses" / "proc" / "proc.json",
              json.dumps({"kind": "procedural", "title": "Recorded build"}))
        write(self.root / "courses" / "catalog.json",
              json.dumps({"courses": {"alpha": {}, "beta": {}, "hidden": {"hidden": True}, "proc": {}}}))
        result = course_production.plan(self.root, ["courses/proc/proc.json"])
        self.assertEqual(result["matrix"], [])
        self.assertTrue(result["impact"]["site_changed"])
        shared = course_production.plan(self.root, ["engine/mesh_ops.py"])
        self.assertNotIn("proc", shared["candidates"])

    def test_readme_only_produces_nothing(self):
        self.write_index([self.index_entry("alpha", "V1")])
        result = course_production.plan(self.root, ["README.md", "docs/SITE.md"])
        self.assertEqual(result["candidates"], [])
        self.assertEqual(result["matrix"], [])
        self.assertTrue(result["impact"]["site_changed"])

    def test_next_version_handles_minor_and_unsorted_versions(self):
        self.assertEqual(course_production.next_version([]), "V1")
        self.assertEqual(course_production.next_version(["V1", "V10", "V2.1"]), "V11")
        self.assertEqual(course_production.next_version(["V3.1"]), "V4")

    def test_github_output_emits_compact_matrix(self):
        import io
        import os
        from contextlib import redirect_stdout
        from unittest.mock import patch

        output = self.root / "gh-output.txt"
        summary = self.root / "gh-summary.md"
        args = ["--root", str(self.root), "--files", "courses/beta/beta.json",
                "--github-output", "--github-summary"]
        with patch.dict(os.environ, {"GITHUB_OUTPUT": str(output), "GITHUB_STEP_SUMMARY": str(summary)}), \
                redirect_stdout(io.StringIO()):
            rc = course_production.main(args)
        self.assertEqual(rc, 0)
        text = output.read_text(encoding="utf-8")
        self.assertIn('matrix={"include":[{"course":"beta","version":"V1"}]}', text)
        self.assertIn("count=1", text)
        self.assertIn("Courses to produce", summary.read_text(encoding="utf-8"))


    def test_first_release_pilot_never_upgrades_or_retries(self):
        import subprocess
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.write_index([])
        write(self.root / "artifacts.index.json", '{"schema":1,"artifacts":[]}')
        self.assertEqual(course_production.plan_first_releases(self.root, ("alpha", "beta", "hidden"))["matrix"],
                         [{"course": "alpha", "version": "V1"}, {"course": "beta", "version": "V1"}])
        # A tag is a reservation: even a failed/incomplete release must not become V2.
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit", "--allow-empty", "-qm", "fixture"], check=True)
        subprocess.run(["git", "-C", str(self.root), "tag", "course-beta-V1"], check=True)
        self.write_index([self.index_entry("alpha", "V1")])
        write(self.root / "engine" / "mesh_ops.py", "# changed engine")
        result = course_production.plan_first_releases(self.root, ("alpha", "beta", "hidden"))
        self.assertEqual(result["matrix"], [])
        self.assertIn("manually", result["excluded"][1]["reason"])

    def test_first_release_pilot_respects_artifact_index_and_fails_closed(self):
        import subprocess
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.write_index([])
        manifest = {"schema": 1, "artifacts": [{
            "course": "alpha", "version": "V1",
            "source": {"kind": "github-release", "repo":"owner/repo", "tag":"course-alpha-V1"},
            "assets": {name: {"size": 3, "sha256": "a" * 64} for name in ("index.html", "lesson.mp4")},
            "viewer": {"html": "index.html", "video": "lesson.mp4"},
        }]}
        write(self.root / "artifacts.index.json", json.dumps(manifest))
        result = course_production.plan_first_releases(self.root, ("alpha", "beta"))
        self.assertEqual(result["matrix"], [{"course": "beta", "version": "V1"}])
        write(self.root / "artifacts.index.json", "{}")
        with self.assertRaises(ValueError):
            course_production.plan_first_releases(self.root, ("alpha", "beta"))

    def test_daily_full_inventory_repairs_missing_stale_and_failed_tags(self):
        import subprocess
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit", "--allow-empty", "-qm", "fixture"], check=True)
        for cid in ("gamma", "delta", "failed", "experiment", "baseline", "proc", "missing"):
            write(self.root / f"courses/{cid}/{cid}.json", json.dumps({"title": cid, **({"kind":"procedural"} if cid=="proc" else {})}))
        courses = {cid: {"status":"formal","hidden":False} for cid in ("alpha","beta","gamma","delta","failed","missing","proc")}
        courses.update({"hidden":{"status":"formal","hidden":True}, "experiment":{"status":"experiment","hidden":False},
                        "baseline":{"status":"baseline","hidden":False,"superseded_by":"alpha"}})
        write(self.root/"courses/catalog.json",json.dumps({"courses":courses}))
        def complete(cid, version):
            row = self.index_entry(cid, version)
            names = ("index.html","lesson.mp4","cover.jpg","model.blend","build-inputs.json",f"{cid}-{version}-offline.zip")
            row["files"] = {name: f"https://github.com/o/r/releases/download/{row['tag']}/{name}" for name in names}
            row["assets"] = {name: {"size": 10, "sha256": "a"*64} for name in names}
            row["viewer"] = {"html":"index.html","video":"lesson.mp4","poster":"cover.jpg"}
            return row
        valid = complete("alpha", "V2")
        stale = complete("beta", "V1")
        damaged = complete("missing", "V3")
        write(self.root/"courses/beta/beta.json",'{"title":"changed source"}')
        write(self.root/"releases.index.json",json.dumps({"schema":2,"releases":[valid,stale,damaged]}))
        write(self.root/"artifacts.index.json",'{"schema":1,"artifacts":[]}')
        subprocess.run(["git","-C",str(self.root),"tag","course-failed-V1"],check=True)
        inventory = {}
        for row in (valid,stale,damaged):
            inventory[row["tag"]] = {"tag_name":row["tag"],"draft":False,
                "assets":[{"name":n,"size":10,"digest":"sha256:"+"a"*64,"state":"uploaded"} for n in row["assets"] if not (row is damaged and n=="lesson.mp4")]}
        inventory["course-failed-V2"]={"tag_name":"course-failed-V2","draft":True,"assets":[]}
        result = course_production.plan_daily(self.root, inventory)
        self.assertEqual(result["matrix"], [
            {"course":"delta","version":"V1"}, {"course":"gamma","version":"V1"},
            {"course":"beta","version":"V2"}, {"course":"failed","version":"V3"},
            {"course":"missing","version":"V4"}])
        self.assertEqual([r["course"] for r in result["skipped"]], ["alpha"])
        self.assertEqual(len(result["candidates"]), 6)
        self.assertTrue(result["remote_inventory_checked"])
        self.assertEqual(result["budget"]["plan"]["planned_courses"], 5)
        # New complete current versions must stop the next day's scan, not start a version loop.
        new = [valid]+[complete(r["course"],r["version"]) for r in result["matrix"]]
        write(self.root/"releases.index.json",json.dumps({"schema":2,"releases":new}))
        inventory = {r["tag"]: {"tag_name":r["tag"],"draft":False,
                     "assets":[{"name":n,"size":10,"state":"uploaded","digest":"sha256:"+"a"*64} for n in r["assets"]]} for r in new}
        self.assertEqual(course_production.plan_daily(self.root, inventory)["matrix"], [])
        write(self.root/"artifacts.index.json","{}")
        with self.assertRaises(ValueError):
            course_production.plan_daily(self.root,inventory)

    def test_daily_validates_every_registered_asset_and_shared_required_roles(self):
        from copy import deepcopy
        import subprocess
        import presentation_identity as p
        from unittest.mock import patch
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Test", "-c",
                        "user.email=test@example.invalid", "commit", "--allow-empty", "-qm", "fixture"],
                       check=True)
        self.sidecar_catalog()
        self.set_alpha_mode("shared")
        pin = "a" * 40
        write(self.root/"studio.py", f'SHARED_FILES=("tools/formal.py",)\nSHARED_PIN="{pin}"\n')
        write(self.root/"tools/formal.py", "shared")
        with patch.dict(p.VERIFIED_V8_SHA256, {pin: "b" * 64}):
            def complete(cid, shared=False):
                row = self.index_entry(cid, "V1")
                names = ["index.html", "lesson.mp4", "cover.jpg", "model.blend",
                         "build-inputs.json", f"{cid}-V1-offline.zip", "extra-proof.json"]
                if shared:
                    names += ["cover-source.png", "shared-render-proof.json", "silent.mp4"]
                row["files"] = {n: f"https://github.com/o/r/releases/download/{row['tag']}/{n}" for n in names}
                row["assets"] = {n: {"size": 10, "sha256": "a"*64} for n in names}
                row["viewer"] = {"html":"index.html", "video":"lesson.mp4",
                                 "poster":"cover-source.png" if shared else "cover.jpg"}
                return row
            alpha, beta = complete("alpha", True), complete("beta")
            write(self.root/"releases.index.json", json.dumps({"schema":2, "releases":[alpha, beta], "artifacts":[]}))
            inventory = {r["tag"]: {"draft":False, "assets":[
                {"name":n, "size":a["size"], "state":"uploaded", "digest":"sha256:"+a["sha256"]}
                for n,a in r["assets"].items()]} for r in (alpha,beta)}
            self.assertEqual(course_production.plan_daily(self.root, inventory)["matrix"], [])
            # Extra unregistered remote files cannot cause a version loop.
            inventory[alpha["tag"]]["assets"].append({"name":"unregistered.txt", "size":1,
                                                     "state":"uploaded", "digest":"sha256:"+"b"*64})
            self.assertEqual(course_production.plan_daily(self.root, inventory)["matrix"], [])
            for name in ("cover-source.png", "shared-render-proof.json", "silent.mp4", "extra-proof.json"):
                for fault in ("missing", "wrong_digest", "wrong_size", "not_uploaded", "duplicate"):
                    with self.subTest(name=name, fault=fault):
                        damaged = deepcopy(inventory)
                        remote = damaged[alpha["tag"]]["assets"]
                        asset = next(x for x in remote if x["name"] == name)
                        if fault == "missing":
                            remote.remove(asset)
                        elif fault == "wrong_digest":
                            asset["digest"] = "sha256:"+"c"*64
                        elif fault == "wrong_size":
                            asset["size"] += 1
                        elif fault == "not_uploaded":
                            asset["state"] = "starter"
                        else:
                            remote.append(deepcopy(asset))
                        result = course_production.plan_daily(self.root, damaged)
                        self.assertEqual(result["matrix"], [{"course":"alpha", "version":"V2"}])
                        self.assertEqual([r["course"] for r in result["skipped"]], ["beta"])
            # Legacy rows need their own registered assets too, but not shared roles.
            damaged = deepcopy(inventory)
            damaged[beta["tag"]]["assets"] = [x for x in damaged[beta["tag"]]["assets"]
                                              if x["name"] != "extra-proof.json"]
            self.assertEqual(course_production.plan_daily(self.root, damaged)["matrix"],
                             [{"course":"beta", "version":"V2"}])
            for name in ("cover-source.png", "shared-render-proof.json", "silent.mp4"):
                altered = deepcopy(alpha)
                del altered["files"][name]
                del altered["assets"][name]
                self.assertFalse(course_production.complete_release(altered))
            # Restoration is a reuse decision, not a needless version upgrade.
            self.assertEqual(course_production.plan_daily(self.root, inventory)["matrix"], [])

    def test_daily_reuses_only_sha_bound_nonproduction_driver_extension(self):
        import hashlib
        import subprocess
        from copy import deepcopy
        import course_effective_inputs as e
        before="""import argparse
cli = argparse.ArgumentParser()
cli.add_argument("action", choices=["build","pack"])
args = cli.parse_args()
def build():
    return 1
"""
        after=before.replace('["build","pack"]','["build","pack","import-source"]').replace(
            'args = cli.parse_args()',
            'cli.add_argument("--offline", action="store_true", help="import-source only: require cached source and npm packages")\n'
            'args = cli.parse_args()\n'
            'if args.offline and args.action != "import-source":\n'
            '    usage_error("--offline only applies to import-source")\n'
            'if args.action == "import-source":\n'
            '    from scripts.import_source import import_course\n'
            '    import_course(args.course, args.offline)\n'
            '    raise SystemExit(0)')
        root=self.root
        write(root/"studio.py",before)
        subprocess.run(["git","init","-q",str(root)],check=True)
        subprocess.run(["git","-C",str(root),"add","studio.py"],check=True)
        subprocess.run(["git","-C",str(root),"-c","user.name=Test","-c","user.email=test@example.invalid",
                        "commit","-qm","fixture"],check=True)
        self.sidecar_catalog()
        def complete(cid):
            row=self.index_entry(cid,"V1")
            names=("index.html","lesson.mp4","cover.jpg","model.blend","build-inputs.json",f"{cid}-V1-offline.zip")
            row["files"]={n:f"https://github.com/o/r/releases/download/{row['tag']}/{n}" for n in names}
            row["assets"]={n:{"size":10,"sha256":"a"*64} for n in names}
            row["viewer"]={"html":"index.html","video":"lesson.mp4","poster":"cover.jpg"}
            subprocess.run(["git","-C",str(root),"tag",row["tag"]],check=True)
            return row
        rows=[complete("alpha"),complete("beta")]
        inv={r["tag"]:{"draft":False,"assets":[{"name":n,"size":10,"digest":"sha256:"+"a"*64,"state":"uploaded"} for n in r["assets"]]} for r in rows}
        write(root/"releases.index.json",json.dumps({"schema":2,"releases":rows,"artifacts":[]}))
        write(root/"studio.py",after)
        self.assertNotEqual(hashlib.sha256(before.encode()).hexdigest(),hashlib.sha256(after.encode()).hexdigest())
        self.assertTrue(e.historical_pipeline_equivalent(root,after.encode(),rows[0]["tag"],rows[0]["inputs"]["pipeline_sha256"]))
        result=course_production.plan_daily(root,inv)
        self.assertEqual(result["matrix"],[])
        self.assertTrue(all("verified nonproduction CLI equivalence" in r["mode"] for r in result["decisions"]))
        # Never ignore a real production function change.
        write(root/"studio.py",after.replace("return 1","return 2"))
        self.assertEqual(len(course_production.plan_daily(root,inv)["matrix"]),2)
        write(root/"studio.py",after)
        self.assertFalse(e.historical_pipeline_equivalent(root,after.encode(),rows[0]["tag"],"0"*64))
        self.assertFalse(e.historical_pipeline_equivalent(root,after.encode(),"course-missing-V1",rows[0]["inputs"]["pipeline_sha256"]))
        # A partial CLI extension and a guard with changed semantics fail closed.
        for bad in (after.replace('choices=["build","pack","import-source"]','choices=["build","pack"]'),
                    after.replace('if args.offline and args.action != "import-source":','if args.action == "build":')):
            self.assertFalse(e.historical_pipeline_equivalent(root,bad.encode(),rows[0]["tag"],rows[0]["inputs"]["pipeline_sha256"]))

    def test_daily_inventory_invalid_metadata_is_not_a_missing_release(self):
        file = self.root/"inventory.json"
        for malformed in ({}, [], [[{"tag_name":"course-alpha-V1","draft":False,"assets":[None]}]],
                          [[{"tag_name":"course-alpha-V1","draft":False,"assets":[]}], []]):
            write(file,json.dumps(malformed))
            with self.assertRaises(ValueError):
                course_production.read_release_inventory(file)
        self.write_index([self.index_entry("alpha","V1")])
        write(self.root/"artifacts.index.json",'{"schema":1,"artifacts":[]}')
        with self.assertRaisesRegex(ValueError,"empty remote inventory"):
            course_production.plan_daily(self.root,{})

    def test_effective_dependency_projection_uses_stage_imports_and_selected_theme(self):
        import course_effective_inputs as e
        root = self.root
        for module in e.STAGES:
            write(root/f"engine/{module}.py","# stage")
        write(root/"studio.py",'import engine.render')
        write(root/"engine/render.py","import render_core")
        write(root/"engine/render_core.py","x=1")
        write(root/"engine/research_probe.py","x=1")
        write(root/"engine/viewer.js","console.log(1)")
        write(root/"engine/themes/studio.json",'{"id":"studio"}')
        write(root/"engine/themes/classroom.json",'{"id":"classroom"}')
        write(root/"engine/themes/fonts/local.ttf","font fixture")
        initial = release_check.current_inputs(root,"alpha")
        selected, mode = e.dependencies(root,"alpha",initial["engine"])
        self.assertEqual(mode,"production stage import closure")
        self.assertIn("render_core.py", selected)
        self.assertIn("viewer.js", selected)
        self.assertIn("themes/studio.json",selected)
        self.assertNotIn("themes/classroom.json",selected)
        self.assertIn("themes/fonts/local.ttf",selected)
        self.assertNotIn("research_probe.py",selected)
        write(root/"engine/research_probe.py","x=2")
        write(root/"engine/themes/classroom.json",'{"id":"classroom","label":"changed"}')
        self.assertEqual(e.fingerprint(initial,selected),e.fingerprint(release_check.current_inputs(root,"alpha"),selected))
        write(root/"engine/render_core.py","x=2")
        self.assertNotEqual(e.fingerprint(initial,selected),e.fingerprint(release_check.current_inputs(root,"alpha"),selected))
        write(root/"engine/render.py",'__import__("research_probe")')
        now=release_check.current_inputs(root,"alpha")
        self.assertEqual(set(e.dependencies(root,"alpha",now["engine"])[0]),set(now["engine"]))

    def test_first_release_pilot_excludes_procedural_and_fails_on_tag_query_error(self):
        import subprocess
        from unittest.mock import patch
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.write_index([])
        write(self.root / "artifacts.index.json", '{"schema":1,"artifacts":[]}')
        write(self.root / "courses" / "alpha" / "alpha.json", '{"kind":"procedural"}')
        result = course_production.plan_first_releases(self.root, ("alpha", "beta"))
        self.assertEqual(result["matrix"], [{"course": "beta", "version": "V1"}])
        with patch.object(course_production.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "git")):
            with self.assertRaises(subprocess.CalledProcessError):
                course_production.plan_first_releases(self.root, ("alpha", "beta"))


class BatchWorkflowContractTest(unittest.TestCase):
    def test_batch_release_uses_one_workflow_with_bounded_matrix_and_one_pages_dispatch(self):
        path = ROOT / ".github/workflows/course-production.yml"
        self.assertTrue(path.is_file(), "batch release workflow is missing")
        self.assertFalse((ROOT / ".github/workflows/course-batch-release.yml").exists(),
                         "batch release must live in the single Course production workflow entry")
        text = path.read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", text)
        self.assertIn("schedule:", text)
        self.assertIn("--first-release-pilot", text)
        self.assertIn("--daily-production", text)
        self.assertIn("--release-inventory", text)
        self.assertIn("git checkout --detach refs/remotes/origin/master", text)
        self.assertIn("ref: ${{ needs.plan.outputs.source_sha }}", text)
        self.assertIn("source_commit: ${{ needs.plan.outputs.source_sha }}", text)

        self.assertIn("Daily production result", text)
        self.assertIn("github.event_name == 'schedule'", text)
        self.assertIn('"batch-release-*"', text)
        self.assertIn("max-parallel: 2", text)
        self.assertIn("uses: ./.github/workflows/course-release.yml", text)
        self.assertIn('dispatch_pages: "false"', text)
        self.assertIn("Publish finished courses incrementally", text)
        self.assertIn('def manifest_sha(ref="master")', text)
        self.assertIn('baseline = manifest_sha(os.environ["SOURCE_SHA"])', text)
        self.assertIn("needs.rolling-pages.result != 'success'", text)
        self.assertEqual(text.count("actions/workflows/pages.yml/dispatches"), 2)
        self.assertNotIn("gh workflow run course-release.yml", text)

    def test_rolling_pages_dispatch_accepts_204_but_get_remains_strict(self):
        # Execute the actual inline Python helper without launching CI or making
        # a request. The server's dispatch success has no JSON response body.
        import ast
        import io
        import textwrap
        import urllib.request
        from unittest.mock import patch

        text = (ROOT / ".github/workflows/course-production.yml").read_text(encoding="utf-8")
        rolling = text.split("\n  rolling-pages:", 1)[1].split("\n  refresh-pages:", 1)[0]
        code = textwrap.dedent(rolling.split("python3 - <<'PY'\n", 1)[1].split("\n          PY", 1)[0])
        nodes = [node for node in ast.parse(code).body
                 if isinstance(node, ast.FunctionDef) and node.name in ("api", "dispatch_pages")]
        self.assertEqual(len(nodes), 2)
        ns = {"json": json, "urllib": urllib, "headers": {}, "repo": "owner/repo"}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "rolling-pages", "exec"), ns)

        def response(status, body):
            stream = io.BytesIO(body)
            stream.status = status
            return stream

        with patch("urllib.request.urlopen", return_value=response(204, b"")) as call:
            self.assertIsNone(ns["dispatch_pages"]())
            req = call.call_args.args[0]
            self.assertEqual(req.get_method(), "POST")
            self.assertEqual(req.full_url, "https://api.github.com/repos/owner/repo/actions/workflows/pages.yml/dispatches")
            self.assertEqual(json.loads(req.data), {"ref": "master"})
        with patch("urllib.request.urlopen", return_value=response(200, b'{"sha":"ok"}')):
            self.assertEqual(ns["api"]("/manifest"), {"sha": "ok"})
        for status, body in ((204, b""), (200, b""), (200, b"not-json")):
            with self.subTest(status=status, body=body):
                with patch("urllib.request.urlopen", return_value=response(status, body)):
                    with self.assertRaises(json.JSONDecodeError):
                        ns["api"]("/manifest")

    def test_rolling_pages_detects_registration_before_coordinator_start(self):
        import io
        import os
        import textwrap
        from unittest.mock import patch
        text = (ROOT / ".github/workflows/course-production.yml").read_text(encoding="utf-8")
        rolling = text.split("\n  rolling-pages:", 1)[1].split("\n  refresh-pages:", 1)[0]
        code = textwrap.dedent(rolling.split("python3 - <<'PY'\n", 1)[1].split("\n          PY", 1)[0])
        source_sha = "a" * 40
        env = {"GITHUB_REPOSITORY": "owner/repo", "GITHUB_RUN_ID": "42", "GH_TOKEN": "test",
               "SOURCE_SHA": source_sha, "MATRIX": json.dumps({"include": [{"course": "cup", "version": "V2"}]})}
        for changed in (False, True):
            calls = []
            def request(req, timeout):
                calls.append((req.get_method(), req.full_url))
                url = req.full_url
                if req.get_method() == "POST":
                    body, status = None, 204
                elif "contents/releases.index.json" in url:
                    body, status = {"sha": "b" * 40 if changed and url.endswith("ref=master") else "c" * 40}, 200
                elif "/jobs?" in url:
                    body, status = {"jobs": [{"name": "Release cup V2", "status": "completed", "conclusion": "success"}]}, 200
                elif "pages.yml/runs" in url:
                    body, status = {"workflow_runs": []}, 200
                else:
                    self.fail(f"Unexpected request: {url}")
                stream = io.BytesIO(json.dumps(body).encode() if body is not None else b"")
                stream.status = status
                return stream
            with self.subTest(changed=changed), patch.dict(os.environ, env), \
                    patch("urllib.request.urlopen", side_effect=request), \
                    patch("time.sleep", side_effect=AssertionError("unexpected extra watch loop")):
                exec(compile(code, "rolling-pages", "exec"), {})
            self.assertEqual(sum(method == "POST" for method, _ in calls), int(changed))
            self.assertTrue(calls[0][1].endswith("ref=" + source_sha))

    def test_rolling_pages_waits_for_all_matrix_waves(self):
        import ast
        import textwrap
        text = (ROOT / ".github/workflows/course-production.yml").read_text(encoding="utf-8")
        rolling = text.split("\n  rolling-pages:", 1)[1].split("\n  refresh-pages:", 1)[0]
        code = textwrap.dedent(rolling.split("python3 - <<'PY'\n",1)[1].split("\n          PY",1)[0])
        node = next(n for n in ast.parse(code).body if isinstance(n,ast.FunctionDef) and n.name=="batch_complete")
        ns = {"expected":["Release a V1","Release b V2","Release c V1"]}
        exec(compile(ast.Module(body=[node],type_ignores=[]),"rolling-pages","exec"),ns)
        def job(name, status="completed", conclusion="success"):
            return {"name":name,"status":status,"conclusion":conclusion}
        jobs = [job("Release a V1 / Release a V1"), job("Release b V2 / Release b V2")]
        self.assertFalse(ns["batch_complete"](jobs))
        self.assertFalse(ns["batch_complete"](jobs+[job("Release c V1 / Validate release tag")]))
        self.assertFalse(ns["batch_complete"](jobs+[job("Release c V1 / Release c V1","queued")]))
        self.assertTrue(ns["batch_complete"](jobs+[job("Release c V1 / Release c V1")]))
        self.assertTrue(ns["batch_complete"](jobs+[job("Release c V1 / Validate release tag",conclusion="failure")]))

    def test_reusable_release_can_defer_pages_dispatch_to_batch_coordinator(self):
        text = (ROOT / ".github/workflows/course-release.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_call:", text)
        self.assertIn("dispatch_pages:", text)
        self.assertIn("inputs.dispatch_pages != 'false'", text)
        self.assertIn("inputs.course == ''", text)


if __name__ == "__main__":
    unittest.main()