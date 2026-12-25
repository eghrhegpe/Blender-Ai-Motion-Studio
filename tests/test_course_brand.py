"""The top bar's brand comes from the course, not from a hard-coded string.

A lesson film is not Blender itself, so it must not carry the Blender mark. The
brand used to be written straight into engine/film.py, which meant every film -
including ones derived from third-party tools - looked like an official Blender
window. These tests pin the replacement: the course declares `brand`, and
"Blender" is rejected outright.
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
    "import scene; print('BRAND=' + scene.L.get('brand', 'Motion Studio'))"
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


def test_film_has_no_hardcoded_brand():
    source = open(os.path.join(ENGINE, "film.py"), encoding="utf-8").read()
    assert "'Blender'" not in source and '"Blender"' not in source
    assert "L.get('brand'" in source


def test_course_without_brand_falls_back_to_motion_studio():
    result = run_course(CUP)
    assert result.returncode == 0, result.stderr
    assert "BRAND=Motion Studio" in result.stdout


def test_course_can_declare_its_own_brand():
    payload = load_cup()
    payload["brand"] = "Arachne"
    path = write_course(payload)
    result = run_course(path)
    assert result.returncode == 0, result.stderr
    assert "BRAND=Arachne" in result.stdout


def test_blender_brand_is_rejected_in_any_case():
    for spelling in ["Blender", "blender", "  BLENDER  "]:
        payload = load_cup()
        payload["brand"] = spelling
        path = write_course(payload)
        result = run_course(path)
        assert result.returncode != 0, spelling
        assert 'brand must not be "Blender"' in result.stderr, result.stderr


def test_empty_or_overlong_brand_is_rejected():
    for spelling in ["", "   ", "x" * 25]:
        payload = load_cup()
        payload["brand"] = spelling
        path = write_course(payload)
        result = run_course(path)
        assert result.returncode != 0, repr(spelling)
        assert "at most 24 characters" in result.stderr, result.stderr