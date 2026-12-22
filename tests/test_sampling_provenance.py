# test-suite: unit
"""P1 provenance dependency-closure tests (pure Python; no Blender)."""
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest

ROOT = Path(__file__).resolve().parents[1]
VARIANTS = ROOT / "courses" / "lathe_intent" / "variants"
sys.path.insert(0, str(VARIANTS))
sys.path.insert(0, str(ROOT / "engine"))

import lathe_intent as li  # noqa: E402
import sampling_provenance as sp  # noqa: E402


class SamplingProvenanceTests(unittest.TestCase):
    def test_static_script_and_dynamic_closure_auto_discovers_transitive_deps(self):
        closure = sp.study_dependency_closure(runtime_modules=[li])
        files = set(closure["files"])
        required = {
            "courses/lathe_intent/variants/sampling_contract_study.py",
            "courses/lathe_intent/variants/sampling_provenance.py",
            "courses/lathe_intent/variants/lathe_intent.py",
            "courses/lathe_intent/variants/expressiveness_shared.py",
            "courses/goblet/variants/plan_vessel.py",
            "courses/goblet/variants/measure_contracts.py",
            "engine/check.py",
            "engine/export.py",
            "engine/scene.py",
            "engine/mesh_ops.py",
            "engine/snapshot_rows.py",
            "engine/form_quality.py",
            "engine/film.py",
            "engine/timeline.py",
            "engine/pointer.py",
            "engine/topology_math.py",
            "engine/toolchain.py",
        }
        self.assertTrue(required <= files, sorted(required - files))
        # Previously explicit hash lists missed these transitive modules.
        self.assertIn("engine/theme.py", files)
        self.assertIn("engine/teaching_numbers.py", files)
        self.assertIn("engine/lesson_ir.py", files)
        dynamic = {entry["path"] for entry in closure["dynamic_loads"]}
        self.assertEqual(dynamic, {
            "courses/goblet/variants/plan_vessel.py",
            "courses/goblet/variants/measure_contracts.py",
        })
        self.assertIn("engine/check.py", closure["script_references"])
        self.assertIn("engine/export.py", closure["script_references"])
        runtime = set(closure["runtime_files"])
        self.assertTrue(runtime <= files)
        self.assertIn("courses/goblet/variants/plan_vessel.py", runtime)
        self.assertIn("courses/goblet/variants/measure_contracts.py", runtime)

    def test_static_import_helper_change_changes_closure_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "engine").mkdir()
            (root / "engine" / "root.py").write_text(
                "from helper import VALUE\nRESULT = VALUE\n", encoding="utf-8")
            (root / "engine" / "helper.py").write_text("VALUE = 1\n", encoding="utf-8")
            closure1 = sp.build_dependency_closure(
                repo_root=root, entry_files=("engine/root.py",),
                dynamic_registry=(), runtime_modules=None)
            self.assertEqual(set(closure1["files"]),
                             {"engine/root.py", "engine/helper.py"})
            hash1 = sp.closure_hash(closure1["source_hashes"])
            (root / "engine" / "helper.py").write_text("VALUE = 2\n", encoding="utf-8")
            closure2 = sp.build_dependency_closure(
                repo_root=root, entry_files=("engine/root.py",),
                dynamic_registry=(), runtime_modules=None)
            hash2 = sp.closure_hash(closure2["source_hashes"])
            self.assertNotEqual(hash1, hash2)
            self.assertNotEqual(
                closure1["source_hashes"]["engine/helper.py"],
                closure2["source_hashes"]["engine/helper.py"])

    def test_unregistered_dynamic_loader_call_site_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "loader.py").write_text(
                "import importlib.util\n"
                "def load(path):\n"
                "    return importlib.util.spec_from_file_location('x', path)\n",
                encoding="utf-8")
            with self.assertRaisesRegex(sp.ProvenanceError, "unregistered dynamic loader"):
                sp.build_dependency_closure(
                    repo_root=root, entry_files=("loader.py",),
                    dynamic_registry=(), runtime_modules=None)

    def test_registered_dynamic_literal_hints_must_match_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dyn.py").write_text("VALUE = 1\n", encoding="utf-8")
            (root / "stale.py").write_text("VALUE = 2\n", encoding="utf-8")
            (root / "loader.py").write_text(
                "import importlib.util\n"
                "from pathlib import Path\n"
                "def _load(name, path):\n"
                "    return importlib.util.spec_from_file_location(name, path)\n"
                "MOD = _load('dyn', Path(__file__).parent / 'dyn.py')\n",
                encoding="utf-8")
            registry = ({"path": "dyn.py", "loader": "loader.py", "attribute": "MOD"},)
            closure = sp.build_dependency_closure(
                repo_root=root, entry_files=("loader.py",),
                dynamic_registry=registry, runtime_modules=None)
            self.assertIn("dyn.py", closure["files"])
            stale_registry = (
                {"path": "dyn.py", "loader": "loader.py", "attribute": "MOD"},
                {"path": "stale.py", "loader": "loader.py", "attribute": "OTHER"},
            )
            with self.assertRaisesRegex(sp.ProvenanceError, "dynamic registry mismatch"):
                sp.build_dependency_closure(
                    repo_root=root, entry_files=("loader.py",),
                    dynamic_registry=stale_registry, runtime_modules=None)

    def test_importlib_import_module_call_site_is_rejected(self):
        for source in (
            "import importlib\nMOD = importlib.import_module('dyn')\n",
            "from importlib import import_module\nMOD = import_module('dyn')\n",
            "MOD = __import__('dyn')\n",
        ):
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "loader.py").write_text(source, encoding="utf-8")
                with self.assertRaisesRegex(sp.ProvenanceError, "unregistered dynamic loader"):
                    sp.build_dependency_closure(
                        repo_root=root, entry_files=("loader.py",),
                        dynamic_registry=(), runtime_modules=None)

    def test_registered_import_module_target_must_match_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dyn.py").write_text("VALUE = 1\n", encoding="utf-8")
            (root / "other.py").write_text("VALUE = 2\n", encoding="utf-8")
            (root / "loader.py").write_text(
                "import importlib\nMOD = importlib.import_module('other')\n",
                encoding="utf-8")
            registry = ({"path": "dyn.py", "loader": "loader.py", "attribute": "MOD"},)
            with self.assertRaisesRegex(sp.ProvenanceError, "dynamic registry mismatch"):
                sp.build_dependency_closure(
                    repo_root=root, entry_files=("loader.py",),
                    dynamic_registry=registry, runtime_modules=None)

    def test_runtime_unregistered_module_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "loader.py").write_text(
                "import importlib.util\n"
                "from pathlib import Path\n"
                "def _load(name, path):\n"
                "    return importlib.util.spec_from_file_location(name, path)\n"
                "MOD = _load('dyn', Path(__file__).parent / 'dyn.py')\n",
                encoding="utf-8")
            (root / "dyn.py").write_text("VALUE = 1\n", encoding="utf-8")
            (root / "extra.py").write_text("EXTRA = 1\n", encoding="utf-8")
            registry = ({"path": "dyn.py", "loader": "loader.py", "attribute": "MOD"},)
            holder = ModuleType("holder")
            holder.__file__ = str(root / "loader.py")
            extra = ModuleType("extra")
            extra.__file__ = str(root / "extra.py")
            holder.extra = extra
            with self.assertRaisesRegex(sp.ProvenanceError, "unregistered runtime"):
                sp.build_dependency_closure(
                    repo_root=root, entry_files=("loader.py",),
                    dynamic_registry=registry, runtime_modules=[holder])


if __name__ == "__main__":
    unittest.main()