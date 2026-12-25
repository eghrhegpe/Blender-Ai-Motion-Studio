# test-suite: unit
"""Semantic drift guard: engine/command_catalog.py vs the real course compiler.

test_command_quickref.py only proves the verb *names* match engine/scene.py.
This file probes the compiler itself (runpy on a private temp copy, stdlib only)
and checks the catalog's other claims against observed behaviour:

* expect column  == the compiler's per-verb ``expect`` field whitelist (AST);
* mode column    == whether a real command compiles in object / edit context;
* documented numeric defaults == the compiled args when arguments are omitted.

RAD / CRAD cannot be wrapped in an edit-mode probe (they must directly follow
TOR / CIRC), so their object-only mode is asserted by their placement here and
checked through the real courses that compile them.
"""
import ast
import copy
import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
import command_catalog as catalog  # noqa: E402
import course_catalog  # noqa: E402

SCENE = ROOT / "engine" / "scene.py"
MODE_SKIP = {"RAD", "CRAD"}
SYNTHETIC_STEPS = {
    "PS": {"cmd": "PS 0.9 0.3", "title": "PS"},
    "PGF": {"cmd": "PGF 0.02 0.012", "title": "PGF"},
    "SPLIT": {"cmd": "SPLIT", "title": "SPLIT"},
    "ARRAY": {"cmd": "ARRAY X 2 1", "title": "ARRAY"},
    "MATNEW": {"cmd": "MATNEW 1", "title": "MATNEW"},
    "MATCOLOR": {"cmd": "MATCOLOR 1", "title": "MATCOLOR"},
    "MATPROP": {"cmd": "MATPROP 1", "title": "MATPROP"},
    "MAT": {"cmd": "MAT 1", "title": "MAT"},
    "LINKMAT": {"cmd": "LINKMAT 1", "title": "LINKMAT"},
    "SPIN": {"cmd": "SPIN 180 24 0.09 0 0.22 Y", "title": "SPIN"},
}
DEFAULT_PROBES = {
    "BEVEL": (["ADD", "TAB", "ALL", "BEVEL", "EXIT"], ["0.06", "3"]),
    "ROUND": (["ADD", "ROUND"], ["0.08", "4"]),
    "SOLIDIFY": (["ADD", "SOLIDIFY"], ["0.025"]),
    "SOLID": (["ADD", "SOLID 0.05"], ["0.05", "-1"]),
    "SUB": (["ADD", "SUB"], ["2"]),
    "LINKMAT": (["ADD", "LINKMAT"], ["1"]),
    "CUT": (["ADD", "TAB", "ALL", "CUT", "EXIT"], ["1"]),
    "ARRAY": (["ADD", "ARRAY X 2 1"], ["X", "2", "1"]),
    "RAD": (["TOR", "RAD"], ["0.2"]),
}


def real_steps():
    """First real step per verb across course sources (plus synthetic unused verbs)."""
    steps = {}
    for path in course_catalog.source_paths(ROOT / "courses"):
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        for chapter in data.get("chapters", []):
            for step in chapter.get("steps", []):
                if isinstance(step, dict) and isinstance(step.get("cmd"), str):
                    steps.setdefault(step["cmd"].split()[0], copy.deepcopy(step))
    steps.update(copy.deepcopy(SYNTHETIC_STEPS))
    return steps


def compile_args(steps):
    """Compile one probe course through engine/scene.py in-process; None when rejected."""
    data = {
        "title": "probe",
        "materials": [{"name": f"m{i}", "color": [1, 0, 0], "roughness": 0.5, "metallic": 0} for i in range(8)],
        "chapters": [{"title": "probe", "steps": steps}],
    }
    with tempfile.TemporaryDirectory(prefix="catalog-drift-") as tmp:
        path = Path(tmp) / "probe.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        old_argv = sys.argv[:]
        sys.argv = ["scene.py", str(path)]
        try:
            return runpy.run_path(str(SCENE), run_name="__main__")["S"]
        except (ValueError, KeyError, TypeError, SystemExit):
            return None
        finally:
            sys.argv = old_argv


def compiler_expect_fields():
    """Per-verb step-expect whitelist parsed from compile_step's ``allowed`` dict."""
    tree = ast.parse(SCENE.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "allowed"
                and isinstance(node.value, ast.Dict)):
            return {key.value: {item.value for item in value.elts}
                    for key, value in zip(node.value.keys, node.value.values)}
    raise AssertionError("compile_step expect whitelist 'allowed' not found in engine/scene.py")


class CommandCatalogDriftTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.steps = real_steps()
        cls.obj_prefix = [{"cmd": "ADD", "title": "a", "object": "主体"}]
        cls.edit_prefix = cls.obj_prefix + [{"cmd": "TAB", "title": "t"}, {"cmd": "ALL", "title": "s"}]

    def accepts(self, steps):
        return compile_args(steps) is not None

    def test_expect_fields_match_compiler(self):
        allowed = compiler_expect_fields()
        for row in catalog.CATALOG:
            documented = {name.strip() for name in row["expect"].split(",") if name.strip()}
            with self.subTest(verb=row["name"]):
                self.assertEqual(documented, set(allowed.get(row["name"], set())))

    def test_modes_match_compiler_probes(self):
        for row in catalog.CATALOG:
            name, mode = row["name"], row["mode"]
            if name in MODE_SKIP:
                self.assertEqual(mode, catalog.MODE_OBJECT, name)
                continue
            step = self.steps[name]
            object_probe = self.obj_prefix + [copy.deepcopy(step)]
            object_ok = self.accepts(object_probe)
            if not object_ok:
                object_ok = self.accepts(object_probe + [{"cmd": "EXIT", "title": "e"}])
            edit_probe = self.edit_prefix + [copy.deepcopy(step)]
            if name not in ("SPLIT", "EXIT"):
                edit_probe = edit_probe + [{"cmd": "EXIT", "title": "e"}]
            edit_ok = self.accepts(edit_probe)
            witnessed = ("两用" if object_ok and edit_ok else "物体" if object_ok
                         else "编辑" if edit_ok else "??")
            with self.subTest(verb=name):
                self.assertEqual(witnessed, mode,
                                 f"{name}: compiler witness {witnessed} != catalog {mode}")

    def test_documented_numeric_defaults_match_compiler(self):
        by_name = {row["name"]: row for row in catalog.CATALOG}
        for name, (tokens, expected) in DEFAULT_PROBES.items():
            steps = []
            for token in tokens:
                if token in ("ADD", "TAB", "ALL", "EXIT"):
                    steps.append({"cmd": token, "title": token})
                elif token in self.steps and token != name:
                    steps.append(copy.deepcopy(self.steps[token]))
                else:
                    step = copy.deepcopy(self.steps[name])
                    step["cmd"] = token
                    steps.append(step)
            with self.subTest(verb=name):
                compiled = compile_args(steps)
                self.assertIsNotNone(compiled, f"{name} default probe was rejected")
                self.assertEqual(compiled[-2 if tokens[-1] == "EXIT" else -1]["args"], expected)
                text = by_name[name]["syntax"] + " " + by_name[name]["defaults"]
                for token in expected:
                    if token.isdigit() or token.startswith("-"):
                        self.assertIn(token, text, f"{name} docs do not mention default {token}")

    def test_every_catalog_verb_has_a_probe_step(self):
        missing = sorted(set(catalog.names()) - set(self.steps))
        self.assertEqual(missing, [], "add a probe step for new catalog verbs")


if __name__ == "__main__":
    unittest.main()
