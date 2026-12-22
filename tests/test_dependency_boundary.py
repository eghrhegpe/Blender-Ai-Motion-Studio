# test-suite: unit order=40
"""Dependency-boundary gate: production code must not load course-local Python.

The reusable kernel lives in ``engine/`` and reads course data (JSON, wire/mesh
snapshots).  Course-local Python (``courses/<id>/variants/`` and ``tools/``) is
evidence/experiment code; it may import the engine, never the reverse.  This
test scans production files with an AST so both ordinary imports and dynamic
loaders (``importlib``/``runpy``/``subprocess``/``sys.path``) are caught.

Run alone: ``python -m unittest tests.test_dependency_boundary``.
"""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRODUCTION_DIRS = ("engine", "scripts", "tools")
PRODUCTION_FILES = ("studio.py", "run_tests.py")
ENGINE_FORBIDDEN = ("courses", "scripts", "tools")
LOADERS = frozenset({"spec_from_file_location", "run_path", "SourceFileLoader",
                     "import_module", "__import__", "exec", "eval"})
SUBPROCESS = frozenset({"run", "Popen", "call", "check_call", "check_output"})


def _dotted(node):
    """Dotted name for an Attribute/Name expression, else None."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def _normalised(text):
    return text.replace("\\", "/")


def _is_course_path(node, names):
    """True when the expression can denote a filesystem path under courses/."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        text = _normalised(node.value)
        return text == "courses" or text.startswith("courses/") or "/courses/" in text
    if isinstance(node, ast.Name):
        return node.id in names
    if isinstance(node, ast.BinOp):
        return _is_course_path(node.left, names) or _is_course_path(node.right, names)
    if isinstance(node, ast.Call):
        return any(_is_course_path(arg, names) for arg in node.args)
    if isinstance(node, ast.JoinedStr):
        return any(_is_course_path(value, names) for value in node.values)
    if isinstance(node, ast.FormattedValue):
        return _is_course_path(node.value, names)
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return any(_is_course_path(elt, names) for elt in node.elts)
    return False


_COURSE_PY = re.compile(r"(^|/)courses/.*\.py$")


def _is_course_python(node, names, py_names):
    """True when the expression can denote a .py file under courses/."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return bool(_COURSE_PY.search(_normalised(node.value)))
    if isinstance(node, ast.Name):
        return node.id in py_names
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Div):
            left, right = node.left, node.right
            if isinstance(right, ast.Constant) and isinstance(right.value, str) and right.value.endswith(".py"):
                if _is_course_path(left, names):
                    return True
            if isinstance(left, ast.Constant) and isinstance(left.value, str) and left.value.endswith(".py"):
                if _is_course_path(right, names):
                    return True
        return _is_course_python(node.left, names, py_names) or _is_course_python(node.right, names, py_names)
    if isinstance(node, ast.Call):
        return any(_is_course_python(arg, names, py_names) for arg in node.args)
    if isinstance(node, ast.JoinedStr):
        return any(_is_course_python(value, names, py_names) for value in node.values)
    if isinstance(node, ast.FormattedValue):
        return _is_course_python(node.value, names, py_names)
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return any(_is_course_python(elt, names, py_names) for elt in node.elts)
    return False


def _targets(node):
    if isinstance(node, ast.Assign):
        return [t.id for t in node.targets if isinstance(t, ast.Name)]
    if isinstance(node, ast.AnnAssign) and node.value is not None:
        return [node.target.id] if isinstance(node.target, ast.Name) else []
    if isinstance(node, ast.NamedExpr):
        return [node.target.id] if isinstance(node.target, ast.Name) else []
    return []


def _value(node):
    if isinstance(node, ast.Assign):
        return node.value
    if isinstance(node, ast.AnnAssign):
        return node.value
    return node.value


def _is_engine_file(filename):
    return _normalised(str(filename)).replace("\\", "/").startswith("engine/")


def scan_source(source, filename="<test>"):
    """Return dependency-boundary violations in one Python source string."""
    tree = ast.parse(source, filename=filename)
    errors = []
    is_engine = _is_engine_file(filename)

    def add(node, message):
        errors.append(f"{filename}:{getattr(node, 'lineno', '?')}: {message}")

    # Taint fixed point: variables holding a courses/ path, or a courses/*.py path.
    course_names, course_py_names = set(), set()
    assignments = [n for n in ast.walk(tree) if isinstance(n, (ast.Assign, ast.AnnAssign, ast.NamedExpr))]
    changed = True
    while changed:
        changed = False
        for node in assignments:
            value = _value(node)
            for name in _targets(node):
                if name not in course_py_names and _is_course_python(value, course_names, course_py_names):
                    course_py_names.add(name)
                    changed = True
                if name not in course_names and _is_course_path(value, course_names):
                    course_names.add(name)
                    changed = True
    all_names = course_names | course_py_names

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                first = alias.name.split(".", 1)[0]
                if first == "courses":
                    add(node, f"production code imports course module {alias.name!r}")
                if is_engine and first in ("scripts", "tools"):
                    add(node, f"engine imports {alias.name!r}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            first = module.split(".", 1)[0]
            if first == "courses":
                add(node, f"production code imports from course module {module!r}")
            if is_engine and first in ("scripts", "tools"):
                add(node, f"engine imports from {module!r}")
        elif isinstance(node, ast.Call):
            dotted = _dotted(node.func) or ""
            attr = dotted.rsplit(".", 1)[-1]
            if attr in LOADERS and any(_is_course_path(a, all_names) for a in node.args):
                add(node, f"production code dynamically loads course code via {dotted or attr}()")
            if attr in SUBPROCESS and any(_is_course_python(a, course_names, course_py_names) for a in node.args):
                add(node, f"production code runs a course-local .py via {dotted or attr}()")
            if attr in ("insert", "append") and "sys.path" in dotted:
                if any(_is_course_path(a, all_names) for a in node.args):
                    add(node, "production code adds a course directory to sys.path")
    return errors


def production_files(root=ROOT):
    files = [root / name for name in PRODUCTION_FILES]
    for directory in PRODUCTION_DIRS:
        files.extend(sorted((root / directory).rglob("*.py")))
    return [path for path in files if path.exists() and "__pycache__" not in path.parts]


def scan_repository(root=ROOT):
    errors = []
    for path in production_files(root):
        errors.extend(scan_source(path.read_text(encoding="utf-8"), str(path.relative_to(root))))
    return errors


class DependencyBoundaryTest(unittest.TestCase):
    def test_production_code_has_no_course_local_python_dependency(self):
        self.assertEqual(scan_repository(), [])

    def test_detects_dynamic_loader_through_path_variable(self):
        source = '''
import importlib.util
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
VARIANTS = ROOT / "courses/bow/variants"
def load():
    spec = importlib.util.spec_from_file_location("planner", VARIANTS / "plan_composite.py")
    return spec
'''
        errors = scan_source(source, "scripts/example.py")
        self.assertTrue(any("dynamically loads course code" in e for e in errors), errors)

    def test_detects_plain_course_import(self):
        errors = scan_source("from courses.bow.variants import plan_composite\n", "scripts/example.py")
        self.assertTrue(any("imports from course module" in e for e in errors), errors)

    def test_detects_course_python_through_sys_path_and_subprocess(self):
        sys_path = '''
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "courses/bow/variants"))
'''
        subprocess_run = '''
import subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "courses/goblet/vessel_probe.py"
subprocess.run(["python3", str(SCRIPT)])
'''
        self.assertTrue(any("sys.path" in e for e in scan_source(sys_path, "scripts/a.py")))
        self.assertTrue(any("course-local .py" in e for e in scan_source(subprocess_run, "scripts/b.py")))

    def test_engine_cannot_import_scripts_or_tools(self):
        errors = scan_source("import scripts.helper\n", "engine/example.py")
        self.assertTrue(any("engine imports" in e for e in errors), errors)
        from_tools = scan_source("from tools import audit_blend\n", "engine/example.py")
        self.assertTrue(any("engine imports from" in e for e in from_tools), from_tools)

    def test_allows_course_data_json_and_docstrings(self):
        source = '''
"""Mentions courses/goblet/vessel_probe.py as documentation only."""
import runpy
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
data = open(ROOT / "courses/goblet/judgment.json", encoding="utf-8").read()
def replay(exporter):
    return runpy.run_path(str(exporter), run_name="__main__")
'''
        self.assertEqual(scan_source(source, "scripts/example.py"), [])


if __name__ == "__main__":
    unittest.main()