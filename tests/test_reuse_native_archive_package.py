"""Actual ZIP extraction and proof-only Actions metadata negative controls."""
import copy
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reuse_native_archive_package as reuse


class ReuseNativePackageTests(unittest.TestCase):
    def setUp(self):
        self.commit = "a" * 40
        self.repo = dict(id=123, full_name=reuse.REPO)
        self.workflow = dict(id=456, path=reuse.WORKFLOW)
        self.run = dict(id=100, workflow_id=456, path=reuse.WORKFLOW, event="workflow_dispatch",
                        head_branch="master", head_sha=self.commit, repository=self.repo,
                        head_repository=self.repo, status="completed", conclusion="success", run_attempt=1)
        names = dict(prepare="skipped", **{"prepare-native": "success", "check-native": "success",
                                         "validate-reuse": "skipped"}, publish="skipped")
        jobs = [dict(name=name, conclusion=conclusion, run_id=100,
                     head_sha=self.commit, status="completed") for name, conclusion in names.items()]
        self.jobs = [dict(total_count=len(jobs), jobs=jobs)]
        artifact = dict(id=300, name=reuse.ARTIFACT, size_in_bytes=456, expired=False,
                        digest="sha256:" + "b" * 64,
                        workflow_run=dict(id=100, repository_id=123, head_repository_id=123,
                                          head_sha=self.commit, head_branch="master"))
        self.artifacts = [dict(total_count=1, artifacts=[artifact])]

    def resolve(self, **kwargs):
        values = dict(repo=reuse.REPO, source_run=100, current_run=200, commit=self.commit,
                      master=self.commit, workflow=self.workflow, run=self.run,
                      jobs_pages=self.jobs, artifact_pages=self.artifacts)
        values.update(kwargs)
        return reuse.resolve(**values)

    def test_accept_exact_successful_proof_package(self):
        self.assertEqual(self.resolve(), dict(source_run=100, source_commit=self.commit, publication_commit=self.commit,
                                             artifact_id=300, artifact_sha256="b" * 64, artifact_bytes=456))
        # Fully consume multiple pages rather than trusting a truncated first page.
        jobs = self.jobs[0]["jobs"]
        self.assertEqual(self.resolve(jobs_pages=[dict(total_count=len(jobs), jobs=jobs[:2]),
                                                 dict(total_count=len(jobs), jobs=jobs[2:])])["artifact_id"], 300)

    def test_wrong_request_or_run_identity_rejected(self):
        for kwargs in (dict(repo="other/repo"), dict(source_run=200), dict(master="f" * 40),
                       dict(workflow=dict(id=456, path=".github/workflows/other.yml"))):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.resolve(**kwargs)
        for key, val in dict(id=101, event="pull_request", head_branch="feature", head_sha="f" * 40,
                             path=".github/workflows/other.yml", status="in_progress", conclusion="failure",
                             run_attempt=2, workflow_id=555, head_repository=dict(id=125, full_name="fork/repo")).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.resolve(run=dict(self.run, **{key: val}))

    def test_jobs_must_prove_successful_native_only(self):
        for key, val in (("prepare-native", "failure"), ("check-native", "skipped"), ("publish", "success"),
                         ("prepare", "success"), ("validate-reuse", "success")):
            changed = copy.deepcopy(self.jobs)
            next(j for j in changed[0]["jobs"] if j["name"] == key)["conclusion"] = val
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.resolve(jobs_pages=changed)
        for invalid in ("run_id", "head_sha", "run_attempt", "status"):
            changed = copy.deepcopy(self.jobs)
            changed[0]["jobs"][0][invalid] = 999
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.resolve(jobs_pages=changed)
        for update_count in (True, False):
            changed = copy.deepcopy(self.jobs)
            changed[0]["jobs"] = [j for j in changed[0]["jobs"] if j["name"] != "check-native"]
            if update_count:
                changed[0]["total_count"] -= 1
            with self.assertRaises(ValueError):
                self.resolve(jobs_pages=changed)

    def test_failed_checker_is_only_eligible_for_revalidation(self):
        failed = dict(self.run, conclusion="failure")
        jobs = copy.deepcopy(self.jobs)
        next(j for j in jobs[0]["jobs"] if j["name"] == "check-native")["conclusion"] = "failure"
        with self.assertRaises(ValueError):
            self.resolve(run=failed, jobs_pages=jobs)
        self.assertEqual(self.resolve(run=failed, jobs_pages=jobs,
                         revalidate_failed_check=True)["artifact_id"], 300)
        with self.assertRaises(ValueError):
            self.resolve(revalidate_failed_check=True)
        for name, conclusion in (("prepare-native", "failure"), ("check-native", "success"),
                                 ("check-native", "cancelled"), ("publish", "success"),
                                 ("validate-reuse", "success"), ("prepare", "success")):
            changed = copy.deepcopy(jobs)
            next(j for j in changed[0]["jobs"] if j["name"] == name)["conclusion"] = conclusion
            with self.subTest(name=name, conclusion=conclusion), self.assertRaises(ValueError):
                self.resolve(run=failed, jobs_pages=changed, revalidate_failed_check=True)
        for field, value in (("run_attempt", 2), ("status", "in_progress"),
                             ("head_branch", "feature"), ("conclusion", "cancelled")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.resolve(run=dict(failed, **{field:value}), jobs_pages=jobs,
                             revalidate_failed_check=True)

    def test_duplicate_expired_or_detached_artifact_rejected(self):
        for key, value in dict(id=0, expired=True, digest=None, size_in_bytes=0,
                               name="other-artifact", workflow_run=dict(id=999, head_sha=self.commit,
                               repository_id=123, head_repository_id=123, head_branch="master")).items():
            invalid = copy.deepcopy(self.artifacts)
            invalid[0]["artifacts"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.resolve(artifact_pages=invalid)
        artifact = self.artifacts[0]["artifacts"][0]
        for count in (2, 3):
            with self.assertRaises(ValueError):
                self.resolve(artifact_pages=[dict(total_count=count, artifacts=[artifact, dict(artifact, id=999)])])

    def test_ancestor_verifier_only_and_historical_metadata_bindings(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            def git(*args):
                return subprocess.check_output(["git",*args],cwd=root,stderr=subprocess.STDOUT).decode().strip()
            def put(name,text):
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(text.encode("utf-8"))
            def commit():
                git("add",".");git("commit","-m","fixture");return git("rev-parse","HEAD")
            git("init");git("config","user.name","test");git("config","user.email","test@example.invalid")
            producer="jobs:\n  prepare-native:\n    run: native\n  check-native:\n    run: verify\n"
            suffix="  validate-reuse:\n    run: old\n"
            put(reuse.WORKFLOW,producer+suffix);put("courses/n29/source.json","old source")
            put("scripts/prepare_native_archive_release.py","old verifier")
            source=commit()
            put(reuse.WORKFLOW,producer+suffix.replace("old","new"))
            put("scripts/prepare_native_archive_release.py","fixed verifier")
            pub=commit()
            reuse.verify_proof_history(root,source,pub)
            jobs=copy.deepcopy(self.jobs);artifacts=copy.deepcopy(self.artifacts)
            for job in jobs[0]["jobs"]:job["head_sha"]=source
            artifacts[0]["artifacts"][0]["workflow_run"]["head_sha"]=source
            run=dict(self.run,head_sha=source)
            got=self.resolve(commit=pub,master=pub,run=run,jobs_pages=jobs,artifact_pages=artifacts,root=root)
            self.assertEqual((got["source_commit"],got["publication_commit"]),(source,pub))
            jobs[0]["jobs"][0]["head_sha"]=pub
            with self.assertRaisesRegex(ValueError,"detached source job"):
                self.resolve(commit=pub,master=pub,run=run,jobs_pages=jobs,artifact_pages=artifacts,root=root)
            jobs[0]["jobs"][0]["head_sha"]=source
            artifacts[0]["artifacts"][0]["workflow_run"]["head_sha"]=pub
            with self.assertRaisesRegex(ValueError,"artifact is detached"):
                self.resolve(commit=pub,master=pub,run=run,jobs_pages=jobs,artifact_pages=artifacts,root=root)
            with self.assertRaisesRegex(ValueError,"not a publication ancestor"):
                reuse.verify_proof_history(root,pub,source)
            put("courses/n29/source.json","changed source")
            changed=commit()
            with self.assertRaisesRegex(ValueError,"producer or course inputs changed"):
                reuse.verify_proof_history(root,source,changed)
            git("reset","--hard",pub)
            put(reuse.WORKFLOW,producer.replace("run: native","run: modified renderer")+suffix)
            changed=commit()
            with self.assertRaisesRegex(ValueError,"producer workflow definition changed"):
                reuse.verify_proof_history(root,source,changed)
            git("reset","--hard",pub)
            put("scripts/arachne_native_render.mjs","changed renderer")
            changed=commit()
            with self.assertRaisesRegex(ValueError,"producer or course inputs changed"):
                reuse.verify_proof_history(root,source,changed)

    def test_only_exact_reviewed_scene_blob_transition(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.STDOUT).decode().strip()
            def put(name, content):
                path = root/name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8", newline="\n")
            def commit():
                git("add", ".")
                git("commit", "-m", "fixture")
                return git("rev-parse", "HEAD")
            git("init")
            git("config", "user.name", "test")
            git("config", "user.email", "test@example.invalid")
            scene = "scripts/arachne_native_detail.mjs"
            put(reuse.WORKFLOW, "jobs:\n  prepare-native:\n    run: native\n  validate-reuse:\n    run: verify\n")
            put(scene, "function used(){return 1;} function unused(){return 1;}")
            source = commit()
            old_blob = git("rev-parse", f"{source}:{scene}")
            put(scene, "function used(){return 1;} function unused(){return 2;}")
            publication = commit()
            reviewed_blob = git("rev-parse", f"{publication}:{scene}")
            # An unaudited scene change cannot pass merely by path name.
            with self.assertRaisesRegex(ValueError, "unreviewed scene blob"):
                reuse.verify_proof_history(root, source, publication, allow_reviewed_scene=True)
            with patch.object(reuse, "REVIEWED_SCENE_TRANSITIONS", {scene: (old_blob, reviewed_blob)}):
                with self.assertRaisesRegex(ValueError, "producer or course inputs changed"):
                    reuse.verify_proof_history(root, source, publication)
                reuse.verify_proof_history(root, source, publication, allow_reviewed_scene=True)
                put(scene, "function used(){return 99;} function unused(){return 2;}")
                changed = commit()
                with self.assertRaisesRegex(ValueError, "unreviewed scene blob"):
                    reuse.verify_proof_history(root, source, changed, allow_reviewed_scene=True)
                # A byte-identical blob as executable or symlink is not the
                # reviewed regular source file mode either.
                git("reset", "--hard", publication)
                git("update-index", "--chmod=+x", scene)
                git("commit", "-m", "mode")
                with self.assertRaisesRegex(ValueError, "unreviewed scene blob"):
                    reuse.verify_proof_history(root, source, git("rev-parse", "HEAD"), allow_reviewed_scene=True)
                # Proof's source itself must have the reviewed beginning blob.
                git("reset", "--hard", source)
                put(scene, "function used(){return 0;} function unused(){return 1;}")
                other_source = commit()
                put(scene, "function used(){return 1;} function unused(){return 2;}")
                other_publication = commit()
                with self.assertRaisesRegex(ValueError, "unreviewed scene blob"):
                    reuse.verify_proof_history(root, other_source, other_publication, allow_reviewed_scene=True)

    def test_exact_reviewed_runner_transition_including_new_file(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.STDOUT).decode().strip()
            def put(name, text):
                path=root/name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8", newline="\n")
            def commit():
                git("add", ".");git("commit","-m","fixture");return git("rev-parse","HEAD")
            git("init");git("config","user.name","test");git("config","user.email","test@example.invalid")
            put(reuse.WORKFLOW,"jobs:\n  prepare-native:\n    run: native\n  validate-reuse:\n    run: verify\n")
            modified="run_tests.py";added="tests/test_cache_controls.py"
            put(modified,"old runner");source=commit();old_blob=git("rev-parse",f"{source}:{modified}")
            put(modified,"new runner");put(added,"new test");base=commit()
            transitions={modified:(old_blob,git("rev-parse",f"{base}:{modified}")),
                         added:(None,git("rev-parse",f"{base}:{added}"))}
            with self.assertRaisesRegex(ValueError,"producer or course inputs changed"):
                reuse.verify_proof_history(root,source,base)
            with patch.object(reuse,"REVIEWED_RUNNER_SOURCE",source),patch.object(reuse,"REVIEWED_RUNNER_BASE",base),patch.object(reuse,"REVIEWED_RUNNER_TRANSITIONS",transitions):
                # Ordinary successful proof path, no failed-check scene exception.
                reuse.verify_proof_history(root,source,base)
                put("scripts/reuse_native_archive_package.py","verifier-only update");publication=commit()
                reuse.verify_proof_history(root,source,publication)
                for path in (modified,added,"workbench/arachne-course/archive_prefix_plan.py"):
                    put(path,"unreviewed change");bad=commit()
                    with self.assertRaisesRegex(ValueError,"producer or course inputs changed"):
                        reuse.verify_proof_history(root,source,bad)
                    git("reset","--hard",publication)
                git("update-index","--chmod=+x",added);git("commit","-m","bad mode")
                with self.assertRaisesRegex(ValueError,"unreviewed runner blob"):
                    reuse.verify_proof_history(root,source,git("rev-parse","HEAD"))
                git("reset","--hard",source);put(modified,"new runner");put(added,"new test");put("scripts/reuse_native_archive_package.py","other branch")
                other=commit()
                with self.assertRaisesRegex(ValueError,"producer or course inputs changed"):
                    reuse.verify_proof_history(root,source,other)
                with patch.object(reuse,"REVIEWED_RUNNER_SOURCE","0"*40):
                    with self.assertRaisesRegex(ValueError,"producer or course inputs changed"):
                        reuse.verify_proof_history(root,source,base)

    def test_revalidation_receipt_matches_exact_original_and_second_run(self):
        prod = dict(source_run="100", source_commit="b"*40, publication_commit=self.commit,
                    artifact_id="300", artifact_sha256="c"*64, artifact_bytes="456")
        rid = 101
        vcommit = "d"*40
        wf = dict(id=789, path=reuse.REVALIDATION_WORKFLOW)
        run = dict(self.run, id=rid, workflow_id=789, path=reuse.REVALIDATION_WORKFLOW, head_sha=vcommit)
        job = dict(name="revalidate", run_id=rid, head_sha=vcommit, run_attempt=1, status="completed", conclusion="success")
        jobs = [dict(total_count=1, jobs=[job])]
        receipt = dict(schema="bams-native-package-revalidation-v1", status="passed", source_conclusion="failure",
                       source_attempt=1, source_prepare_native="success", source_check_native="failure",
                       verifier_attempt=1, published=False, old_tag="course-native-V1", version="V2",
                       source_run="100", source_commit="b"*40, artifact_id="300", artifact_sha256="c"*64,
                       artifact_bytes="456", verifier_run="101", verifier_commit=vcommit, entry_sha256="e"*64)
        with tempfile.TemporaryDirectory() as t:
            path = Path(t)/"receipt.zip"
            def fixture(payload, name="receipt.json", extra=False):
                with zipfile.ZipFile(path,"w") as z:
                    z.writestr(name,json.dumps(payload) if isinstance(payload,dict) else payload)
                    if extra:z.writestr("other.json","{}")
                a = dict(id=901,name=reuse.REVALIDATION_ARTIFACT,size_in_bytes=path.stat().st_size,
                         expired=False,digest="sha256:"+hashlib.sha256(path.read_bytes()).hexdigest(),
                         workflow_run=dict(id=rid,head_sha=vcommit,head_branch="master",repository_id=123,head_repository_id=123))
                return [dict(total_count=1,artifacts=[a])]
            def verify(payload=receipt, metadata=None, **changes):
                args = dict(repo=reuse.REPO,revalidation_run=rid,current_run=200,commit=self.commit,master=self.commit,
                            workflow=wf,run=run,jobs_pages=jobs,artifact_pages=metadata if metadata is not None else fixture(payload),
                            source=prod,old_tag="course-native-V1",version="V2",receipt_zip=path,root=t)
                args.update(changes)
                with patch.object(reuse,"verify_proof_history") as history,patch.object(reuse.subprocess,"check_output",return_value=b"exact verifier workflow"):
                    got = reuse.resolve_revalidation(**args)
                    self.assertEqual([c.args for c in history.call_args_list],[(t,"b"*40,vcommit),(t,vcommit,self.commit)])
                    self.assertEqual(history.call_args_list[1].kwargs,{"allow_reviewed_scene":True})
                    return got
            self.assertEqual(verify()["entry_sha256"],"e"*64)
            for field,value in {"source_run":"999","source_commit":"a"*40,"artifact_id":"999","artifact_sha256":"d"*64,
                                "artifact_bytes":"999","verifier_run":"999","verifier_commit":"a"*40,"old_tag":"wrong",
                                "version":"V3","entry_sha256":"bad","published":True,"status":"failure","source_attempt":True,
                                "source_prepare_native":"failure","verifier_attempt":2}.items():
                with self.subTest(field=field),self.assertRaises(ValueError):verify(dict(receipt,**{field:value}))
            for field,value in {"conclusion":"failure","run_attempt":2,"head_branch":"other","path":reuse.WORKFLOW}.items():
                with self.subTest(field=field),self.assertRaises(ValueError):verify(run=dict(run,**{field:value}))
            for field,value in {"name":"publish","conclusion":"failure","run_id":100,"run_attempt":2,"head_sha":"a"*40}.items():
                with self.subTest(job_field=field),self.assertRaises(ValueError):verify(jobs_pages=[dict(total_count=1,jobs=[dict(job,**{field:value})])])
            for field,value in {"expired":True,"digest":"sha256:"+"a"*64,"size_in_bytes":10,"id":0,"name":"other"}.items():
                meta=fixture(receipt);meta[0]["artifacts"][0][field]=value
                with self.subTest(artifact_field=field),self.assertRaises(ValueError):verify(metadata=meta)
            with self.assertRaises(ValueError):verify(metadata=fixture(receipt,name="../receipt.json"))
            with self.assertRaises(ValueError):verify(metadata=fixture(receipt,extra=True))
            with self.assertRaises(ValueError):verify(metadata=fixture(json.dumps(receipt)[:-1]+',"published":false}'))

    def zip_fixture(self, folder, extra=()):
        path = Path(folder) / "input.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("originals/", "")
            z.writestr("originals/final.arcd", b"archive")
            z.writestr("preview/native/capture.json", b"proof")
            z.writestr("package/index.html", b"real package")
            z.writestr("entry.json", b"{}")
            for name, contents in extra:
                # ZipInfo normalizes backslashes on Windows. Preserve the raw
                # member name in both ZIP headers to exercise the reader.
                if isinstance(name, str) and "\\" in name:
                    member = zipfile.ZipInfo(name)
                    member.filename = name
                    name = member
                z.writestr(name, contents)
        return path, path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest()

    def test_real_zip_dirs_and_bytes_preserved(self):
        with tempfile.TemporaryDirectory() as t:
            path, size, sha = self.zip_fixture(t)
            out = Path(t) / "stage"
            reuse.extract(path, out, size, sha)
            self.assertEqual((out / "originals/final.arcd").read_bytes(), b"archive")
            self.assertEqual((out / "preview/native/capture.json").read_bytes(), b"proof")
            self.assertEqual((out / "package/index.html").read_bytes(), b"real package")

    def test_reject_malformed_zip_and_digest(self):
        symlink = zipfile.ZipInfo("preview/link");symlink.create_system=3
        symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
        for extra in ("../outside", "/absolute", "package/../evil", "preview\\escape",
                      "package/C:drive", "package/INDEX.html", "other/file", symlink):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as t:
                path,size,sha = self.zip_fixture(t,[(extra,b"bad")])
                with self.assertRaises(ValueError):
                    reuse.extract(path, Path(t) / "stage",size,sha)
        with tempfile.TemporaryDirectory() as t:
            path,size,sha = self.zip_fixture(t)
            for s,d in ((size+1,sha),(size,"f"*64)):
                with self.assertRaises(ValueError):
                    reuse.extract(path, Path(t) / "stage",s,d)
            with patch.object(reuse,"MAX_UNPACKED",1), self.assertRaises(ValueError):
                reuse.extract(path, Path(t) / "stage",size,sha)


if __name__ == "__main__":
    unittest.main()
