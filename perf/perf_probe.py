#!/usr/bin/env python3
"""Performance microscope: deterministic L0 contracts + budgeted L1 probes.

Usage:
    python perf/perf_probe.py                 # L0 contracts + all L1 probes (about 60 s)
    python perf/perf_probe.py --level L0      # deterministic operation-count contracts
    python perf/perf_probe.py --level L1      # wall-time probes with hard budgets
    python perf/perf_probe.py --probe P05     # one probe
    python perf/perf_probe.py --json out.json # also write the machine-readable report

Design rules (see docs/PERFORMANCE.md):
  * L0 is the gate: operation counts are deterministic, machine speed does not matter.
    Each scenario drives the real render pipeline on a tiny synthetic fixture and counts
    uploads / draws / font loads / history scans / snapshot parses.
  * L1 is the microscope: wall-time probes with hard per-probe budgets.  If a probe cannot
    finish inside its budget the timeout itself is recorded as evidence.  Growth slopes
    subtract the fixed floor (empty-scene cost) and use repeated samples.
  * Fixtures are generated from pure Python (no Blender, no GPU vendor dependency) so the
    suite runs anywhere.  P07 mirrors the largest real skirt snapshot (50,688 rows).
"""

import argparse
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
CONTRACTS = ROOT / "perf" / "contracts.json"

# Hard wall-clock budgets (seconds).  L0 targeted at 1-5 s, L1 total <= 50 s.
L0_BUDGET_S = 8.0
L1_PROBES = [
    # id,   title,                          budget_s
    ("P01", "空场景（固定像素/回读成本）", 3.0),
    ("P02", "静止立方体", 4.0),
    ("P03", "仅字幕/面板变化（UI 合成层）", 4.0),
    ("P04", "仅镜头旋转（几何不变）", 5.0),
    ("P05", "网格倍增（100→2000→16000 面）", 8.0),
    ("P06", "分辨率倍增（480×405→960×810→1440×1215）", 8.0),
    ("P07", "裙子级极端快照（50,688 行）+ 密集叠加层", 10.0),
    ("P08", "时间轴/步数倍增（导入期全局扫描）", 8.0),
]
PROBE_BUDGET = {pid: budget for pid, _, budget in L1_PROBES}
PROBE_TITLE = {pid: title for pid, title, _ in L1_PROBES}

FIXTURE_COURSE = "perfblock"

# --------------------------------------------------------------------------- fixture


def _cube():
    """Unit cube: 8 vertices, 12 triangles, 6 quads, per-face normals (36 rows)."""
    import numpy as np

    verts = np.array([
        [-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1],
        [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1],
    ], dtype=float)
    quads = [
        ([0, 3, 2, 1], [0, 0, -1]), ([4, 5, 6, 7], [0, 0, 1]),
        ([0, 1, 5, 4], [0, -1, 0]), ([2, 3, 7, 6], [0, 1, 0]),
        ([0, 4, 7, 3], [-1, 0, 0]), ([1, 2, 6, 5], [1, 0, 0]),
    ]
    rows, tris, faces, edges = [], [], [], set()
    for q, n in quads:
        faces.append(q)
        for a, b, c in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
            tris.append([a, b, c, len(faces) - 1])
            for k in (a, b, c):
                rows.append([*verts[k], *n, 0])
        for a, b in zip(q, q[1:] + q[:1]):
            edges.add((min(a, b), max(a, b)))
    return verts.tolist(), sorted(map(list, edges)), faces, tris, rows


def write_fixture(root, name=FIXTURE_COURSE):
    """Create a tiny self-contained course + exported geometry without Blender."""
    root = Path(root)
    course_dir = root / "courses" / name
    out = course_dir / "output" / name
    out.mkdir(parents=True, exist_ok=True)
    lesson = {
        "title": "性能夹具",
        "view": [30, 22],
        "color": [0.85, 0.58, 0.35],
        "chapters": [{"title": "基础", "steps": [
            {"cmd": "ADD", "title": "添加方块"},
            {"cmd": "S Z 0.3", "title": "压薄方块"},
            {"cmd": "TAB", "title": "进入编辑模式"},
            {"cmd": "BEVEL 0.06 3", "title": "倒角"},
            {"cmd": "EXIT", "title": "退出编辑"},
        ]}],
    }
    src = course_dir / f"{name}.json"
    src.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf8")

    verts, edges, faces, tris, rows = _cube()
    unit = [[0, 0, 0], [0, 0, 0], [1, 1, 1]]  # [loc, rot, scale]
    meshes = {"Cube": rows, "Cube-4": rows}
    snaps = [
        [],
        [["Cube", *unit, "立方体"]],
        [["Cube", *unit, "立方体"]],
        [["Cube", *unit, "立方体"]],
        [["Cube-4", *unit, "立方体"]],
        [["Cube-4", *unit, "立方体"]],
    ]
    (out / "mesh.json").write_text(json.dumps([meshes, snaps]), encoding="utf8")

    rec = lambda mode, target, sel: dict(mode=mode, target=target, v=verts, e=edges, f=faces, sel=sel)
    topo = [
        None,
        None,
        rec("EDGE", None, [[], [], []]),
        rec("EDGE", [0, 0, 0.3], [[], [0, 1], [0]]),
        rec("EDGE", None, [[], [], []]),
    ]
    (out / "topology.json").write_text(json.dumps(topo), encoding="utf8")
    wire = {k: [verts, edges, tris] for k in meshes}
    (out / "wire.json").write_text(json.dumps(wire), encoding="utf8")
    return src


def write_chain_fixture(root, steps, name="chain", tris=2000):
    """A course with N steps sharing one dense sheet mesh: used by P08 import scaling."""
    root = Path(root)
    course_dir = root / "courses" / name
    out = course_dir / "output" / name
    out.mkdir(parents=True, exist_ok=True)
    body = [{"cmd": "ADD", "title": "添加方块"}]
    for i in range(steps - 1):
        body.append({"cmd": "S Z 1", "title": f"压薄方块{i + 2}"})
    lesson = {"title": "步数夹具", "view": [30, 22], "color": [0.85, 0.58, 0.35],
              "chapters": [{"title": "基础", "steps": body}]}
    src = course_dir / f"{name}.json"
    src.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf8")
    arr, _P, _N, _rows, _cols = _sheet_mesh(tris)
    rows = [[float(x) for x in row] for row in arr]
    verts, edges, faces, tris_list, _ = _cube()
    unit = [[0, 0, 0], [0, 0, 0], [1, 1, 1]]
    meshes = {"Cube": rows}
    snaps = [[]] + [[["Cube", *unit, "立方体"]] for _ in range(steps)]
    (out / "mesh.json").write_text(json.dumps([meshes, snaps]), encoding="utf8")
    (out / "topology.json").write_text(json.dumps([None] * (steps + 1)), encoding="utf8")
    (out / "wire.json").write_text(json.dumps({"Cube": [verts, edges, tris_list]}), encoding="utf8")
    return src


def course_path(fixture, name=FIXTURE_COURSE):
    return Path(fixture) / "courses" / name / f"{name}.json"


def load_cut(fixture, name=FIXTURE_COURSE):
    """Import the real cut/film pipeline against a fixture, in the current process."""
    os.chdir(fixture)
    if str(ENGINE) not in sys.path:
        sys.path.insert(0, str(ENGINE))
    sys.argv = ["perf_probe", str(course_path(fixture, name))]
    import cut  # noqa: F401  (reads sys.argv and cwd via scene.py)
    import perf
    return cut, perf


def _cube_rows_for_film(fixture):
    import numpy as np
    _, _, _, _, rows = _cube()
    a = np.array(rows, dtype="f")
    tag = np.ones((len(a), 1), dtype="f")
    mid = np.zeros((len(a), 1), dtype="f")
    return [np.column_stack([a[:, :3], a[:, 3:6], tag, mid])]


def camera_basis(k=0):
    az = math.radians(30 + 4 * k)
    el = math.radians(22)
    c, s, h, g = math.cos(az), math.sin(az), math.sin(el), math.cos(el)
    return (np_array([c, s, 0]), np_array([-s * h, c * h, g]), np_array([s * g, -c * g, h]))


def np_array(v):
    import numpy as np
    return np.array(v, dtype=float)


def render_call(gpu, rows, k=0):
    right, up, eye = camera_basis(k)
    return gpu.render(rows, right, up, eye, np_array([480, 405]), 200.0,
                      np_array([0.85, 0.58, 0.35]), 0.0, 0.0, 1.0, [], None, [])


# --------------------------------------------------------------------------- L0 scenarios


def _static_t(cut):
    return cut.at[0] + 0.9 * cut.lengths[0]


def _clear_viewport_cache(cut):
    clear = getattr(cut.viewport, "cache_clear", None)
    if clear:
        clear()


def measure_counts(perf):
    """The producer spells out registered zeros; readers never infer them."""
    observed = perf.snapshot()
    return {**dict.fromkeys(COUNTER_KEYS, 0), **observed}


def scenario_static_shot(cut, perf, frames=5):
    """Identical frame requested repeatedly: 3D must be drawn once, warm frames cost 0 ops."""
    _clear_viewport_cache(cut)
    cut.gpu.reset_upload_cache()
    perf.reset()
    t = _static_t(cut)
    first = cut.shot(t)
    c_first = measure_counts(perf)
    perf.reset()
    for _ in range(frames - 1):
        cut.shot(t)
    c_rest = measure_counts(perf)
    assert first.size == (1440, 810), first.size
    return dict(first=c_first, rest=c_rest, frames=frames, size=list(first.size))


def scenario_camera_only(perf, gpu, fixture, frames=5):
    """Same geometry rows, rotating camera: draw each frame, upload the mesh once."""
    gpu.reset_upload_cache()
    perf.reset()
    rows = _cube_rows_for_film(fixture)
    for k in range(frames):
        render_call(gpu, rows, k)
    return dict(frames=frames, counters=measure_counts(perf))


def scenario_distinct_frames(cut, perf, frames=5):
    """Every frame advances the shot inside a morph step: distinct scene_time -> cache miss."""
    cut.gpu.reset_upload_cache()
    perf.reset()
    for k in range(frames):
        _clear_viewport_cache(cut)
        cut.shot(cut.at[1] + (0.15 + 0.12 * k))
    return dict(frames=frames, counters=measure_counts(perf))


def scenario_hero_frame(cut, perf, frames=1):
    """One title-card frame: hero() reuses the final geometry/names instead of rescanning history."""
    cut.gpu.reset_upload_cache()
    perf.reset()
    cut.hero(0.5)
    return dict(frames=frames, counters=measure_counts(perf))


def scenario_magnifier_frame(cut, perf, frames=1):
    """A BEVEL frame with a target pays an extra scene render for the detail inset."""
    perf.reset()
    _clear_viewport_cache(cut)
    cut.gpu.reset_upload_cache()
    cut.shot(cut.at[3] + 0.6 * cut.lengths[3])
    return dict(frames=frames, counters=measure_counts(perf))


def run_l0(fixture):
    """Drive the real pipeline and return per-scenario operation counters."""
    cut, perf = load_cut(fixture)
    import gpu

    FRAMES = 5
    results = {}
    results["_import"] = measure_counts(perf)

    results["static_shot"] = scenario_static_shot(cut, perf, FRAMES)
    results["camera_only"] = scenario_camera_only(perf, gpu, fixture, FRAMES)
    results["distinct_frames"] = scenario_distinct_frames(cut, perf, FRAMES)
    results["hero_frame"] = scenario_hero_frame(cut, perf)
    results["magnifier_frame"] = scenario_magnifier_frame(cut, perf)

    # Aggregated contracts: warm frames load no fonts; no frame re-parses mesh.json.
    c_rest = results["static_shot"]["rest"]
    results["font_warm"] = {"rest": {"font.load": c_rest.get("font.load", 0)}}
    parse_total = sum(results[name][group]["snapshot.file_parse"]
                      for name, groups in L0_GROUPS.items()
                      if name not in ("font_warm", "snapshot_frames")
                      for group in groups)
    results["snapshot_frames"] = {"rest": {"snapshot.file_parse": parse_total},
                                  "import_parse_count": results["_import"].get(
                                      "snapshot.file_parse", 0)}
    return results


# --------------------------------------------------------------------------- L1 probes


def _median_ms(fn, warmup=1, repeats=3):
    for _ in range(warmup):
        fn()
    samples = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - t0) * 1000.0)
    return statistics.median(samples), samples


def _slope(points):
    """Least-squares slope of log(y) against log(x) for [(x, y), ...], y > 0."""
    pts = [(math.log(x), math.log(y)) for x, y in points if x > 0 and y > 0]
    if len(pts) < 2:
        return None
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    den = sum((p[0] - mx) ** 2 for p in pts)
    if den == 0:
        return None
    return sum((p[0] - mx) * (p[1] - my) for p in pts) / den


def probe_p01(fixture):
    import gpu, perf
    perf.reset()
    empty = []
    ms, samples = _median_ms(lambda: render_call(gpu, empty, 0), warmup=1, repeats=3)
    return dict(fixed_ms=round(ms, 2), samples_ms=[round(s, 2) for s in samples],
                counters=perf.snapshot())


def probe_p02(fixture):
    import gpu, perf
    perf.reset()
    rows = _cube_rows_for_film(fixture)
    ms, samples = _median_ms(lambda: render_call(gpu, rows, 0), warmup=1, repeats=3)
    return dict(static_ms=round(ms, 2), samples_ms=[round(s, 2) for s in samples],
                counters=perf.snapshot())


def probe_p03(fixture):
    cut, perf = load_cut(fixture)
    t = cut.at[0] + 0.5 * cut.lengths[0]
    cut.viewport.cache_clear()
    cut.shot(t)  # warm viewport cache + font cache
    perf.reset()
    ms, samples = _median_ms(lambda: cut.shot(t), warmup=1, repeats=3)
    counters = perf.snapshot()
    return dict(ui_only_ms=round(ms, 2), samples_ms=[round(s, 2) for s in samples],
                counters=counters)


def probe_p04(fixture):
    import gpu, perf
    perf.reset()
    rows = _cube_rows_for_film(fixture)
    state = {"k": 0}

    def call():
        state["k"] += 1
        render_call(gpu, rows, state["k"])

    ms, samples = _median_ms(call, warmup=1, repeats=3)
    return dict(camera_ms=round(ms, 2), samples_ms=[round(s, 2) for s in samples],
                counters=perf.snapshot())


def _sheet_mesh(tris):
    """Deterministic wavy sheet with roughly `tris` triangles, outward normals."""
    import numpy as np
    cols = max(2, int(round(math.sqrt(tris / 2.0))))
    rows_n = max(2, int(math.ceil((tris / 2.0) / (cols - 1))) + 1)
    xs = np.linspace(-1.4, 1.4, cols)
    ys = np.linspace(-1.0, 1.0, rows_n)
    X, Y = np.meshgrid(xs, ys)
    Z = 0.22 * np.sin(3.0 * X) * np.cos(2.4 * Y) + 0.08 * np.sin(7.0 * X + Y)
    P = np.stack([X, Y, Z], axis=-1).reshape(-1, 3)
    # normals from finite differences of the grid
    dX = np.gradient(Z, axis=1) / (xs[1] - xs[0])
    dY = np.gradient(Z, axis=0) / (ys[1] - ys[0])
    N = np.stack([-dX, -dY, np.ones_like(Z)], axis=-1).reshape(-1, 3)
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    quads = []
    for r in range(rows_n - 1):
        for c in range(cols - 1):
            a = r * cols + c
            b = a + 1
            d = a + cols
            e = d + 1
            quads.append((a, b, e))
            quads.append((a, e, d))
    quads = quads[:tris]
    tri_idx = np.array(quads, dtype=int)
    pts = P[tri_idx].reshape(-1, 3)
    nrm = N[tri_idx].reshape(-1, 3)
    mat = np.zeros((len(pts), 1))
    arr = np.column_stack([pts, nrm, mat]).astype("f")
    return arr, P, N, rows_n, cols


MESH_SIZES = (100, 2000, 16000)
OUTPUT_SIZES = ((480, 405), (960, 810), (1440, 1215))
STEP_SIZES = (1, 4, 8, 12)


def probe_p05(fixture):
    import gpu, perf
    perf.reset()
    floor = None
    sizes = MESH_SIZES  # 16,000 tris = 48,000 rows, just under the real skirt 16,896 tris.
    out = {}
    for tris in sizes:
        arr, *_ = _sheet_mesh(tris)
        rows = [arr]
        ms, samples = _median_ms(lambda r=rows: render_call(gpu, r, 0), warmup=1, repeats=2)
        out[str(tris)] = round(ms, 2)
    empty_ms, _ = _median_ms(lambda: render_call(gpu, [], 0), warmup=1, repeats=2)
    growth = [(tris, out[str(tris)] - empty_ms) for tris in sizes]
    slope = _slope(growth)
    return dict(tris_ms=out, floor_ms=round(empty_ms, 2),
                net_growth=[(t, round(v, 2)) for t, v in growth],
                slope_alpha=None if slope is None else round(slope, 3),
                counters=perf.snapshot(), note_vertices_max=3 * max(sizes))


def probe_p06(fixture):
    import gpu, perf
    perf.reset()
    rows = _cube_rows_for_film(fixture)
    ctx = gpu.ctx
    sizes = OUTPUT_SIZES
    out = {}
    original = gpu.out
    try:
        for w, h in sizes:
            fb = ctx.simple_framebuffer((w, h))
            gpu.out = fb
            ms, _ = _median_ms(lambda: render_call(gpu, rows, 0), warmup=1, repeats=2)
            out[f"{w}x{h}"] = round(ms, 2)
            gpu.out = original
            fb.release()
    finally:
        gpu.out = original
    pixels = [(w * h, out[f"{w}x{h}"]) for w, h in sizes]
    slope = _slope(pixels)
    return dict(res_ms=out, slope_alpha=None if slope is None else round(slope, 3),
                counters=perf.snapshot())


def probe_p07(fixture):
    import gpu, perf
    import numpy as np
    perf.reset()
    tris = 16896  # matches the largest real skirt snapshot: 50,688 rows
    arr, P, N, rows_n, cols = _sheet_mesh(tris)
    rows = [arr]
    empty_ms, _ = _median_ms(lambda: render_call(gpu, [], 0), warmup=1, repeats=2)
    ms, samples = _median_ms(lambda: render_call(gpu, rows, 0), warmup=1, repeats=2)
    im = render_call(gpu, rows, 0)
    # dense edit-mode style overlay: all grid edges, a few selected
    edges = []
    for r in range(rows_n):
        for c in range(cols):
            a = r * cols + c
            if c + 1 < cols:
                edges.append([a, a + 1])
            if r + 1 < rows_n:
                edges.append([a, a + cols])
    edges = np.array(edges, dtype=int)
    sel = [[], list(range(min(64, len(edges)))), []]
    perf.reset()
    ov_ms, ov_samples = _median_ms(lambda: gpu.overlay(im, P, edges, [], sel, "EDGE"),
                                   warmup=1, repeats=2)
    return dict(rows=len(arr), tris=tris, floor_ms=round(empty_ms, 2),
                render_ms=round(ms, 2), render_samples_ms=[round(s, 2) for s in samples],
                net_ms=round(ms - empty_ms, 2),
                overlay_ms=round(ov_ms, 2), overlay_samples_ms=[round(s, 2) for s in ov_samples],
                counters=perf.snapshot())


def probe_p08(fixture):
    """Import-time global scan cost vs number of steps (film computes the camera track eagerly)."""
    steps = list(STEP_SIZES)
    times_ms = {}
    ops = {}
    for n in steps:
        work = Path(fixture) / f"chain{n}"
        write_chain_fixture(work, n)
        code = (
            "import json,sys,time;sys.path.insert(0,%r);"
            "sys.argv=['probe',%r];"
            "t=time.perf_counter();import cut;dt=time.perf_counter()-t;"
            "import perf;print(json.dumps(dict(import_s=dt,counters=perf.snapshot())))"
        ) % (str(ENGINE), str(course_path(work, "chain")))
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")}
        proc = subprocess.run([sys.executable, "-c", code], cwd=work, env=env,
                              capture_output=True, text=True, timeout=7.0)
        line = [x for x in proc.stdout.splitlines() if x.startswith("{")]
        if proc.returncode != 0 or not line:
            raise RuntimeError((proc.stderr or proc.stdout)[-2000:])
        info = json.loads(line[-1])
        times_ms[n] = round(info["import_s"] * 1000.0, 1)
        c = info["counters"]
        ops[n] = {"film.data": c.get("film.data", 0),
                  "history.scan_steps": c.get("history.scan_steps", 0),
                  "gpu.render": c.get("gpu.render", 0)}
    floor = times_ms[steps[0]]
    growth = [(n, times_ms[n] - floor) for n in steps]
    slope = _slope(growth) if any(v > 0 for _, v in growth) else None
    scan_slope = _slope([(n, ops[n]["history.scan_steps"]) for n in steps])
    return dict(steps=steps, import_ms=times_ms, floor_ms=floor,
                net_import=[(n, round(v, 1)) for n, v in growth],
                slope_alpha=None if slope is None else round(slope, 3),
                import_ops=ops,
                scan_steps_slope=None if scan_slope is None else round(scan_slope, 3))


PROBES = {"P01": probe_p01, "P02": probe_p02, "P03": probe_p03, "P04": probe_p04,
          "P05": probe_p05, "P06": probe_p06, "P07": probe_p07, "P08": probe_p08}


# --------------------------------------------------------------------------- workers


def worker_main(kind, fixture, result_path):
    t0 = time.perf_counter()
    if str(ENGINE) not in sys.path:
        sys.path.insert(0, str(ENGINE))
    payload = {"kind": kind}
    try:
        if kind == "L0":
            payload["l0"] = run_l0(fixture)
        elif kind in PROBES:
            payload["probe"] = PROBES[kind](fixture)
        payload["status"] = "ok"
    except Exception as exc:  # record the failure with traceback tail
        import traceback
        payload["status"] = "error"
        payload["error"] = f"{type(exc).__name__}: {exc}"
        payload["traceback"] = traceback.format_exc()[-3000:]
    payload["wall_s"] = round(time.perf_counter() - t0, 2)
    Path(result_path).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf8")


# --------------------------------------------------------------------------- contracts


def load_contracts():
    if not CONTRACTS.exists() and not CONTRACTS.is_symlink():
        return None
    data = json.loads(CONTRACTS.read_text(encoding="utf8"))
    if not isinstance(data, dict):
        raise ValueError("L0 contracts must be a JSON object")
    return data


def resolve_path(data, path):
    """Resolve section/counter.name without interpreting a missing value as zero."""
    value = data
    for key in path.split("/"):
        if not isinstance(value, dict) or key not in value:
            return False, None
        value = value[key]
    return True, value


def valid_count(value):
    return type(value) is int and value >= 0


L0_GROUPS = {"static_shot": ("first", "rest"), "camera_only": ("counters",),
             "distinct_frames": ("counters",), "hero_frame": ("counters",),
             "magnifier_frame": ("counters",), "font_warm": ("rest",),
             "snapshot_frames": ("rest",)}
L0_FRAMES = {"static_shot": 5, "camera_only": 5, "distinct_frames": 5,
             "hero_frame": 1, "magnifier_frame": 1}
# These outer calls prove the fixed samples ran. Do not require unchanged
# upload counts: lowering upload counts is one purpose of this gate.
L0_WITNESSES = {"static_shot": {"first/cut.shot": 1, "rest/cut.shot": 4},
                "camera_only": {"counters/gpu.render": 5},
                "distinct_frames": {"counters/cut.shot": 5},
                "hero_frame": {"counters/cut.hero": 1},
                "magnifier_frame": {"counters/cut.shot": 1}}


def evidence_issues(results):
    if not isinstance(results, dict):
        return ["L0 missing measurements object"]
    issues = []
    for name, groups in L0_GROUPS.items():
        data = results.get(name)
        if not isinstance(data, dict):
            issues.append(f"{name}: missing measurement")
            continue
        if name in L0_FRAMES and (not valid_count(data.get("frames"))
                                 or data["frames"] != L0_FRAMES[name]):
            issues.append(f"{name}: expected {L0_FRAMES[name]} measured frames")
        for group in groups:
            values = data.get(group)
            if not isinstance(values, dict) or not values:
                issues.append(f"{name}: missing measurement group {group}")
            else:
                if name in L0_FRAMES:
                    for key in COUNTER_KEYS:
                        if key not in values:
                            issues.append(f"{name}: missing counter {group}/{key}")
                if not all(valid_count(value) for value in values.values()):
                    issues.append(f"{name}: invalid counter in {group}")
        for path, expected in L0_WITNESSES.get(name, {}).items():
            found, actual = resolve_path(data, path)
            if not found or not valid_count(actual) or actual != expected:
                issues.append(f"{name}: {path} must record {expected} calls")
        for path in ZERO_CEILINGS.get(name, ()):
            if not resolve_path(data, path)[0]:
                issues.append(f"{name}: missing counter {path}")
    found, parses = resolve_path(results, "_import/snapshot.file_parse")
    if not found or not valid_count(parses) or parses != 1:
        issues.append("L0: expected one snapshot parse before sampling")
    return issues


def contract_issues(contracts):
    if (not isinstance(contracts, dict) or not valid_count(contracts.get("schema"))
            or contracts["schema"] != 1 or not isinstance(contracts.get("scenarios"), dict)):
        return ["Missing or invalid L0 contract (schema 1 required)"]
    issues = []
    scenarios = contracts["scenarios"]
    for name in scenarios.keys() - L0_GROUPS.keys():
        issues.append(f"{name}: unrecognized contract scenario")
    for name, groups in L0_GROUPS.items():
        spec = scenarios.get(name)
        ceilings = spec.get("ceilings") if isinstance(spec, dict) else None
        if not isinstance(ceilings, dict) or not ceilings:
            issues.append(f"{name}: missing contract ceilings")
            continue
        if name in L0_FRAMES and (not valid_count(spec.get("frames"))
                                 or spec["frames"] != L0_FRAMES[name]):
            issues.append(f"{name}: invalid contracted frame count")
        for group in groups:
            if not any(path.partition("/")[0] == group for path in ceilings):
                issues.append(f"{name}: missing contract group {group}")
        for path, limit in ceilings.items():
            group, separator, counter = path.partition("/")
            if group not in groups or not separator or not counter or "/" in counter or not valid_count(limit):
                issues.append(f"{name}: invalid ceiling {path}")
        for path in ZERO_CEILINGS.get(name, ()):
            if ceilings.get(path) != 0:
                issues.append(f"{name}: missing or altered zero ceiling {path}")
    return issues


def check_l0(results, contracts):
    """Return contract or evidence violations; an empty list is a measured pass."""
    invalid_contract = contract_issues(contracts)
    violations = invalid_contract + evidence_issues(results)
    if invalid_contract or not isinstance(results, dict):
        return violations
    for name, spec in contracts["scenarios"].items():
        actual = results.get(name, {})
        for path, limit in spec["ceilings"].items():
            found, value = resolve_path(actual, path)
            if not found:
                violations.append(f"{name}: missing counter {path}")
            elif not valid_count(value):
                violations.append(f"{name}: invalid counter {path}")
            elif value > limit:
                violations.append(f"{name}: {path} = {value} > ceiling {limit}")
    return violations


COUNTER_KEYS = ["gpu.render", "gpu.mesh_pack", "gpu.mesh_pack_hit", "gpu.fullscreen_cache_hit", "gpu.mesh_upload", "gpu.mat_upload", "gpu.fullscreen_draw",
                "gpu.material_data", "gpu.readback", "gpu.overlay", "gpu.overlay_readback", "gpu.overlay_cache_hit", "gpu.overlay_resize",
                "gpu.scene_depth_build", "gpu.scene_geometry_draw", "gpu.lazy_depth_deferred",
                "gpu.lazy_depth_materialized", "gpu.lazy_depth_discarded",
                "font.load", "film.data", "film.frame", "film.magnifier", "film.cage",
                "cut.shot", "cut.hero", "history.scan_steps", "snapshot.file_parse", "ir.sample"]

TARGETS = {
    "static_shot": {"first/gpu.render": 1, "first/gpu.mesh_upload": 1,
                    "rest/gpu.render": 0, "rest/font.load": 0, "rest/film.frame": 0,
                    "first/history.scan_steps": 3},
    "camera_only": {"counters/gpu.mesh_upload": 1, "counters/gpu.mat_upload": 1,
                    "counters/gpu.material_data": 1},
    "distinct_frames": {"counters/gpu.mesh_upload": 1, "counters/gpu.material_data": 1},
    "hero_frame": {"counters/film.data": 0, "counters/history.scan_steps": 0,
                   "counters/gpu.mesh_upload": 1},
    "magnifier_frame": {"counters/film.magnifier": 1, "counters/gpu.render": 2,
                        "counters/gpu.mesh_upload": 1},
    "font_warm": {"rest/font.load": 0},
    "snapshot_frames": {"rest/snapshot.file_parse": 0},
}


# --------------------------------------------------------------------------- orchestrator


def has_l1_measurement(kind, probe):
    """Check the expected measured inputs, not a machine-specific speed threshold."""
    def milliseconds(value):
        return valid_count(value) or (type(value) is float and math.isfinite(value) and value >= 0)

    def samples(name, length):
        values = probe.get(name)
        return isinstance(values, list) and len(values) == length and all(map(milliseconds, values))

    def series(name, labels):
        values = probe.get(name)
        return isinstance(values, dict) and set(values) == set(labels) and all(map(milliseconds, values.values()))

    median = {"P01": "fixed_ms", "P02": "static_ms", "P03": "ui_only_ms", "P04": "camera_ms"}
    if kind in median:
        return milliseconds(probe.get(median[kind])) and samples("samples_ms", 3)
    if kind == "P05":
        return milliseconds(probe.get("floor_ms")) and series("tris_ms", map(str, MESH_SIZES))
    if kind == "P06":
        return series("res_ms", (f"{w}x{h}" for w, h in OUTPUT_SIZES))
    if kind == "P07":
        return (milliseconds(probe.get("render_ms")) and samples("render_samples_ms", 2)
                and milliseconds(probe.get("overlay_ms")) and samples("overlay_samples_ms", 2))
    if kind == "P08":
        return probe.get("steps") == list(STEP_SIZES) and series("import_ms", map(str, STEP_SIZES))
    return False


def run_worker(kind, fixture, budget):
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")}
    t0 = time.perf_counter()
    payload = {}
    try:
        with tempfile.TemporaryDirectory(prefix="perf-probe-") as tmp:
            result = Path(tmp) / "result.json"
            command = [sys.executable, str(Path(__file__).resolve()), "--worker", kind,
                       "--fixture", str(fixture), "--result", str(result)]
            child = subprocess.run(command, env=env, timeout=budget, check=False,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if child.returncode:
                payload = {"status": "error", "error": f"worker exit code {child.returncode}",
                           "returncode": child.returncode}
            else:
                payload = json.loads(result.read_text(encoding="utf8"))
                key = "l0" if kind == "L0" else "probe"
                if (not isinstance(payload, dict) or payload.get("kind") != kind
                        or payload.get("status") not in ("ok", "error")
                        or (payload["status"] == "ok" and
                            (not isinstance(payload.get(key), dict) or not payload[key]))):
                    raise ValueError(f"invalid {kind} result payload")
                if kind != "L0" and payload["status"] == "ok" and not has_l1_measurement(kind, payload["probe"]):
                    raise ValueError(f"missing or invalid {kind} measurement series")
    except subprocess.TimeoutExpired:
        payload = {"status": "timeout", "error": f"{kind} worker exceeded budget"}
    except (OSError, ValueError) as exc:
        payload = {"status": "error", "error": f"{kind} result unavailable: {exc}"}
    return {**payload, "wall_s": round(time.perf_counter() - t0, 2), "budget_s": round(budget, 2)}


def build_report(fixture, level="all", budget_scale=1.0, *, bootstrap=False):
    report = {"generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "platform": sys.platform,
              "python": sys.version.split()[0], "l0": None, "l1": []}
    if level in ("all", "L0"):
        payload = run_worker("L0", fixture, L0_BUDGET_S * budget_scale)
        violations = []
        checked = False
        status = payload["status"]
        if status == "ok":
            data = payload["l0"]
            try:
                contracts = load_contracts()
                if bootstrap and contracts is None:
                    violations = evidence_issues(data)
                else:
                    violations = check_l0(data, contracts)
                    checked = not contract_issues(contracts)
            except (OSError, ValueError) as exc:
                violations = [f"Cannot read L0 contracts: {exc}"]
            if violations:
                status = "fail"
        else:
            violations = [payload.get("error", "no measurement")]
        report["l0"] = {"status": status, "wall_s": payload["wall_s"],
                        "budget_s": payload["budget_s"], "payload": payload,
                        "violations": violations, "contracts_checked": checked}
    if level in ("all", "L1"):
        for pid, title, budget in L1_PROBES:
            report["l1"].append({"id": pid, "title": title,
                                 **run_worker(pid, fixture, budget * budget_scale)})
    return report


def print_report(report):
    print("== Motion Studio performance microscope ==")
    l0 = report.get("l0")
    if l0:
        print(f"\nL0 operation-count contracts: {l0['status']} in {l0['wall_s']}s "
              f"(budget {l0['budget_s']:.1f}s)")
        if l0.get("status") == "ok":
            data = l0["payload"]["l0"]
            for name in ("static_shot", "camera_only", "distinct_frames", "hero_frame",
                         "magnifier_frame"):
                if name not in data:
                    continue
                entry = data[name]
                if name == "static_shot":
                    f, r = entry["first"], entry["rest"]
                    fk = ("gpu.render", "gpu.mesh_upload", "gpu.fullscreen_draw",
                          "font.load", "film.frame", "history.scan_steps")
                    rk = ("gpu.render", "gpu.mesh_upload", "font.load", "film.frame")
                    print(f"  {name:<16} first[{' '.join(f'{k}={f.get(k, 0)}' for k in fk)}] "
                          f"rest[{' '.join(f'{k}={r.get(k, 0)}' for k in rk)}]")
                    continue
                c = entry.get("counters") or entry.get("rest") or {}
                keys = ("gpu.render", "gpu.mesh_upload", "gpu.mat_upload", "gpu.material_data",
                        "gpu.fullscreen_draw", "font.load", "history.scan_steps", "film.data",
                        "film.magnifier", "snapshot.file_parse")
                summary = " ".join(f"{k}={c[k]}" for k in keys if k in c)
                print(f"  {name:<16} {summary}")
            if not l0["contracts_checked"]:
                print("  (no perf/contracts.json yet: baseline only)")
            elif l0["violations"]:
                for v in l0["violations"]:
                    print("  VIOLATION:", v)
            else:
                print("  all deterministic op-count ceilings hold")
        else:
            for violation in l0.get("violations", []):
                print("  VIOLATION:", violation)
    if report.get("l1"):
        print("\nL1 time probes (hard budgets, llvmpipe software GL):")
        for p in report["l1"]:
            head = f"  {p['id']} {p['title']}: {p['status']} {p['wall_s']}s/{p['budget_s']}s"
            print(head)
            body = p.get("probe")
            if isinstance(body, dict):
                shown = {k: v for k, v in body.items() if k not in ("counters", "samples_ms",
                                                                     "render_samples_ms",
                                                                     "overlay_samples_ms")}
                print("     ", json.dumps(shown, ensure_ascii=False))
            elif p.get("status") != "ok":
                print("     ", p.get("error"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--level", choices=["all", "L0", "L1"], default="all")
    parser.add_argument("--probe", choices=sorted(PROBES), help="run a single probe")
    parser.add_argument("--json", type=Path, help="write the machine-readable report here")
    parser.add_argument("--fixture", type=Path, help="use/persist this fixture directory")
    parser.add_argument("--budget-scale", type=float, default=1.0,
                        help="multiply probe budgets (for slow machines / calibration)")
    parser.add_argument("--init-contracts", action="store_true",
                        help="write measured L0 counters as ceilings into perf/contracts.json")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--worker", choices=["L0", *sorted(PROBES)], help=argparse.SUPPRESS)
    parser.add_argument("--result", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.list:
        print("L0 scenarios: static_shot, camera_only, distinct_frames, hero_frame, magnifier_frame")
        for pid, title, budget in L1_PROBES:
            print(f"{pid} {title} ({budget:.0f}s)")
        return 0

    if args.worker:
        worker_main(args.worker, args.fixture, args.result)
        return 0

    if not math.isfinite(args.budget_scale) or args.budget_scale <= 0:
        parser.error("--budget-scale must be finite and positive")
    if args.init_contracts and (args.probe or args.level == "L1"):
        parser.error("--init-contracts requires L0")
    if args.json is not None and args.json.resolve() == CONTRACTS.resolve():
        parser.error("--json cannot write the contract file")

    if args.fixture:
        fixture = args.fixture.resolve()
        fixture.mkdir(parents=True, exist_ok=True)
        write_fixture(fixture)
        cleanup = None
    else:
        cleanup = tempfile.TemporaryDirectory(prefix="perf-fixture-")
        fixture = Path(cleanup.name)
        write_fixture(fixture)
    try:
        if args.probe:
            payload = run_worker(args.probe, fixture, PROBE_BUDGET[args.probe] * args.budget_scale)
            result_text = json.dumps(payload, ensure_ascii=False, indent=2)
            print(result_text)
            if args.json:
                args.json.parent.mkdir(parents=True, exist_ok=True)
                args.json.write_text(result_text + "\n", encoding="utf8")
            return 0 if payload["status"] == "ok" else 1
        report = build_report(fixture, args.level, args.budget_scale, bootstrap=args.init_contracts)
        print_report(report)
        if args.json:
            args.json.parent.mkdir(parents=True, exist_ok=True)
            args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
            print(f"\nreport written to {args.json}")
        l0_ok = not report.get("l0") or report["l0"]["status"] == "ok"
        l1_ok = all(result["status"] == "ok" for result in report["l1"])
        if args.init_contracts and l0_ok and l1_ok:
            init_contracts(report)
        return 0 if l0_ok and l1_ok else 1
    finally:
        if cleanup is not None:
            cleanup.cleanup()


ZERO_CEILINGS = {
    "static_shot": ["rest/gpu.render", "rest/gpu.mesh_upload", "rest/gpu.fullscreen_draw",
                    "rest/font.load", "rest/film.frame", "rest/snapshot.file_parse",
                    "rest/history.scan_steps"],
    "camera_only": ["counters/snapshot.file_parse"],
    "distinct_frames": ["counters/snapshot.file_parse"],
    "hero_frame": ["counters/snapshot.file_parse", "counters/film.data",
                   "counters/history.scan_steps"],
    "magnifier_frame": ["counters/snapshot.file_parse"],
    "font_warm": ["rest/font.load"],
}


def init_contracts(report):
    """Derive deterministic ceilings from a measured L0 run (ratchet baseline)."""
    l0 = report.get("l0") or {}
    if l0.get("status") != "ok":
        raise SystemExit("L0 did not complete; cannot initialise contracts")
    data = l0.get("payload", {}).get("l0")
    try:
        previous = load_contracts()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Cannot read L0 contracts: {exc}") from exc
    issues = evidence_issues(data) if previous is None else check_l0(data, previous)
    if issues:
        raise SystemExit("Refusing to rewrite L0 contracts: " + "; ".join(issues))
    scenarios = {}
    for name in ("static_shot", "camera_only", "distinct_frames", "hero_frame",
                 "magnifier_frame"):
        entry = data[name]
        ceilings = {}
        for sub in ("first", "rest", "counters"):
            if sub in entry and isinstance(entry[sub], dict):
                for k in COUNTER_KEYS:
                    if entry[sub].get(k, 0) > 0:
                        ceilings[f"{sub}/{k}"] = entry[sub][k]
        if name == "static_shot":
            ceilings["rest/cut.shot"] = entry["rest"].get("cut.shot", 0)
        for path in ZERO_CEILINGS.get(name, []):
            # zero-debt contracts must already hold on the baseline, otherwise they are not ratchets
            found, actual = resolve_path(entry, path)
            if not found or actual != 0:
                raise SystemExit(f"baseline {name}.{path} is {actual if found else 'missing'}, expected 0")
            ceilings[path] = 0
        for path, target in TARGETS.get(name, {}).items():
            if isinstance(target, int):
                found, actual = resolve_path(entry, path)
                if found and actual <= target:
                    ceilings[path] = min(ceilings.get(path, actual), target)
        scenarios[name] = {"frames": entry.get("frames"), "ceilings": ceilings,
                           "targets": TARGETS.get(name, {})}
    for name in ("font_warm", "snapshot_frames"):
        ceilings = {f"rest/{k}": v for k, v in data[name]["rest"].items()}
        for path in ZERO_CEILINGS.get(name, []):
            found, actual = resolve_path(data[name], path)
            if not found or actual != 0:
                raise SystemExit(f"baseline {name}.{path} is {actual if found else 'missing'}, expected 0")
            ceilings[path] = 0
        for path, target in TARGETS.get(name, {}).items():
            if isinstance(target, int):
                found, actual = resolve_path(data[name], path)
                if found and actual <= target:
                    ceilings[path] = min(ceilings.get(path, actual), target)
        scenarios[name] = {"ceilings": ceilings, "targets": TARGETS.get(name, {})}
    contracts = {
        "schema": 1,
        "note": "ceilings = deterministic ratchet baseline measured on this repo (operation counts, "
                "machine-independent). targets = architecture goal. Never raise a ceiling silently; "
                "lower it with `python perf/perf_probe.py --init-contracts` after an intentional improvement.",
        "scenarios": scenarios,
    }
    # Rebuild can lower or add a ceiling, but must not remove any old guard,
    # including a count that legitimately reached an explicitly measured zero.
    if previous is not None:
        for name, spec in previous["scenarios"].items():
            for path in spec["ceilings"]:
                found, count = resolve_path(data[name], path)
                if not found:
                    raise SystemExit(f"Refusing to drop L0 ceiling {name}: {path}")
                scenarios[name]["ceilings"][path] = count
    problems = contract_issues(contracts)
    if problems:
        raise SystemExit("; ".join(problems))
    CONTRACTS.parent.mkdir(parents=True, exist_ok=True)
    pending = tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=CONTRACTS.parent,
                                          suffix=".tmp", delete=False)
    target = Path(pending.name)
    try:
        with pending:
            pending.write(json.dumps(contracts, ensure_ascii=False, indent=2) + "\n")
        target.replace(CONTRACTS)
    finally:
        target.unlink(missing_ok=True)
    print(f"contracts written to {CONTRACTS}")
    return scenarios


if __name__ == "__main__":
    sys.exit(main())