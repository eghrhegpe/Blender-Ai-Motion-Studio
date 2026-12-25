# test-suite: unit order=19
"""Runner coverage without Blender: inject results at the suite boundary."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run_tests


class RunnerTests(unittest.TestCase):
    def _change_set(self, paths, base_sha="b" * 40, merge_base="c" * 40, head="a" * 40):
        return {"requested_base": "base", "base_sha": base_sha,
                "merge_base": merge_base, "head": head,
                "changed_files": list(paths)}

    def _snapshot(self, identity="abc", head="a" * 40, dirty=False, digest="0" * 64):
        return {"head": head, "dirty": dirty,
                "dirty_files": ["dirty file.py"] if dirty else [],
                "file_hashes": {"dirty file.py": digest} if dirty else {},
                "worktree_digest": digest, "identity": identity}

    def _git(self, root, *args):
        return subprocess.run(["git", *args], cwd=str(root), check=True,
                              capture_output=True, text=True).stdout.strip()

    def exercise(self, args=(), failures=()):
        calls = []

        def run(label, command, cwd=run_tests.ROOT, required=True):
            calls.append((label, required))
            return (False if required else None) if label in failures else True

        out = StringIO()
        with (patch.object(sys, "argv", ["run_tests.py", *args]),
              patch.object(run_tests, "find_blender", return_value="fixture-blender"),
              patch.object(run_tests, "browser_launch_options", return_value={}),
              patch.object(run_tests, "run", side_effect=run),
              patch.object(run_tests, "browser_smoke", side_effect=lambda: run("browser smoke", [])),
              redirect_stdout(out)):
            code = run_tests.main()
        return code, calls, out.getvalue()

    def test_native_failure_keeps_other_suites_visible_and_fails(self):
        rc, calls, out = self.exercise(("--keep-going", "--browser", "--full", "--share", "--research"),
                                        {"test_native_replay.py"})
        self.assertEqual(rc, 1)
        self.assertIn(("test_bow_transfer.py", True), calls)
        self.assertIn(("test_share.py", True), calls)
        self.assertIn(("browser smoke", True), calls)
        self.assertIn(("full lessons", True), calls)
        self.assertIn("FAIL  test_native_replay.py", out)
        self.assertIn("PASS  browser smoke", out)

    def test_advisory_and_strict_docs_preserve_their_exit_statuses(self):
        for opts, rc, state in [((), 0, "WARN"), (("--keep-going", "--strict-docs"), 1, "FAIL")]:
            with self.subTest(opts=opts):
                result, calls, out = self.exercise(opts, {"test_docs.py"})
                self.assertEqual(result, rc)
                self.assertIn(("test_course.py", True), calls)
                self.assertNotIn(("test_share.py", True), calls)
                self.assertIn(f"{state}  test_docs.py", out)

    def test_strict_perf_stays_blocking_with_keep_going(self):
        codes = []
        for flags in [("--keep-going",), ("--keep-going", "--strict-perf")]:
            rc, calls, out = self.exercise(flags, {"test_perf_contract.py"})
            codes.append(rc)
            self.assertIn(("test_course.py", True), calls)
            self.assertNotIn(("browser smoke", True), calls)
            self.assertNotIn(("test_share.py", True), calls)
        self.assertEqual(codes, [0, 1])

    def test_default_fail_fast_leaves_later_suites_unrun(self):
        rc, calls, out = self.exercise(("--browser",), {"test_native_replay.py"})
        self.assertEqual(rc, 1)
        self.assertEqual(calls[-1], ("test_native_replay.py", True))
        self.assertIn("SKIP  browser smoke", out)
        self.assertIn("Stopped at the first failure", out)

    def test_fast_gate_runs_only_units_without_probing_blender(self):
        calls = []

        def run(label, command, cwd=run_tests.ROOT, required=True):
            calls.append((label, required))
            return True

        out = StringIO()
        with (patch.object(sys, "argv", ["run_tests.py", "--fast"]),
              patch.object(run_tests, "find_blender", side_effect=AssertionError("fast gate must not probe Blender")),
              patch.object(run_tests, "browser_launch_options", side_effect=AssertionError("fast gate must not probe browsers")),
              patch.object(run_tests, "run", side_effect=run),
              redirect_stdout(out)):
            rc = run_tests.main()
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [("unit tests", True)])
        self.assertIn("Fast gate", out.getvalue())
        self.assertNotIn("Blender:", out.getvalue())

    def test_fast_gate_is_blocking_and_keep_going_keeps_failure_visible(self):
        rc, calls, out = self.exercise(("--fast",), {"unit tests"})
        self.assertEqual(rc, 1)
        self.assertEqual(calls, [("unit tests", True)])
        self.assertIn("FAIL  unit tests", out)
        rc, calls, out = self.exercise(("--fast", "--keep-going"), {"unit tests"})
        self.assertEqual(rc, 1)
        self.assertEqual(calls, [("unit tests", True)])
        self.assertIn("FAIL  unit tests", out)

    def test_fast_gate_rejects_opt_in_suites(self):
        for flag in ("--browser", "--full", "--share", "--research", "--all"):
            with self.subTest(flag=flag):
                with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                    self.exercise(("--fast", flag))

    def test_geometry_gate_is_narrow_and_does_not_probe_blender(self):
        calls = []

        def run(label, command, cwd=run_tests.ROOT, required=True):
            calls.append((label, command, required))
            return True

        out = StringIO()
        with (patch.object(sys, "argv", ["run_tests.py", "--geometry"]),
              patch.object(run_tests, "find_blender", side_effect=AssertionError("geometry gate must not probe Blender")),
              patch.object(run_tests, "browser_launch_options", side_effect=AssertionError("geometry gate must not probe browsers")),
              patch.object(run_tests, "run", side_effect=run),
              redirect_stdout(out)):
            rc = run_tests.main()
        self.assertEqual(rc, 0)
        self.assertEqual([c[0] for c in calls], ["geometry proof tests"])
        command = calls[0][1]
        self.assertIn("tests.test_vessel_stress_generalization", command)
        self.assertIn("tests.test_vessel_geometry", command)
        self.assertNotIn("tests.test_publish", command)
        self.assertIn("Geometry gate", out.getvalue())
        self.assertNotIn("Blender:", out.getvalue())
        for flag in ("--fast", "--browser", "--all"):
            with self.subTest(flag=flag):
                with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                    self.exercise(("--geometry", flag))

    def test_change_domains_map_to_scoped_suites(self):
        docs = run_tests.select_domains(["README.md", "courses/goblet/README.md"])
        self.assertEqual(docs["labels"], ["test_docs.py"])
        self.assertFalse(docs["escalated_full_gate"])

        site = run_tests.select_domains(["scripts/site_build.py", "scripts/site_markdown.py"])
        self.assertEqual(site["labels"], ["test_docs.py", "test_site_build.py", "site unit tests"])

        site_split = run_tests.select_domains([
            "scripts/site_home.py", "tests/test_site_home.py", "tests/site_build_support.py",
        ])
        self.assertEqual(site_split["labels"], ["test_docs.py", "test_site_build.py", "site unit tests"])
        self.assertFalse(site_split["escalated_full_gate"])

        geometry_test = run_tests.select_domains(["tests/test_vessel_stress_generalization.py"])
        self.assertEqual(geometry_test["labels"],
                         ["test_docs.py", "test_site_build.py", "unit tests"])

        vessel = run_tests.select_domains(["engine/vessel_geometry.py"])
        self.assertIn("unit tests", vessel["labels"])
        self.assertIn("test_goblet_intent.py", vessel["labels"])
        self.assertIn("test_goblet_mutations.py", vessel["labels"])
        self.assertIn("test_goblet_variants.py", vessel["labels"])
        self.assertFalse(vessel["escalated_full_gate"])

        share = run_tests.select_domains(["engine/share.py"])
        self.assertEqual(share["labels"], ["unit tests", "test_share.py"])

        shared = run_tests.select_domains(["engine/geometry_math.py"])
        self.assertTrue(shared["escalated_full_gate"])
        self.assertEqual(shared["labels"], list(run_tests._full_labels()))

        union = run_tests.select_domains(["engine/share.py", "run_tests.py"])
        self.assertTrue(union["escalated_full_gate"])
        self.assertIn("test_share.py", union["labels"])
        self.assertTrue(set(run_tests._full_labels()) <= set(union["labels"]))

        studio = run_tests.select_domains(["studio.py"])
        self.assertTrue(studio["escalated_full_gate"])
        for path in ("engine/render.py", "engine/film.py", "engine/page.py"):
            runtime = run_tests.select_domains([path])
            self.assertIn("test_native_replay.py", runtime["labels"])
            self.assertIn("test_course.py", runtime["labels"])
            self.assertFalse(runtime["escalated_full_gate"])
        for path in ("engine/viewer.js", "engine/playback.js"):
            player = run_tests.select_domains([path])
            self.assertIn("test_course.py", player["labels"])
            self.assertIn("test_share.py", player["labels"])
            self.assertFalse(player["escalated_full_gate"])
        errors = run_tests.select_domains(["engine/errors.py"])
        self.assertEqual(errors["labels"], ["test_docs.py", "unit tests"])

        unknown = run_tests.select_domains(["mystery/new-file.bin"])
        self.assertTrue(unknown["escalated_full_gate"])
        self.assertEqual(unknown["unmatched"], ["mystery/new-file.bin"])

    def test_course_gate_dynamic_routes_default_and_profiles(self):
        from scripts.course_gates import discover_course_gates
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            course = root / "courses/fixture"
            course.mkdir(parents=True)
            tests = root / "tests"
            tests.mkdir()
            (course / "fixture.json").write_text("{}", encoding="utf-8")
            for name in ("test_fixture.py", "test_extra.py", "test_undeclared.py"):
                (tests / name).write_text('raise RuntimeError("must not import")', encoding="utf-8")
            manifest = course / "course-gate.json"
            data = dict(test="test_fixture.py", domain="course-fixture", order=10,
                        scope="variants", depends_on=["render-runtime"])
            extra = dict(test="test_extra.py", domain="course-extra", order=20,
                         scope="variants", depends_on=[])
            manifest.write_text(json.dumps({"gates": [data, extra]}), encoding="utf-8")
            gates = discover_course_gates(root)
            self.assertEqual([g.label for g in gates], ["test_fixture.py", "test_extra.py"])
            for path in ("courses/fixture/fixture.json", "courses/fixture/course-gate.json",
                         "courses/fixture/variants/new.py"):
                with self.subTest(path=path):
                    labels = run_tests.select_domains([path], gates)["labels"]
                    self.assertIn("test_fixture.py", labels)
                    self.assertIn("test_extra.py", labels)
            for path in ("tests/test_fixture.py", "engine/film.py"):
                labels = run_tests.select_domains([path], gates)["labels"]
                self.assertIn("test_fixture.py", labels)
                self.assertNotIn("test_extra.py", labels)
            doc = run_tests.select_domains(["courses/fixture/DOCS.md"], gates)
            self.assertEqual(doc["labels"], ["test_docs.py"])
            meta = run_tests.select_domains(["courses/fixture/catalog-entry.json"], gates)
            self.assertEqual(meta["labels"], ["test_docs.py", "test_site_build.py", "site unit tests"])
            shared = run_tests.select_domains(["scripts/course_gates.py", "engine/share.py"], gates)
            self.assertTrue(shared["escalated_full_gate"])
            self.assertIn("test_fixture.py", shared["labels"])
            self.assertIn("test_share.py", shared["labels"])
            deleted = run_tests.select_domains(["courses/fixture/course-gate.json"], ())
            self.assertTrue(deleted["escalated_full_gate"])
            suites = run_tests.build_scope_suites(["test_fixture.py"], full_gate=False, course_gates=gates)
            self.assertEqual(suites, [("test_fixture.py", [sys.executable, "tests/test_fixture.py"], True)])
            with patch.object(run_tests, "_discover_course_gates", return_value=gates) as discover:
                for flags in ((), ("--all",), ("--fast",), ("--geometry",)):
                    rc, calls, _ = self.exercise(flags)
                    self.assertEqual(rc, 0)
                    self.assertEqual(sum(label == "test_fixture.py" for label, _ in calls),
                                     0 if flags in (("--fast",), ("--geometry",)) else 1)
                self.assertEqual(discover.call_count, 2)
            for change in (dict(test="../test_fixture.py"), dict(test="test_missing.py"),
                           dict(depends_on=["any-command"]), dict(order=True), dict(command="echo nope"), dict(phase="arbitrary")):
                with self.subTest(change=change):
                    manifest.write_text(json.dumps({"gates": [data | change]}), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        discover_course_gates(root)
            for invalid in ({"gates": [data, data]}, {"gates": []}):
                manifest.write_text(json.dumps(invalid), encoding="utf-8")
                with self.assertRaises(ValueError):
                    discover_course_gates(root)

    def test_deleted_course_gate_is_reported_before_any_execution(self):
        from scripts.course_gates import discover_course_gates, retired_course_gates
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._git(root, "init")
            self._git(root, "config", "user.name", "Gate fixture")
            self._git(root, "config", "user.email", "fixture@example.invalid")
            folder = root / "courses/fixture"
            folder.mkdir(parents=True)
            (folder / "fixture.json").write_text("{}")
            (root / "tests").mkdir()
            rows = []
            for name in ("alpha", "beta"):
                test = f"test_{name}.py"
                (root / "tests" / test).write_text("raise RuntimeError('must not run')")
                rows.append(dict(test=test, domain=f"course-{name}", order=10,
                                 scope="course", depends_on=[]))
            manifest = folder / "course-gate.json"
            manifest.write_text(json.dumps({"gates": rows}))
            self._git(root, "add", ".")
            self._git(root, "commit", "-m", "both gates")
            base = self._git(root, "rev-parse", "HEAD")
            path = manifest.relative_to(root).as_posix()
            self.assertEqual(retired_course_gates(root, base, [path], discover_course_gates(root)), [])
            for removed in (["test_beta.py"], ["test_alpha.py", "test_beta.py"]):
                if len(removed) == 1:
                    manifest.write_text(json.dumps({"gates": rows[:1]}))
                else:
                    manifest.unlink()
                self.assertEqual(retired_course_gates(root, base, [path], discover_course_gates(root)), removed)
                err = StringIO()
                with patch.object(run_tests, "ROOT", root), redirect_stderr(err):
                    rc, calls, _ = self.exercise(("--changed", base, "--plan"))
                self.assertEqual(rc, 1)
                self.assertEqual(calls, [])
                for label in removed:
                    self.assertIn(label, err.getvalue())

    def test_bow_local_gate_cohort_preserves_release_order_and_selection(self):
        labels = [label for label, _ in run_tests._gates()]
        bow = ["test_bow_intent.py", "test_bow_variants.py", "test_bow_composite.py"]
        native = labels.index("test_native_replay.py")
        self.assertEqual(labels[native+1:native+4], bow)
        self.assertEqual(labels[native+4], "test_goblet_intent.py")
        for path in ("courses/bow/bow.json", "courses/bow/variants/bow_wide_flat.json",
                     "courses/bow/course-gate.json", *("tests/" + label for label in bow)):
            with self.subTest(path=path):
                self.assertEqual(run_tests.select_domains([path])["labels"],
                                 ["test_docs.py", "unit tests", *bow])
        self.assertEqual(run_tests.select_domains(["courses/bow/DOCS.md"])["labels"],
                         ["test_docs.py"])
        for label in ("test_bow_transfer.py", "test_bow_repair.py"):
            self.assertNotIn(label, labels)
        for flag in ("--fast", "--geometry"):
            rc, calls, _ = self.exercise((flag,))
            self.assertEqual(rc, 0)
            self.assertFalse(set(bow) & {label for label, _ in calls})

    def test_registered_variant_tracks_its_source_recipe(self):
        for course, label in (("chair", "test_chair_mirror.py"), ("shelf", "test_shelf_array.py")):
            scoped = run_tests.select_domains([f"courses/{course}/{course}.json"])
            self.assertIn(label, scoped["labels"])
            self.assertFalse(scoped["escalated_full_gate"])

    def test_changed_gate_plan_and_execution_with_evidence(self):
        with patch.object(run_tests, "collect_change_set",
                          return_value=self._change_set(["README.md"])), \
                patch.object(run_tests, "source_identity", return_value=self._snapshot()):
            rc, calls, out = self.exercise(("--changed", "base", "--plan"))
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [])
        self.assertIn("Domains: docs", out)
        self.assertIn("Selected suites: test_docs.py", out)
        self.assertIn("Base SHA: bbbbbbbbbbbb", out)

        snapshot = self._snapshot()
        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp) / "evidence.json"
            with patch.object(run_tests, "collect_change_set",
                              return_value=self._change_set(["README.md"])), \
                    patch.object(run_tests, "source_identity", return_value=snapshot):
                rc, calls, out = self.exercise(("--changed", "base", "--evidence", str(evidence)))
            self.assertEqual(rc, 0)
            self.assertEqual(calls, [("test_docs.py", True)])
            record = json.loads(evidence.read_text(encoding="utf-8"))
            self.assertEqual(record["mode"], "changed")
            self.assertEqual(record["requested_base"], "base")
            self.assertEqual(record["base_sha"], "b" * 40)
            self.assertEqual(record["merge_base"], "c" * 40)
            self.assertEqual(record["head"], snapshot["head"])
            self.assertEqual(record["changed_files"], ["README.md"])
            self.assertEqual(record["domains"], ["docs"])
            self.assertFalse(record["dirty"])
            self.assertTrue(record["inputs_stable"])
            self.assertTrue(record["clean_commit_evidence"])
            self.assertEqual(record["suites"][0]["label"], "test_docs.py")
            self.assertEqual(record["suites"][0]["status"], "pass")
            self.assertEqual(record["result"], "pass")

        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp) / "full.json"
            with patch.object(run_tests, "collect_change_set", return_value=self._change_set(
                    ["engine/share.py", "run_tests.py"])), \
                    patch.object(run_tests, "source_identity", return_value=snapshot):
                rc, calls, out = self.exercise(("--changed", "base", "--keep-going",
                                                 "--evidence", str(evidence)))
            self.assertEqual(rc, 0)
            self.assertIn("test_share.py", [label for label, _required in calls])
            self.assertTrue(set(run_tests._full_labels()) <= {l for l, _r in calls})
            self.assertIn("specialty suites kept", out)
            self.assertEqual(json.loads(evidence.read_text(encoding="utf-8"))["result"], "pass")

    def test_changed_gate_no_changes_writes_no_changes_evidence(self):
        snapshot = self._snapshot(identity="clean-1")
        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp) / "none.json"
            with patch.object(run_tests, "collect_change_set", return_value=self._change_set([])), \
                    patch.object(run_tests, "source_identity", return_value=snapshot):
                rc, calls, out = self.exercise(("--changed", "origin/master", "--evidence", str(evidence)))
            self.assertEqual(rc, 0)
            self.assertEqual(calls, [])
            self.assertIn("nothing to verify", out)
            record = json.loads(evidence.read_text(encoding="utf-8"))
            self.assertEqual(record["result"], "no-changes")
            self.assertEqual(record["changed_files"], [])
            self.assertEqual(record["suites"], [])
            self.assertFalse(record["dirty"])
            self.assertEqual(record["source_identity"], "clean-1")
            self.assertFalse(record["clean_commit_evidence"])

    def test_changed_gate_invalidates_evidence_when_inputs_change_mid_run(self):
        before = self._snapshot(identity="before", head="1" * 40)
        after = self._snapshot(identity="after", head="2" * 40)
        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp) / "changed.json"
            with patch.object(run_tests, "collect_change_set",
                              return_value=self._change_set(["README.md"], head="1" * 40)), \
                    patch.object(run_tests, "source_identity", side_effect=[before, before, after]):
                rc, calls, out = self.exercise(("--changed", "base", "--evidence", str(evidence)))
            self.assertEqual(rc, 1)
            self.assertEqual(calls, [("test_docs.py", True)])
            self.assertIn("source inputs changed", out)
            record = json.loads(evidence.read_text(encoding="utf-8"))
            self.assertEqual(record["result"], "invalid")
            self.assertFalse(record["inputs_stable"])
            self.assertEqual(record["test_start_head"], "1" * 40)
            self.assertEqual(record["test_end_head"], "2" * 40)

    def test_real_git_repo_detects_untracked_renamed_deleted_and_special_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._git(root, "init", "-q")
            self._git(root, "config", "user.email", "test@example.com")
            self._git(root, "config", "user.name", "Test")
            (root / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
            (root / "engine").mkdir()
            (root / "engine" / "base.py").write_text("x = 1\n", encoding="utf-8")
            (root / "old.py").write_text("y = 1\n", encoding="utf-8")
            self._git(root, "add", ".")
            self._git(root, "commit", "-q", "-m", "base")
            base = self._git(root, "rev-parse", "HEAD")

            self._git(root, "mv", "old.py", "renamed.py")
            (root / "engine" / "base.py").unlink()
            (root / "engine" / "new module.py").write_text("z = 1\n", encoding="utf-8")
            (root / "courses" / "new").mkdir(parents=True)
            (root / "courses" / "new" / "lesson.json").write_text("{}\n", encoding="utf-8")
            (root / "engine" / "特殊 文件.py").write_text("w = 1\n", encoding="utf-8")
            (root / "ignored.py").write_text("ignore me\n", encoding="utf-8")

            change_set = run_tests.collect_change_set(base, root=root)
            paths = set(change_set["changed_files"])
            self.assertEqual(change_set["base_sha"], base)
            self.assertEqual(change_set["merge_base"], base)
            self.assertEqual(change_set["head"], base)
            for expected in ("renamed.py", "old.py", "engine/base.py",
                             "engine/new module.py", "courses/new/lesson.json",
                             "engine/特殊 文件.py"):
                self.assertIn(expected, paths)
            self.assertNotIn("ignored.py", paths)
            self.assertEqual(run_tests.select_domains(["engine/特殊 文件.py"])["escalated_full_gate"], True)

            first = run_tests.source_identity(root)
            self.assertTrue(first["dirty"])
            self.assertIn("engine/new module.py", first["dirty_files"])
            self.assertEqual(len(first["file_hashes"]["engine/new module.py"]), 64)
            (root / "engine" / "new module.py").write_text("z = 2\n", encoding="utf-8")
            second = run_tests.source_identity(root)
            self.assertNotEqual(first["worktree_digest"], second["worktree_digest"])
            self.assertNotEqual(first["identity"], second["identity"])

    def test_source_identity_fails_closed_when_git_status_or_head_unavailable(self):
        with patch.object(run_tests, "_status_paths", side_effect=RuntimeError("status unavailable")):
            with self.assertRaises(RuntimeError):
                run_tests.source_identity(ROOT)
        with patch.object(run_tests, "_git_output", side_effect=RuntimeError("HEAD unavailable")):
            with self.assertRaises(RuntimeError):
                run_tests.source_identity(ROOT)

    def test_changed_plan_cannot_credit_different_checkout(self):
        other = self._snapshot(head="b" * 40, identity="b")
        for paths in (["README.md"], []):
            with self.subTest(paths=paths), tempfile.TemporaryDirectory() as tmp:
                evidence = Path(tmp) / "wrong-head.json"
                with patch.object(run_tests, "collect_change_set", return_value=self._change_set(paths)), \
                        patch.object(run_tests, "source_identity", return_value=other):
                    rc, calls, _ = self.exercise(("--changed", "base", "--evidence", str(evidence)))
                self.assertEqual(rc, 1)
                self.assertEqual(calls, [])
                record = json.loads(evidence.read_text(encoding="utf-8"))
                self.assertEqual(record["result"], "invalid")
                self.assertEqual(record["selected_head"], "a" * 40)
                self.assertFalse(record["inputs_stable"])
                self.assertFalse(record["clean_commit_evidence"])

    def test_changed_gate_detects_mutation_between_planning_and_execution(self):
        before = self._snapshot(identity="before")
        after = self._snapshot(identity="after", dirty=True)
        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp) / "invalid.json"
            with patch.object(run_tests, "collect_change_set",
                              return_value=self._change_set(["README.md"])), \
                    patch.object(run_tests, "source_identity", side_effect=[before, after]):
                rc, calls, _ = self.exercise(("--changed", "base", "--evidence", str(evidence)))
            self.assertEqual(rc, 1)
            self.assertEqual(calls, [])
            self.assertFalse(json.loads(evidence.read_text())["clean_commit_evidence"])

    def test_git_failure_never_yields_clean_commit_evidence(self):
        snapshot = self._snapshot()
        for failure_at in ("start", "end"):
            with self.subTest(failure_at=failure_at), tempfile.TemporaryDirectory() as tmp:
                evidence = Path(tmp) / "invalid.json"
                states = [RuntimeError("git unavailable")] if failure_at == "start" else [snapshot, snapshot, RuntimeError("git unavailable")]
                with patch.object(run_tests, "collect_change_set", return_value=self._change_set(["README.md"])), \
                        patch.object(run_tests, "source_identity", side_effect=states):
                    rc, calls, _ = self.exercise(("--changed", "base", "--evidence", str(evidence)))
                self.assertEqual(rc, 1)
                record = json.loads(evidence.read_text())
                self.assertEqual(record["result"], "invalid")
                self.assertFalse(record["clean_commit_evidence"])

    @unittest.skipIf(sys.platform == "win32", "Windows disallows these file names")
    def test_git_paths_preserve_embedded_cr_lf_and_non_utf8(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._git(root, "init", "-q")
            self._git(root, "config", "user.email", "test@example.com")
            self._git(root, "config", "user.name", "Test")
            (root / "a.md").write_text("base")
            self._git(root, "add", ".")
            self._git(root, "commit", "-qm", "base")
            base = self._git(root, "rev-parse", "HEAD")
            names = ["carriage\rreturn.md", "line\nfeed.md", os.fsdecode(b"invalid-\xff")]
            for name in names:
                (root / name).write_text("content")
            self.assertEqual(set(run_tests.collect_changed_paths(base, root)), set(names))
            self.assertEqual(set(run_tests.source_identity(root)["dirty_files"]), set(names))

    def test_evidence_file_cannot_overwrite_previous_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp) / "proof.json"
            run_tests.write_evidence(evidence, {"result": "pass"})
            with self.assertRaises(FileExistsError):
                run_tests.write_evidence(evidence, {"result": "fail"})
            self.assertEqual(json.loads(evidence.read_text()), {"result": "pass"})

    def test_empty_selection_dirty_or_changed_is_invalid(self):
        before = self._snapshot()
        dirty = self._snapshot(identity="dirty", dirty=True)
        for snapshots in ([dirty, dirty], [before, dirty]):
            with self.subTest(snapshots=snapshots), tempfile.TemporaryDirectory() as tmp:
                evidence = Path(tmp) / "empty.json"
                with patch.object(run_tests, "collect_change_set", return_value=self._change_set([])), \
                        patch.object(run_tests, "source_identity", side_effect=snapshots):
                    rc, calls, _ = self.exercise(("--changed", "base", "--evidence", str(evidence)))
                self.assertEqual(rc, 1)
                self.assertEqual(calls, [])
                self.assertEqual(json.loads(evidence.read_text())["result"], "invalid")

    def test_plan_evidence_and_range_are_rejected(self):
        with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
            self.exercise(("--changed", "base", "--plan", "--evidence", "unused.json"))
        with self.assertRaisesRegex(RuntimeError, "single BASE"):
            run_tests.resolve_base("HEAD^..HEAD")

    def test_advisory_warning_is_not_all_green_evidence(self):
        snapshot = self._snapshot()
        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp) / "warning.json"
            with patch.object(run_tests, "collect_change_set", return_value=self._change_set(["run_tests.py"])), \
                    patch.object(run_tests, "source_identity", return_value=snapshot):
                rc, _, _ = self.exercise(("--changed", "base", "--evidence", str(evidence)), {"test_docs.py"})
            record = json.loads(evidence.read_text())
            self.assertEqual(rc, 0)
            self.assertEqual(record["result"], "pass")
            self.assertFalse(record["clean_commit_evidence"])
            self.assertEqual(record["suites"][0]["status"], "warn")

    def test_real_git_renamed_shared_core_still_escalates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._git(root, "init", "-q")
            self._git(root, "config", "user.email", "test@example.com")
            self._git(root, "config", "user.name", "Test")
            (root / "engine").mkdir()
            (root / "docs").mkdir()
            (root / "engine/geometry_math.py").write_text("x = 1")
            self._git(root, "add", ".")
            self._git(root, "commit", "-qm", "base")
            base = self._git(root, "rev-parse", "HEAD")
            self._git(root, "mv", "engine/geometry_math.py", "docs/geometry.md")
            self._git(root, "commit", "-qm", "rename")
            paths = run_tests.collect_changed_paths(base, root)
            self.assertEqual(set(paths), {"engine/geometry_math.py", "docs/geometry.md"})
            self.assertTrue(run_tests.select_domains(paths)["escalated_full_gate"])

    def test_real_git_checkout_changed_during_mock_suite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            self._git(root, "init", "-q")
            self._git(root, "config", "user.email", "test@example.com")
            self._git(root, "config", "user.name", "Test")
            (root / "README.md").write_text("base")
            self._git(root, "add", ".")
            self._git(root, "commit", "-qm", "base")
            base = self._git(root, "rev-parse", "HEAD")
            (root / "README.md").write_text("candidate")
            self._git(root, "commit", "-qam", "candidate")
            candidate = self._git(root, "rev-parse", "HEAD")
            proof = Path(tmp) / "proof.json"

            def run_suite(*args, **kwargs):
                (root / "README.md").write_text("different checkout")
                self._git(root, "commit", "-qam", "changed during suite")
                return True

            with patch.object(run_tests, "ROOT", root), \
                    patch.object(run_tests, "run", side_effect=run_suite), \
                    patch.object(sys, "argv", ["run_tests.py", "--changed", base, "--evidence", str(proof)]), \
                    redirect_stdout(StringIO()):
                rc = run_tests.main()
            record = json.loads(proof.read_text())
            self.assertEqual(rc, 1)
            self.assertEqual(record["test_start_head"], candidate)
            self.assertNotEqual(record["test_end_head"], candidate)
            self.assertEqual(record["result"], "invalid")
            self.assertFalse(record["clean_commit_evidence"])

    def test_changed_gate_rejects_explicit_profiles(self):
        for flag in ("--fast", "--geometry", "--browser", "--all"):
            with self.subTest(flag=flag):
                with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                    self.exercise(("--changed", flag))

    def test_discover_suites_auto_registers_new_ordinary_tests_without_central_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tests = root / "tests"
            tests.mkdir()
            (tests / "test_alpha.py").write_text("pass\n", encoding="utf-8")
            (tests / "test_zeta.py").write_text("# test-suite: blender\npass\n", encoding="utf-8")
            suites = run_tests.discover_suites(root)
            self.assertEqual(suites["unit"], ["test_alpha"])
            self.assertEqual(suites["blender"], ["test_zeta"])
            (tests / "test_beta.py").write_text("pass\n", encoding="utf-8")
            (tests / "test_aardvark.py").write_text("pass\n", encoding="utf-8")
            suites = run_tests.discover_suites(root)
            self.assertEqual(suites["unit"], ["test_aardvark", "test_alpha", "test_beta"])
            self.assertEqual(suites["blender"], ["test_zeta"])

    def test_discover_suites_honors_order_then_appends_new_unordered_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tests = root / "tests"
            tests.mkdir()
            (tests / "test_legacy_b.py").write_text("# test-suite: unit order=20\npass\n", encoding="utf-8")
            (tests / "test_legacy_a.py").write_text("# test-suite: unit order=10\npass\n", encoding="utf-8")
            (tests / "test_new_z.py").write_text("pass\n", encoding="utf-8")
            (tests / "test_new_a.py").write_text("pass\n", encoding="utf-8")
            suites = run_tests.discover_suites(root)
            self.assertEqual(suites["unit"],
                             ["test_legacy_a", "test_legacy_b", "test_new_a", "test_new_z"])
            (tests / "test_bad.py").write_text("# test-suite: unit order=0\npass\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "order must be positive"):
                run_tests.discover_suites(root)

    def test_discover_suites_honors_local_metadata_and_fails_closed_on_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tests = root / "tests"
            tests.mkdir()
            files = {
                "test_unit_geo.py": "# test-suite: unit geometry\npass\n",
                "test_audit_script.py": "# test-suite: audit strict_site script\npass\n",
                "test_audit_module.py": "# test-suite: audit strict_perf module\npass\n",
                "test_opt.py": "# test-suite: opt-in research\npass\n",
                "test_manual.py": "# test-suite: manual\npass\n",
                "test_helper.py": "# test-suite: helper\npass\n",
            }
            for name, text in files.items():
                (tests / name).write_text(text, encoding="utf-8")
            suites = run_tests.discover_suites(root)
            self.assertEqual(suites["unit"], ["test_unit_geo"])
            self.assertEqual(suites["geometry"], ["test_unit_geo"])
            self.assertEqual(suites["opt_in"], {"research": ["test_opt"]})
            self.assertEqual([a["label"] for a in suites["audits"]],
                             ["test_audit_module", "test_audit_script.py"])
            self.assertEqual(suites["audits"][0]["command"],
                             [sys.executable, "-m", "unittest", "tests.test_audit_module"])
            self.assertEqual(suites["audits"][1]["command"],
                             [sys.executable, "tests/test_audit_script.py"])
            self.assertEqual(suites["manual"], ["test_helper", "test_manual"])
            (tests / "test_broken.py").write_text("# test-suite: mystery\npass\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unknown test-suite directive"):
                run_tests.discover_suites(root)

    def test_repo_suite_discovery_classifies_all_tests_and_preserves_tiers(self):
        suites = run_tests.discover_suites(run_tests.ROOT)
        files = {path.stem for path in (run_tests.ROOT / "tests").glob("test_*.py")}
        audit_modules = {row["module"] for row in suites["audits"]}
        opt_in_modules = {m for modules in suites["opt_in"].values() for m in modules}
        classified = (set(suites["unit"]) | set(suites["blender"]) | audit_modules
                      | opt_in_modules | set(suites["course"]) | set(suites["manual"]))
        self.assertEqual(files, classified)
        self.assertEqual({gate.label for gate in run_tests._discover_course_gates()},
                         {f"{m}.py" for m in suites["course"]})
        self.assertEqual(run_tests.SUITES, suites)
        self.assertEqual(run_tests.GATES[0][1][3:],
                         [f"tests.{m}" for m in suites["unit"]])
        self.assertEqual(set(run_tests.GEOMETRY_UNIT_TESTS),
                         {f"tests.{m}" for m in suites["geometry"]})
        self.assertIn("test_edits.py", run_tests.BLENDER_GATE_LABELS)
        self.assertIn("test_course.py", run_tests.BLENDER_GATE_LABELS)
        self.assertIn("test_share.py", run_tests.BLENDER_GATE_LABELS)
        self.assertIn("test_share.py", run_tests.OPT_IN_SUITES)
        audit_labels = {row[0] for row in run_tests.AUDITS}
        self.assertTrue({"test_docs.py", "test_site_build.py"} <= audit_labels)
        self.assertEqual(suites["unit"][:3],
                         ["test_publish", "test_publish_crash", "test_course_library"])
        # New unannotated unit tests may follow the ordered historical modules.
        ordered = suites["unit"]
        tail = ordered.index("test_studio_cli")
        self.assertEqual(ordered[tail:tail+3],
                         ["test_studio_cli", "test_studio_timing", "test_teaching_numbers"])
        self.assertEqual([g[0] for g in run_tests.GATES[1:]][:2],
                         ["test_edits.py", "test_topology_ops.py"])
        self.assertIn("test_course.py", [gate[0] for gate in run_tests.GATES])
        self.assertEqual([a[0] for a in run_tests.AUDITS],
                         ["test_docs.py", "test_site_build.py", "test_perf_contract.py",
                          "test_terminal_render", "test_perf_verdict"])
        self.assertEqual(suites["opt_in"]["research"],
                         ["test_bow_transfer", "test_bow_repair"])
        self.assertEqual(run_tests.select_domains(["engine/share.py"])["labels"],
                         ["unit tests", "test_share.py"])

    def test_domain_registry_auto_discovers_fragments_and_fails_on_duplicates(self):
        from tests.runner import registry
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frags = root / "tests" / "runner" / "fragments"
            frags.mkdir(parents=True)
            (frags / "20_late.py").write_text(
                "DOMAIN_RULES = ((20, 'late', ('late/**',), ('unit tests',)),)\n", encoding="utf-8")
            (frags / "10_early.py").write_text(
                "DOMAIN_RULES = ((10, 'early', ('early/**',), None),)\n", encoding="utf-8")
            (frags / "_ignored.py").write_text("raise RuntimeError('must be ignored')\n", encoding="utf-8")
            loaded = registry.load_registry(root=root, fragment_dir=frags)
            self.assertEqual(loaded["fragments"], ("10_early.py", "20_late.py"))
            self.assertEqual([row[0] for row in loaded["DOMAIN_RULES"]], ["early", "late"])
            (frags / "30_dupe.py").write_text(
                "DOMAIN_RULES = ((30, 'early', ('other/**',), None),)\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate domain 'early'"):
                registry.load_registry(root=root, fragment_dir=frags)

    def test_domain_registry_rejects_duplicate_patterns_and_shadowed_exact_paths(self):
        from tests.runner import registry
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frags = root / "tests" / "runner" / "fragments"
            frags.mkdir(parents=True)
            (frags / "10_wide.py").write_text(
                "DOMAIN_RULES = ((10, 'wide', ('engine/*.py',), None),)\n", encoding="utf-8")
            (frags / "20_narrow.py").write_text(
                "DOMAIN_RULES = ((20, 'narrow', ('engine/viewer.py',), ('unit tests',)),)\n",
                encoding="utf-8")
            with self.assertRaisesRegex(ValueError, r"shadowed by 'engine/\*\.py'"):
                registry.load_registry(root=root, fragment_dir=frags)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frags = root / "tests" / "runner" / "fragments"
            frags.mkdir(parents=True)
            (frags / "10_first.py").write_text(
                "DOMAIN_RULES = ((10, 'first', ('engine/shared.py',), None),)\n", encoding="utf-8")
            (frags / "20_second.py").write_text(
                "DOMAIN_RULES = ((20, 'second', ('engine/shared.py',), None),)\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate path pattern 'engine/shared.py'"):
                registry.load_registry(root=root, fragment_dir=frags)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frags = root / "tests" / "runner" / "fragments"
            frags.mkdir(parents=True)
            (frags / "10_bad.py").write_text(
                "DOMAIN_RULES = ((10, 'bad', ('bad/**',), 'unit tests'),)\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not a string"):
                registry.load_registry(root=root, fragment_dir=frags)

    def test_real_runner_domain_rules_are_split_auto_discovered_and_escalate(self):
        fragments = run_tests.registry_fragments()
        self.assertGreaterEqual(len(fragments), 3)
        domains = {row[0] for row in run_tests.DOMAIN_RULES}
        self.assertTrue({"shared-core", "docs", "zero-rule-code", "render-runtime",
                         "geometry-vessel", "course-generic"} <= domains)
        shared = next(row for row in run_tests.DOMAIN_RULES if row[0] == "shared-core")
        self.assertIn("tests/runner/**", shared[1])
        self.assertIn("tests/docs_index.py", shared[1])
        self.assertIsNone(shared[2])
        escalated = run_tests.select_domains(["tests/runner/fragments/50_domains_core.py"])
        self.assertTrue(escalated["escalated_full_gate"])
        self.assertTrue({"test_docs.py", "unit tests", "test_course.py",
                         "test_expressiveness_audit.py"} <= set(escalated["labels"]))
        zero_rule = run_tests.select_domains(["engine/zero_rule_demo.py"])
        self.assertIn("unit tests", zero_rule["labels"])
        self.assertIn("test_docs.py", zero_rule["labels"])
