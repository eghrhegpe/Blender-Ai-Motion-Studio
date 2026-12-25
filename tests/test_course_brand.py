"""Who the lesson film belongs to, and how the top bar says it.

The rule is provenance, not avoidance: a lesson whose geometry comes out of
Blender says Blender, a lesson translated from Arachne says Arachne. Removing
the Blender name to make room for a third-party brand hides the real source
instead of naming it, so the default stays Blender and `brand` only overrides.

These tests pin both halves: the default, the override, and the fact that the
brand text is drawn from the course rather than a literal in the renderer.
"""

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, "engine")
CUP = os.path.join(ROOT, "courses", "cup", "cup.json")

PROBE = (
    "import sys; sys.argv=['probe', r'{course}']; sys.path.insert(0, r'{engine}');"
    "import scene; print('BRAND=' + scene.L.get('brand', 'Blender'))"
)


def load_cup():
    with open(CUP, encoding="utf-8") as fh:
        return json.load(fh)


def run_course(course_path):
    code = PROBE.format(course=course_path, engine=ENGINE)
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)


def write_course(payload):
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "probe.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh)
    return path


def test_brand_comes_from_the_course_not_a_literal():
    source = open(os.path.join(ENGINE, "film.py"), encoding="utf-8").read()
    assert "L.get('brand'" in source
    assert "txt(23,26,'Blender',22)" not in source


def test_blender_lesson_defaults_to_blender():
    result = run_course(CUP)
    assert result.returncode == 0, result.stderr
    assert "BRAND=Blender" in result.stdout


def test_arachne_lesson_declares_arachne():
    payload = load_cup()
    payload["brand"] = "Arachne"
    path = write_course(payload)
    result = run_course(path)
    assert result.returncode == 0, result.stderr
    assert "BRAND=Arachne" in result.stdout


def test_brand_may_be_spelled_any_supported_way():
    for spelling in ["Blender", "Arachne", "Blender 课程"]:
        payload = load_cup()
        payload["brand"] = spelling
        path = write_course(payload)
        result = run_course(path)
        assert result.returncode == 0, (spelling, result.stderr)
        assert "BRAND=" + spelling in result.stdout


def test_empty_or_overlong_brand_is_rejected():
    for spelling in ["", "   ", "x" * 25]:
        payload = load_cup()
        payload["brand"] = spelling
        path = write_course(payload)
        result = run_course(path)
        assert result.returncode != 0, repr(spelling)
        assert "at most 24 characters" in result.stderr, result.stderr