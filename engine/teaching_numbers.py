"""Teaching-text numeric consistency checks (pure standard library, Blender-free).

A lesson can pass every geometry contract and still teach a wrong number: the
formal goblet prose once quoted heights +0.04 m away from the executed profile.
This module extracts numeric claims from lesson/target prose and checks them
against values derived from the same profile data:

  * ``z=<number>`` claims must equal a control-ring height
  * radius-flavoured claims (半径 / 收成 / 鼓到 / 外翻到 ...) must equal a ring radius
  * any ``<number> m`` claim must equal a ring radius, ring height, pairwise ring
    height difference, wall thickness or total height
  * ``<n> 条边`` / ``<n> 边形`` claims must equal the segment count

Rounding uses the decimal places written in the claim, so prose can quote
``0.589 m`` for a realised radius of 0.589276 m but never ``1.32`` for 1.28.
"""
import math
import re

Z_CLAIM = re.compile(r"z\s*=\s*(-?\d+(?:\.\d+)?)")
LEN_CLAIM = re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:m(?![a-zA-Z²³])|米)")
RADIUS_HINT = re.compile(
    r"(?:半径|收到|收成|收出|缩到|鼓到|外翻到|放到|收腰到|放粗到)\s*"
    r"(?:[\u4e00-\u9fff]{1,4}\s*)?(?:约\s*)?(-?\d+(?:\.\d+)?)\s*(?:m(?![a-zA-Z²³])|米)"
)
EDGE_CLAIM = re.compile(r"(\d+)\s*(?:条边|边形)")


def profile_payload(radii, zs, thickness=0.0, segments=32):
    """Derived geometry numbers a vessel lesson may quote."""
    return {
        "radii": [float(r) for r in radii],
        "zs": [float(z) for z in zs],
        "thickness": float(thickness),
        "segments": int(segments),
    }


def _matches(claim, candidates):
    text = claim.lstrip("-")
    decimals = len(text.split(".")[1]) if "." in text else 0
    want = float(claim)
    return any(abs(round(float(value), decimals) - want) < 1e-9 for value in candidates)


def _length_candidates(profile):
    radii = profile["radii"]
    zs = profile["zs"]
    values = list(radii) + list(zs)
    for i in range(len(zs)):
        for j in range(i + 1, len(zs)):
            values.append(abs(zs[j] - zs[i]))
    values.append(profile.get("thickness", 0.0))
    return values


def check_items(items, profile):
    """Return human-readable violations for (where, text) numeric claims."""
    radii = profile["radii"]
    zs = profile["zs"]
    lengths = _length_candidates(profile)
    segments = profile["segments"]
    violations = []
    for where, text in items:
        if not isinstance(text, str) or not text:
            continue
        for m in Z_CLAIM.finditer(text):
            if not _matches(m.group(1), zs):
                violations.append(f"{where}: z={m.group(1)} does not match any ring height {sorted(set(round(z, 4) for z in zs))}")
        for m in RADIUS_HINT.finditer(text):
            if not _matches(m.group(1), radii):
                violations.append(f"{where}: radius {m.group(1)} m does not match any ring radius {sorted(set(round(r, 4) for r in radii))}")
        for m in LEN_CLAIM.finditer(text):
            if not _matches(m.group(1), lengths):
                violations.append(f"{where}: length {m.group(1)} m is not derived from the profile")
        for m in EDGE_CLAIM.finditer(text):
            if int(m.group(1)) != segments:
                violations.append(f"{where}: count {m.group(1)} does not match segments={segments}")
    return violations


def lesson_text_items(lesson):
    """Every prose/title string in a lesson, with its location."""
    for key in ("title", "subtitle", "closing", "summary"):
        if lesson.get(key):
            yield key, lesson[key]
    for ci, ch in enumerate(lesson.get("chapters", [])):
        for key in ("title", "prep", "result"):
            if ch.get(key):
                yield f"chapter {ci + 1} {key}", ch[key]
        for si, step in enumerate(ch.get("steps", [])):
            if step.get("title"):
                yield f"chapter {ci + 1} step {si + 1} title", step["title"]


def target_text_items(target):
    """Every prose/title string in a declarative vessel target."""
    for key in ("title", "subtitle", "closing", "summary"):
        if target.get(key):
            yield key, target[key]
    meta = target.get("meta", {})
    for key in ("title", "subtitle", "closing", "summary"):
        if meta.get(key):
            yield f"meta.{key}", meta[key]
    for ci, ch in enumerate(target.get("chapters", [])):
        for key in ("title", "prep", "result"):
            if ch.get(key):
                yield f"chapter {ci + 1} {key}", ch[key]
        for ri, ring in enumerate(ch.get("rings", [])):
            for key in ("set_title", "move_title", "extrude_title", "scale_title"):
                if ring.get(key):
                    yield f"chapter {ci + 1} ring {ri + 1} {key}", ring[key]


def raises(violations):
    return ValueError("teaching numbers inconsistent: " + "; ".join(violations))