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
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text,encoding="utf-8")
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
