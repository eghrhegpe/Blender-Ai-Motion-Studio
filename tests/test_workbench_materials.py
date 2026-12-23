# test-suite: unit order=53
"""One copy of the procedural oak/linen shader, imported by the scenes that need it.

The bedroom pass re-typed both graphs inside ``bedroom_final.py``; this locks the
shared module as the only definition site for the bedroom family and proves the scene
actually imports it (an AST check, so the suite still runs without Blender).
"""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / "workbench" / "materials.py"
BEDROOM = ROOT / "workbench" / "bedroom"
SCENE = BEDROOM / "bedroom_final.py"


def functions(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}


class SharedMaterialsTest(unittest.TestCase):
    def test_shared_module_exposes_the_two_graphs(self):
        fns = functions(SHARED)
        self.assertIn("wood", fns)
        self.assertIn("fabric", fns)
        self.assertEqual([a.arg for a in fns["wood"].args.args][:2], ["name", "axis"])
        fabric_args = [a.arg for a in fns["fabric"].args.args]
        for option in ("quilt", "slub"):
            self.assertIn(option, fabric_args)

    def test_scene_imports_instead_of_redefining(self):
        fns = functions(SCENE)
        self.assertNotIn("wood", fns)
        self.assertNotIn("fabric", fns)
        imports = [n for n in ast.walk(ast.parse(SCENE.read_text(encoding="utf-8")))
                   if isinstance(n, ast.ImportFrom) and n.module == "materials"]
        self.assertTrue(imports, "bedroom_final.py must import workbench/materials.py")
        self.assertEqual({a.name for a in imports[0].names}, {"fabric", "wood"})

    def test_bedroom_family_has_no_private_copy(self):
        for path in BEDROOM.glob("*.py"):
            fns = functions(path)
            for name in ("wood", "fabric"):
                self.assertNotIn(name, fns, f"{path.name} redefines {name}()")


if __name__ == "__main__":
    unittest.main()