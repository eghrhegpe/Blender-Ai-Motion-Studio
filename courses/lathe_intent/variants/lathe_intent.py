"""Cross-shape generalization prototype for rotationally symmetric lathe vessels.

Four-shape round (see README): a single rotation-symmetric pipeline takes a
compact **styling intent** (proportion + typed features: waist / flare /
double-shoulder bulge) and produces a complete teaching lesson through the
existing production planner ``courses/goblet/variants/plan_vessel.py`` (which
is imported, never modified):

    styling intent -> analytic silhouette r(z) -> adaptive control rings
      -> existing plan_vessel -> real Blender export -> independent radial +
      axial feedback (subdivision compensation, optional ring insertion)
      -> frozen fill/finish contracts -> engine/check.py

Design rules enforced here:
  * No shape names or per-shape tuning constants live in this module; only a
    shared semantic token table (position / width / skew / span).
  * Non-rotational intents (asymmetric symmetry or offset features such as a
    handle / side spout) are rejected explicitly instead of being forced into
    a lathe profile.
"""
import argparse
import copy
import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LESSON_DIR = HERE.parent
ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from engine.toolchain import blender_command  # noqa: E402

GOBLET_VARIANTS = ROOT / "courses/goblet/variants"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


planner = _load("lathe_prod_plan_vessel", GOBLET_VARIANTS / "plan_vessel.py")
measure_mod = _load("lathe_measure_contracts", GOBLET_VARIANTS / "measure_contracts.py")

# Global feedback settings, shared by every shape (development + blind).  Intents
# are not allowed to override them, so blind shapes are not tuned per profile.
CONFIG = {
    "chord_tol": 0.010,
    "min_dz": 0.05,
    "accept_tol": 0.012,
    "axial_tol": 0.012,
    "key_height_tol": 0.025,
    "max_rings": 24,
    "max_iterations": 8,
    "relaxation": 0.85,
    "insert_min_gap": 0.03,
    "insert_error_factor": 1.4,
    "insert_min_error": 0.006,
}

CONTRACTS_PATH = HERE / "lathe_contracts.json"
EVIDENCE_PATH = HERE / "generalization_evidence.json"

# Shared semantic token tables (the only place qualitative words become numbers).
POSITION_TOKENS = {"lower": 0.36, "middle": 0.50, "upper": 0.64}
WIDTH_TOKENS = {"soft": 0.42, "standard": 0.33, "sharp": 0.24}
SKEW_TOKENS = {"bottom": 0.45, "even": 1.0, "top": 2.4}
SPAN_TOKENS = {"round": 0.5, "wide": 0.28}
ALLOWED_SYMMETRY = {"rotational"}
ALLOWED_FEATURES = {"waist", "flare", "bulge"}
OFFSET_FEATURES = {"handle", "spout", "side_spout", "offset_bulge", "asymmetric"}


class UnsupportedShapeError(ValueError):
    """The intent cannot be represented by a rotation-symmetric lathe profile."""


def smoothstep(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3.0 - 2.0 * u)


def _token(table, value, name):
    if value not in table:
        raise ValueError(f"unknown {name} token {value!r}; expected one of {sorted(table)}")
    return table[value]


class ShapeSpec:
    """Analytic target silhouette r(z) derived from a styling intent."""

    def __init__(self, intent):
        self.intent = intent
        symmetry = intent.get("symmetry", "rotational")
        if symmetry not in ALLOWED_SYMMETRY:
            raise UnsupportedShapeError(
                f"non-rotational symmetry {symmetry!r}: this planner only supports rotation-symmetric "
                "lathe profiles and refuses to approximate an asymmetric target")
        shape = intent.get("shape")
        if not isinstance(shape, dict):
            raise ValueError("intent.shape is required")
        self.height = round(float(shape["height"]), 2)
        self.base_z = round(float(shape["base_z"]), 2)
        self.top = round(self.base_z + self.height, 2)
        self.span = round(self.top - self.base_z, 2)
        if self.span <= 0:
            raise ValueError("shape height must be positive")
        self.base_r = float(shape["base_radius"])
        self.top_r = float(shape["top_radius"])
        self.wall = float(shape["wall"])
        self.segments = int(shape["segments"])
        features = shape.get("features")
        if not isinstance(features, list) or not features:
            raise ValueError("intent.shape.features must be a non-empty list")
        for feat in features:
            kind = feat.get("type")
            if kind in OFFSET_FEATURES:
                raise UnsupportedShapeError(
                    f"feature {kind!r} breaks rotational symmetry; refusing to force a lathe profile")
            if kind not in ALLOWED_FEATURES:
                raise UnsupportedShapeError(
                    f"unsupported feature type {kind!r}; supported: {sorted(ALLOWED_FEATURES)}")
            if feat.get("offset") not in (None, [0, 0], 0):
                raise UnsupportedShapeError(
                    f"feature {kind!r} carries a non-axis offset {feat.get('offset')!r}; "
                    "rotation-symmetric lathe profiles require offset-free features")
        if len(features) != 1:
            raise UnsupportedShapeError(
                f"composite features ({len(features)}) are outside this prototype; declare one primary feature")
        self.feature = features[0]
        self.kind = self.feature["type"]
        if self.kind == "waist":
            self.t0 = _token(POSITION_TOKENS, self.feature.get("position", "middle"), "position")
            self.win = _token(WIDTH_TOKENS, self.feature.get("width", "standard"), "width")
            self.pinch = float(self.feature.get("pinch", 0.5))
            if not 0.0 < self.pinch < 0.95:
                raise ValueError("waist pinch must be in (0, 0.95)")
            self.key_t = self.t0
        elif self.kind == "flare":
            self.exponent = _token(SKEW_TOKENS, self.feature.get("skew", "even"), "skew")
            self.key_t = 0.5  # median-radius height for monotonic flare
        else:  # bulge
            if int(self.feature.get("shoulders", 2)) != 2:
                raise UnsupportedShapeError("only double-shoulder (shoulders=2) bulges are supported")
            self.band = _token(SPAN_TOKENS, self.feature.get("span", "round"), "span")
            self.max_r = float(self.feature["max_radius"])
            if self.max_r <= max(self.base_r, self.top_r):
                raise ValueError("bulge.max_radius must exceed base and top radii")
            self.key_t = 0.5

    def r_t(self, t):
        t = min(1.0, max(0.0, float(t)))
        env = self.base_r + (self.top_r - self.base_r) * t
        if self.kind == "flare":
            return self.base_r + (self.top_r - self.base_r) * (t ** self.exponent)
        if self.kind == "waist":
            w_lo = min(self.win, self.t0) or 1e-6
            w_hi = min(self.win, 1.0 - self.t0) or 1e-6
            d = (t - self.t0) / (w_lo if t < self.t0 else w_hi)
            if abs(d) >= 1.0:
                bump = 0.0
            else:
                bump = math.cos(math.pi * 0.5 * d) ** 2
            return env * (1.0 - self.pinch * bump)
        # double-shoulder bulge: rise to max_r, broad belly, fall to top_r
        a = self.band
        if t < a:
            return self.base_r + (self.max_r - self.base_r) * smoothstep(t / a)
        if t > 1.0 - a:
            return self.top_r + (self.max_r - self.top_r) * smoothstep((1.0 - t) / a)
        return self.max_r

    def r(self, z):
        t = (float(z) - self.base_z) / self.span
        return self.r_t(t)

    @property
    def key_z(self):
        """Height where the semantic key feature lives (waist min, flare half, bulge max)."""
        if self.kind == "flare":
            total = self.top_r - self.base_r
            if total <= 0:
                raise ValueError("flare feature expects expanding radius (top_radius > base_radius)")
            target = self.base_r + total * 0.5
            lo, hi = 0.0, 1.0
            for _ in range(40):
                mid = (lo + hi) / 2.0
                if self.r_t(mid) < target:
                    lo = mid
                else:
                    hi = mid
            return round(self.base_z + (lo + hi) / 2.0 * self.span, 4)
        return round(self.base_z + self.key_t * self.span, 4)

    def dense_samples(self, step=0.03):
        # Keep the production np.arange grid and close the explicit domain stop.
        zs = list(np.arange(self.base_z + 0.05, self.top - 0.015, step))
        zs.append(self.top - 0.015)
        return sorted(set(round(float(z), 4) for z in zs))

    def build_probes(self):
        """Generic probes derived from the intent silhouette (no per-shape coordinates)."""
        # Radial probe: centre of the broadest interior belly band (away from rim).
        zs = [self.base_z + self.span * u / 100.0 for u in range(15, 95)]
        radii = [self.r(z) for z in zs]
        rmax = max(radii)
        near = [z for z, r in zip(zs, radii) if r >= rmax - 1e-4]
        z_rad = round((min(near) + max(near)) / 2.0, 2)
        top_from = round(self.top + 0.34, 2)
        bottom_from = round(self.base_z - 0.32, 2)
        wall = self.wall
        return {
            "fill": [
                {"name": "顶部开放并直达底面", "from": [0, 0, top_from], "dir": [0, 0, -1], "tol": 0.01},
                {"name": "底面已封闭", "from": [0, 0, bottom_from], "dir": [0, 0, 1], "tol": 0.01},
                {"name": "控制网格单层壁", "from": [0, 0, z_rad], "dir": [1, 0, 0], "tol": 0.01},
            ],
            "finish": [
                {"name": "顶部开放且内腔到底", "from": [0, 0, top_from], "dir": [0, 0, -1], "tol": 0.01},
                {"name": "底面封闭并有双层壁", "from": [0, 0, bottom_from], "dir": [0, 0, 1], "tol": 0.01},
                {"name": f"壁厚约 {wall:.2f} m（+X）", "from": [0, 0, z_rad], "dir": [1, 0, 0], "tol": 0.01},
                {"name": f"壁厚约 {wall:.2f} m（-X）", "from": [0, 0, z_rad], "dir": [-1, 0, 0], "tol": 0.01},
            ],
        }


def adaptive_rings(surface, chord_tol=CONFIG["chord_tol"], min_dz=CONFIG["min_dz"]):
    """Place rings where the chord deviates from r(z) beyond chord_tol."""

    def split(a, b):
        dz = b - a
        ra, rb = surface.r(a), surface.r(b)
        dev = 0.0
        for k in (1, 2, 3, 4):
            u = k / 5.0
            dev = max(dev, abs(surface.r(a + dz * u) - (ra + (rb - ra) * u)))
        if dev > chord_tol and dz >= 1.7 * min_dz:
            mid = round((a + b) / 2.0, 2)
            if a < mid < b:
                return split(a, mid) + split(mid, b)
        return [a]

    zs = split(surface.base_z, surface.top)
    zs.append(surface.top)
    rings = sorted(set(round(z, 2) for z in zs))
    # Always keep the semantic key height as a ring (waist min / bulge max / flare half).
    key = round(surface.key_z, 2)
    if key not in rings and surface.base_z + 0.02 <= key <= surface.top - 0.02:
        if min(abs(key - z) for z in rings) >= 0.025:
            rings = sorted(rings + [key])
    return rings


def _split_chapters(surface, ring_zs):
    """Two profile chapters split at the semantic key feature (or median ring)."""
    key = round(surface.key_z, 2)
    k = min(range(len(ring_zs)), key=lambda i: abs(ring_zs[i] - key))
    k = max(2, min(k + 1, len(ring_zs) - 2)) if len(ring_zs) >= 4 else 2
    return k


CHAPTER_TITLES = {
    "waist": ("起形与下半身", "收腰与上半身"),
    "bulge": ("起形与下肩", "鼓腹上肩与口沿"),
    "flare": ("起形与下段", "外扩上段与口沿"),
}


def build_target(surface, title, object_name, ring_zs, ring_radii, name):
    """Build a declarative FILL-route target consumable by the production planner."""
    probes = surface.build_probes()
    k = _split_chapters(surface, ring_zs)
    n = len(ring_zs)
    chunk_ranges = [(0, k), (k, n)]
    titles = CHAPTER_TITLES[surface.kind]
    chapters = []
    # Extreme ring used by prose (min radius for waist, max otherwise).
    if surface.kind == "waist":
        ext = min(range(n), key=lambda i: ring_radii[i])
    else:
        ext = max(range(n), key=lambda i: ring_radii[i])

    for ci, (a, b) in enumerate(chunk_ranges):
        rings_decl = []
        for j, i in enumerate(range(a, b)):
            entry = {"radius": round(float(ring_radii[i]), 4), "z": round(float(ring_zs[i]), 4)}
            if i == 0:
                entry["set_title"] = "底面圆环"
                entry["move_title"] = "抬到底面高度"
            else:
                entry["scale_title"] = f"第 {ci + 1} 段第 {j + 1} 圈"
            rings_decl.append(entry)
        count = b - a
        if ci == 0:
            prep = (
                "按造型意图起形：从一片没有面的圆环起形，缩小到半径 {r0:.2f} m，抬到 z={z0:.2f} 当真底面；"
                f"进入编辑模式后沿 +Z 逐段挤出并缩放，本段共 {count} 个控制环。"
            )
            result = (
                f"本段由 {count} 个控制环组成：从 z={{z0:.2f}} 的半径 {{r0:.2f}} m 起，"
                f"经 {{h0:.2f}} m 高的轮廓过渡到 z={{z{b - 1}:.2f}} 的半径 {{r{b - 1}:.3f}} m。"
            )
        else:
            prep = (
                f"继续沿 +Z 挤出完成上半轮廓：本段共 {count} 个控制环，"
                f"从 z={{z{a}:.2f}} 的半径 {{r{a}:.3f}} m 挤出到顶部。"
            )
            result = (
                f"本段由 {count} 个控制环组成：从 z={{z{a}:.2f}} 的半径 {{r{a}:.3f}} m 过渡到"
                f"顶部 z={{z{b - 1}:.2f}} 的半径 {{r{b - 1}:.3f}} m，顶部保持开放。"
            )
        if a <= ext < b:
            noun = "造型最窄" if surface.kind == "waist" else "造型最宽"
            result += f"{noun}处出现在 z={{z{ext}:.2f}} 的半径 {{r{ext}:.3f}} m。"
        chapters.append({
            "kind": "profile", "title": titles[ci], "prep": prep, "result": result, "rings": rings_decl,
        })

    chapters.append({
        "kind": "fill", "title": "F 填面封住底面",
        "prep": (
            "现在整只器皿只有最底下一圈是开放的。用 Alt+左键沿着底部边界选中整圈"
            "（{segments} 条边），按 F 把这一圈填成一个 {segments} 边形封住底面；"
            "这一章的模型仍是未加修改器的控制网格，方便直接检查顶部开放、底面封闭。"
        ),
        "result": (
            "底部边界环被一个 {segments} 边形封住，顶部保持开放；控制网格上从顶部放一束竖直射线"
            "能一路落到底面，从底面下方往上则立刻撞到封底。"
        ),
        "probes": probes["fill"], "tol": 0.005,
        "titles": {"loop": "选中最底部边界环", "fill": "F 填面封住底面", "exit": "返回物体模式"},
        "loop_view": [18, -14], "exit_view": [18, 16],
    })
    offset = float(surface.intent.get("offset", -1))
    # The CIRC → E Z → FILL cage has inward-facing normals in the verified
    # three profiles. Offset is relative to the normal, not the object centre.
    thickness_note = (
        "本路线原薄壳法线朝内，偏移 -1 向外增厚并保留原内腔表面"
        if offset == -1 else "偏移相对于表面法线定义，检查原表面与新增厚度的位置"
    )
    chapters.append({
        "kind": "finish", "title": "细分与实体化",
        "prep": (
            "回到物体模式收尾：先加一级细分曲面把逐圈挤出的折线拉成连续曲面，"
            "再实体化 {wall:.2f} m 生成器壁：" + thickness_note + "；最后平滑着色。"
        ),
        "result": (
            f"细分曲面 → 实体化 {{wall:.2f}} m：顶部保留开放内腔，器壁与底面出现约 {{wall:.2f}} m 的真实厚度，"
            f"最大半径环在 z={{z{ext}:.2f}} 的半径 {{r{ext}:.3f}} m、总高到 z={{top:.2f}} m，{title}完成。"
        ),
        "subsurf": int(surface.intent.get("subsurf", 1)),
        "offset": offset,
        "thickness": surface.wall,
        "probes": probes["finish"],
        "titles": {"sub": "添加一级细分曲面", "solid": "实体化生成器壁", "smooth": "平滑着色"},
    })
    meta = {
        "title": title, "number": str(surface.intent.get("number", "10")),
        "subtitle": surface.intent.get("subtitle", "造型意图推导旋转对称器皿"),
        "closing": surface.intent.get("closing", title),
        "summary": surface.intent.get("summary", "由造型意图与真实成品反馈生成"),
        "color": surface.intent.get("color", [0.22, 0.51, 0.58]),
        "material": surface.intent.get("material", "glaze"),
        "view": surface.intent.get("view", [18, 16]),
        "hero": surface.intent.get("hero", [-8, 18, 16]),
    }
    return {
        "name": name, "object": object_name, "segments": surface.segments,
        "meta": meta, "chapters": chapters,
    }


def provisional_contracts(name, surface):
    fill_n = len(surface.build_probes()["fill"])
    finish_n = len(surface.build_probes()["finish"])
    return {name: {
        "fill": {"modifiers": [], "rays": [[1.0]] * fill_n},
        "finish": {
            "size": [1.0, 1.0, surface.top], "center": [0, 0, (surface.base_z + surface.top) / 2],
            "tol": 0.008, "symmetric": ["X", "Y"], "modifiers": ["SUBSURF", "SOLIDIFY"],
            "rays": [[1.0, 1.0]] * finish_n,
        },
    }}


def export_lesson(blender, lesson_path):
    proc = subprocess.run(
        [blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
         "--python", str(ROOT / "engine/export.py"), "--", str(lesson_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    if proc.returncode != 0:
        raise RuntimeError("export failed:\n" + proc.stdout[-2000:] + proc.stderr[-2000:])


def evaluated_snapshot(lesson_path):
    out = Path(lesson_path).resolve().parent / "output" / Path(lesson_path).stem
    wire = json.loads((out / "wire.json").read_text(encoding="utf-8"))
    _meshes, snaps = json.loads((out / "mesh.json").read_text(encoding="utf-8"))
    return measure_mod.evaluated(snaps[-1], wire)


def measure_case(surface, lesson_path, object_name, sample_zs):
    """Radial outer silhouette + axial rim/key-feature heights of the evaluated mesh."""
    verts, tris = evaluated_snapshot(lesson_path)[object_name]
    radial = []
    measured = []
    for z in sample_zs:
        hits = measure_mod.ray_hits(verts, tris, [0, 0, float(z)], [1, 0, 0])
        r = float(hits[0]) if hits else None
        measured.append(r)
        target = surface.r(z)
        radial.append({"z": round(float(z), 4), "target": round(target, 4),
                       "measured": None if r is None else round(r, 4),
                       "error": None if r is None else round(r - target, 4)})
    errs = [abs(row["error"]) for row in radial if row["error"] is not None]
    worst = max((row for row in radial if row["error"] is not None), key=lambda row: abs(row["error"]))
    radial_stats = {
        "max_abs_error": round(max(errs), 4),
        "rms_error": round(math.sqrt(sum(e * e for e in errs) / len(errs)), 4),
        "worst_z": worst["z"], "worst_error": worst["error"],
    }
    z_max = float(verts[:, 2].max())
    z_min = float(verts[:, 2].min())
    # Measured key height from the dense silhouette (min/max or median-radius crossing).
    usable = [(row["z"], row["measured"]) for row in radial if row["measured"] is not None]
    if surface.kind == "waist":
        key_measured = min(usable, key=lambda pair: pair[1])[0]
    elif surface.kind == "bulge":
        # A wide belly plateau has no unique argmax; use the centre of the near-max band.
        plateau_r = max(r for _, r in usable)
        band = [z for z, r in usable if r >= plateau_r - 0.01]
        key_measured = (min(band) + max(band)) / 2.0
    else:
        mid_r = (surface.base_r + surface.top_r) / 2.0
        key_measured = None
        for (z0, r0), (z1, r1) in zip(usable, usable[1:]):
            if (r0 - mid_r) * (r1 - mid_r) <= 0 and r1 != r0:
                key_measured = round(z0 + (mid_r - r0) / (r1 - r0) * (z1 - z0), 4)
                break
        if key_measured is None:
            key_measured = usable[0][0]
    axial = {
        "intent_top_z": surface.top,
        "measured_z_max": round(z_max, 4),
        "measured_z_min": round(z_min, 4),
        "rim_height_error": round(z_max - surface.top, 4),
        "key_height_intent": round(surface.key_z, 4),
        "key_height_measured": round(float(key_measured), 4),
        "key_height_error": round(float(key_measured) - surface.key_z, 4),
    }
    return radial, radial_stats, axial


def _interp_xy(xs, ys, x):
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            t = (x - xs[i]) / (xs[i + 1] - xs[i])
            return ys[i] + (ys[i + 1] - ys[i]) * t
    return ys[-1]


def _plan_export(blender, target, contracts, lesson_path):
    lesson = planner.plan(target, contracts)
    lesson_path.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    export_lesson(blender, lesson_path)
    return lesson


def run_case(intent_path, contracts_store, blender=None, verbose=True):
    intent = json.loads(Path(intent_path).read_text(encoding="utf-8"))
    name, object_name = intent["name"], intent["object"]
    blender = blender or blender_command()
    try:
        surface = ShapeSpec(intent)
    except UnsupportedShapeError as exc:
        if verbose:
            print(f"{name}: REJECTED - {exc}", flush=True)
        return {"group": intent.get("group", "development"), "status": "rejected",
                "reason": str(exc), "object": object_name}

    ring_zs = adaptive_rings(surface)
    ring_radii = [surface.r(z) for z in ring_zs]
    sample_zs = sorted(set(surface.dense_samples()))
    lesson_path = LESSON_DIR / f"{name}.json"
    contracts = provisional_contracts(name, surface)
    history = []
    converged = False
    for it in range(1, CONFIG["max_iterations"] + 1):
        target = build_target(surface, intent.get("title", object_name), object_name,
                              ring_zs, ring_radii, name)
        _plan_export(blender, target, contracts, lesson_path)
        radial, rstats, axial = measure_case(surface, lesson_path, object_name, sample_zs)
        history.append({
            "iteration": it, "ring_count": len(ring_zs),
            "ring_z": [round(z, 4) for z in ring_zs],
            "control_radii": [round(r, 4) for r in ring_radii],
            "radial": {**rstats, "error_curve": radial},
            "axial": axial,
        })
        ok_radial = rstats["max_abs_error"] <= CONFIG["accept_tol"]
        ok_axial = (abs(axial["rim_height_error"]) <= CONFIG["axial_tol"]
                    and abs(axial["key_height_error"]) <= CONFIG["key_height_tol"])
        if verbose:
            print(f"[{name}] iter {it}: rings={len(ring_zs)} radial_max={rstats['max_abs_error']} "
                  f"rms={rstats['rms_error']} rim_err={axial['rim_height_error']} "
                  f"key_err={axial['key_height_error']}", flush=True)
        if ok_radial and ok_axial:
            converged = True
            break
        # Radial residual compensation at existing rings (damped).
        rows = [row for row in radial if row["error"] is not None]
        ez = [row["z"] for row in rows]
        residual = [-row["error"] for row in rows]  # target - measured
        lam = CONFIG["relaxation"]
        ring_radii = [max(0.015, r + lam * _interp_xy(ez, residual, z))
                      for z, r in zip(ring_zs, ring_radii)]
        # Insert a ring at the worst served location if it is still too far from every ring.
        if (rstats["max_abs_error"] > CONFIG["accept_tol"] * CONFIG["insert_error_factor"]
                and rstats["max_abs_error"] > CONFIG["insert_min_error"]
                and len(ring_zs) < CONFIG["max_rings"]):
            worst = max(rows, key=lambda row: abs(row["error"]))
            if min(abs(worst["z"] - z) for z in ring_zs) > CONFIG["insert_min_gap"]:
                insert_z = round(worst["z"], 2)
                if (insert_z not in ring_zs and surface.base_z < insert_z < surface.top
                        and min(abs(insert_z - z) for z in ring_zs) > 0.02):
                    old_zs, old_rs = list(ring_zs), list(ring_radii)
                    ring_zs = sorted(old_zs + [insert_z])
                    ring_radii = [_interp_xy(old_zs, old_rs, z) for z in ring_zs]
                    idx = ring_zs.index(insert_z)
                    ring_radii[idx] = max(
                        0.015, _interp_xy(old_zs, old_rs, insert_z) + (worst["target"] - worst["measured"]))
                    if verbose:
                        print(f"  [{name}] insert ring z={insert_z} (error {worst['error']})", flush=True)
        # Axial rim compensation: move the top ring so the evaluated rim meets the intent height.
        rim_res = surface.top - axial["measured_z_max"]
        if abs(rim_res) > 0.004:
            new_top = round(ring_zs[-1] + rim_res, 2)
            if new_top > ring_zs[-2] + 0.02:
                ring_zs[-1] = new_top
    if not converged:
        raise RuntimeError(f"{name}: did not converge in {CONFIG['max_iterations']} iterations")

    final_target = build_target(surface, intent.get("title", object_name), object_name,
                                ring_zs, ring_radii, name)
    target_path = HERE / f"target_{name}.json"
    target_path.write_text(json.dumps(final_target, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    frozen = measure_mod.measure(final_target, lesson_path)
    contracts_store[name] = frozen
    CONTRACTS_PATH.write_text(json.dumps(contracts_store, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lesson = _plan_export(blender, final_target, contracts_store, lesson_path)
    checked = subprocess.run(
        [sys.executable, str(ROOT / "engine/check.py"), str(lesson_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    check_ok = checked.returncode == 0 and "geometry OK" in checked.stdout
    radial, rstats, axial = measure_case(surface, lesson_path, object_name, sample_zs)
    steps = sum(len(ch["steps"]) for ch in lesson["chapters"])
    if verbose:
        print(f"[{name}] FINAL: rings={len(ring_zs)} steps={steps} radial_max={rstats['max_abs_error']} "
              f"rim_err={axial['rim_height_error']} key_err={axial['key_height_error']} "
              f"geometry={'OK' if check_ok else 'FAIL'}", flush=True)
    if not check_ok:
        raise RuntimeError(f"{name} failed engine/check.py:\n{checked.stdout}\n{checked.stderr}")
    return {
        "group": intent.get("group", "development"),
        "status": "passed",
        "split_note": intent.get("split_note", ""),
        "shape": {
            "height": surface.height, "base_z": surface.base_z, "top_z": surface.top,
            "base_radius": surface.base_r, "top_radius": surface.top_r,
            "feature_kind": surface.kind, "feature": surface.feature, "key_z": round(surface.key_z, 4),
        },
        "decided": {
            "ring_count": len(ring_zs), "ring_z": [round(z, 4) for z in ring_zs],
            "control_radii": [round(r, 4) for r in ring_radii],
            "max_control_radius": round(max(ring_radii), 4),
            "steps": steps,
        },
        "iterations": history,
        "final": {
            "radial": rstats, "axial": axial,
            "geometry_check": "OK" if check_ok else checked.stdout[-400:],
            "check_stdout": checked.stdout.strip().splitlines()[-3:],
            "error_curve": radial,
        },
        "frozen_contracts": frozen,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--intent", action="append", help="intent JSON path (repeatable)")
    parser.add_argument("--all", action="store_true", help="run development, blind and boundary intents")
    parser.add_argument("--blender", default=None)
    args = parser.parse_args(argv)
    intents = [Path(p) for p in (args.intent or [])]
    if args.all or not intents:
        # Generic discovery: development shapes first, blind next, boundary last.
        rank = {"development": 0, "blind": 1, "boundary": 2}
        discovered = []
        for path in sorted(LESSON_DIR.glob("intent_*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            discovered.append((rank.get(doc.get("group"), 9), doc.get("name", path.stem), path))
        intents.extend(path for _, _, path in sorted(discovered))
    contracts_store = {}
    if CONTRACTS_PATH.exists():
        contracts_store = json.loads(CONTRACTS_PATH.read_text(encoding="utf-8"))
    evidence = {"config": CONFIG, "semantic_tokens": {
        "position": POSITION_TOKENS, "width": WIDTH_TOKENS, "skew": SKEW_TOKENS, "span": SPAN_TOKENS},
        "cases": {}}
    for path in intents:
        result = run_case(path, contracts_store, args.blender)
        evidence["cases"][json.loads(path.read_text(encoding="utf-8"))["name"]] = result
    evidence["summary"] = {
        "passed": sorted(k for k, v in evidence["cases"].items() if v["status"] == "passed"),
        "rejected": sorted(k for k, v in evidence["cases"].items() if v["status"] == "rejected"),
    }
    EVIDENCE_PATH.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(evidence["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()