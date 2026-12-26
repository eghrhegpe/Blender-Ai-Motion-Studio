"""The quarry comparison has to fail when it should, or it is only a printout."""
import importlib.util
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "quarry_compare", ROOT / "workbench" / "quarry-detail-cmd" / "compare.py")


def load():
    module = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(module)
    return module


def test_concave_face_area_matches_hand_count():
    compare = load()
    # An L-shaped planar face: 3x3 minus 2x2. A fan from vertex 0 counts 11, not 5.
    pts = [(0, 0, 0), (3, 0, 0), (3, 1, 0), (1, 1, 0), (1, 3, 0), (0, 3, 0)]
    assert math.isclose(compare.face_area(tuple(range(6)), pts), 5.0, rel_tol=1e-12)


def test_convex_face_area_unchanged():
    compare = load()
    pts = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0)]
    assert math.isclose(compare.face_area(tuple(range(4)), pts), 4.0, rel_tol=1e-12)


def test_tiny_face_relative_gap_does_not_fail():
    compare = load()
    text, bad = compare.multiset_delta([0.000239], [0.000240], "面积", compare.MAX_AREA_ABS)
    assert not bad, text


def test_shifted_vertex_set_fails():
    compare = load()
    _, bad = compare.multiset_delta([0.177], [0.048], "边长", compare.MAX_EDGE_ABS)
    assert bad


def test_tower_inset_stays_inside_the_tapered_top():
    ref = load_rule()
    spec = dict(radius=0.0786, segments=9, shrink=0.72, bevel=0.008)
    thickness, depth = ref.tower_inset(spec["radius"], spec["segments"],
                                       spec["shrink"], spec["bevel"])
    inradius = (spec["radius"] * spec["shrink"] * math.cos(math.pi / spec["segments"])
                - spec["bevel"])
    assert 0 < thickness < inradius, (thickness, inradius)
    assert 0 < depth < thickness          # shallow dish, not a hole through the part
    # The published film's absolute 0.16 m is more than twice the top face radius.
    assert 0.16 > 2 * spec["radius"] * spec["shrink"]


def load_rule():
    spec = importlib.util.spec_from_file_location(
        "quarry_inset", ROOT / "workbench" / "quarry-detail-cmd" / "inset_rule.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module