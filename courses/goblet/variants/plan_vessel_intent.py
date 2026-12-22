"""L3 experiment: derive a complete goblet lesson from five styling intents.

Input is ``vessel_intent.json``: only overall proportion, foot, stem, belly and
rim descriptors plus a few layout fractions.  Nothing in it says how many
control rings exist or at which heights.

Pipeline (all numbers derive from the intent surface ``r(z)``):

  1. Build a continuous target silhouette r(z) from the five intents (analytic
     style curves: wide flared foot, waisted stem, full lower belly with neck,
     slight rim flare).
  2. Adaptively sample control rings: recursively split an interval while the
     chord through its endpoints deviates from r(z) by more than ``chord_tol``.
  3. Hand the ring profile to the existing ``plan_vessel.plan`` (no new
     production language) and export it in real Blender.
  4. Measure the evaluated (subdivision + solidify) outer silhouette at a dense
     set of heights.  If it deviates from r(z), either add a ring at the worst
     spot or shift existing ring radii by the residual, then re-export.
  5. Freeze measured fill/finish contracts, regenerate the final lesson with
     those contracts and verify it with ``engine/check.py``.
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
ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from engine.toolchain import blender_command  # noqa: E402


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


planner = _load("vessel_plan_intent_base", "plan_vessel.py")
measure_mod = _load("vessel_measure_intent", "measure_contracts.py")

INTENT = HERE / "vessel_intent.json"
TARGET_OUT = HERE / "vessel_target_intent.json"
CONTRACTS_OUT = HERE / "intent_contracts.json"
LESSON_OUT = HERE / "goblet_intent.json"
EVIDENCE_OUT = HERE / "intent_evidence.json"


def smoothstep(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3.0 - 2.0 * u)


class IntentSurface:
    """Continuous target outer silhouette r(z) derived from the five intents."""

    def __init__(self, intent):
        p = intent["proportion"]
        layout = intent["layout"]
        foot, stem, belly, rim = intent["foot"], intent["stem"], intent["belly"], intent["rim"]
        # Control-ring heights live on the 0.01 m grid because E Z / G Z are two-decimal commands.
        self.H = round(float(p["total_height"]), 2)
        self.z0 = round(float(p["floor_z"]), 2)
        self.z_foot = round(self.z0 + float(foot["height"]), 2)
        self.z_stem_top = round(self.z0 + float(layout["stem_top_fraction"]) * (self.H - self.z0), 2)
        self.z_waist = round(self.z_foot + float(layout["waist_fraction"]) * (self.z_stem_top - self.z_foot), 2)
        self.z_neck = round(self.H - float(layout["neck_band"]), 2)
        self.z_belly = round(
            self.z_stem_top + float(layout["belly_peak_fraction"]) * (self.z_neck - self.z_stem_top), 2)
        self.r_base = float(p["base_radius"])
        self.r_foot = float(foot["top_radius"])
        self.r_waist = float(stem["waist_radius"])
        self.r_stem_top = float(stem["top_radius"])
        self.r_belly = float(p["max_radius"])
        self.r_neck = float(belly["neck_radius"])
        self.r_rim = float(rim["radius"])
        self.bounds = [
            (self.z0, "floor"), (self.z_foot, "foot_top"), (self.z_waist, "waist"),
            (self.z_stem_top, "stem_top"), (self.z_belly, "belly_max"),
            (self.z_neck, "neck"), (self.H, "rim"),
        ]

    def r(self, z):
        z = min(self.H, max(self.z0, float(z)))
        if z <= self.z_foot:
            t = (z - self.z0) / (self.z_foot - self.z0)
            return self.r_base + (self.r_foot - self.r_base) * (t ** 1.8)
        if z <= self.z_waist:
            t = (z - self.z_foot) / (self.z_waist - self.z_foot)
            return self.r_waist + (self.r_foot - self.r_waist) * ((1.0 - t) ** 4)
        if z <= self.z_stem_top:
            t = (z - self.z_waist) / (self.z_stem_top - self.z_waist)
            return self.r_waist + (self.r_stem_top - self.r_waist) * smoothstep(t)
        if z <= self.z_belly:
            t = (z - self.z_stem_top) / (self.z_belly - self.z_stem_top)
            return self.r_stem_top + (self.r_belly - self.r_stem_top) * smoothstep(t)
        if z <= self.z_neck:
            t = (z - self.z_belly) / (self.z_neck - self.z_belly)
            return self.r_neck + (self.r_belly - self.r_neck) * smoothstep(1.0 - t)
        t = (z - self.z_neck) / (self.H - self.z_neck)
        return self.r_neck + (self.r_rim - self.r_neck) * smoothstep(t)

    def dense_samples(self, step=0.03):
        zs = list(np.arange(self.z0 + 0.05, self.H - 0.02, step))
        return [round(float(z), 4) for z in zs]


def adaptive_rings(surface, chord_tol, min_dz):
    """Recursively insert a ring where the chord deviates from r(z)."""

    def split(a, b):
        dz = b - a
        ra, rb = surface.r(a), surface.r(b)
        dev = 0.0
        for k in (1, 2, 3, 4):
            u = k / 5.0
            z = a + dz * u
            dev = max(dev, abs(surface.r(z) - (ra + (rb - ra) * u)))
        if dev > chord_tol and dz >= 1.7 * min_dz:
            mid = round((a + b) / 2.0, 2)
            if a < mid < b:
                return split(a, mid) + split(mid, b)
        return [a]

    out = []
    for (a, _), (b, _) in zip(surface.bounds, surface.bounds[1:]):
        out.extend(split(a, b))
    out.append(surface.H)
    return sorted(set(round(z, 2) for z in out))


def _chapter_indices(surface, ring_zs):
    k1 = sum(1 for z in ring_zs if z <= surface.z_foot + 1e-9)
    k2 = sum(1 for z in ring_zs if z <= surface.z_stem_top + 1e-9)
    iw = min(range(len(ring_zs)), key=lambda i: abs(ring_zs[i] - surface.z_waist))
    imax = min(range(len(ring_zs)), key=lambda i: abs(ring_zs[i] - surface.z_belly))
    return k1, k2, iw, imax


def build_target(intent, spec, surface, ring_zs, ring_radii):
    """Build a full declarative vessel target (goals only) from ring decisions."""
    k1, k2, iw, imax = _chapter_indices(surface, ring_zs)
    k2 = max(k2, k1 + 2)  # stem chapter always has bottom + waist/top rings
    k3 = len(ring_zs)
    meta = copy.deepcopy(intent["meta"])

    def ring_entry(i, prefix, n):
        entry = {"radius": round(float(ring_radii[i]), 4), "z": round(float(ring_zs[i]), 4)}
        if i == 0:
            entry["set_title"] = "杯脚底沿"
            entry["move_title"] = "落在底面"
        else:
            entry["scale_title"] = f"{prefix}第 {n} 圈"
        return entry

    chapters = []
    # Chapter 1: foot (rings 0 .. k1-1)
    ch1 = [ring_entry(i, "杯脚弧面", j + 1) for j, i in enumerate(range(0, k1))]
    p1 = (
        "按五个造型意图起形：从一片没有面的圆环起形，缩小到半径 {r0:.2f} m，抬到 z={z0:.2f} 当杯脚底沿。"
        f"进入编辑模式后，沿 +Z 分 {k1 - 1} 段挤出并缩放，让宽脚平稳地收向肩部。"
    )
    r1 = (
        f"杯脚由 {k1} 个控制环组成：从 z={{z0:.2f}} 的半径 {{r0:.2f}} m 外翻边，"
        f"经 {{foot_h:.2f}} m 高的弧面收到 z={{z{k1 - 1}:.2f}} 的半径 {{r{k1 - 1}:.2f}} m。"
    )
    chapters.append({"kind": "profile", "title": "起形与杯脚", "prep": p1, "result": r1, "rings": ch1})

    # Chapter 2: stem (rings k1 .. k2-1)
    ch2 = [ring_entry(i, "细梗", j + 1) for j, i in enumerate(range(k1, k2))]
    s0, s1 = k1, k2 - 1
    p2 = (
        f"继续沿 +Z 挤出收出细梗：先从杯脚肩部快速收回，挤 {k2 - k1} 圈，"
        f"在 z={{z{iw}:.2f}} 收腰为半径 {{r{iw}:.3f}} m，再向上放粗到梗顶。"
    )
    r2 = (
        f"细梗共 {k2 - k1} 个控制环：从 z={{z{s0}:.2f}} 的半径 {{r{s0}:.3f}} m 起，"
        f"经 z={{z{iw}:.2f}} 的 {{r{iw}:.3f}} m 收腰，到 z={{z{s1}:.2f}} 的半径 {{r{s1}:.2f}} m。"
    )
    chapters.append({"kind": "profile", "title": "收出细梗", "prep": p2, "result": r2, "rings": ch2})

    # Chapter 3: belly + rim (rings k2 .. k3-1)
    ch3 = [ring_entry(i, "杯腹与杯口", j + 1) for j, i in enumerate(range(k2, k3))]
    last = k3 - 1
    p3 = (
        f"从细梗顶端一口气放出杯腹：连续挤出 {k3 - k2} 圈，"
        f"半径先鼓到 z={{z{imax}:.2f}} 的最大半径 {{r{imax}:.3f}} m，再向杯颈收拢，"
        f"最后把杯口沿外翻到半径 {{r{last}:.2f}} m。"
    )
    r3 = (
        f"杯腹最宽处由规划器放在 z={{z{imax}:.2f}} 的半径 {{r{imax}:.3f}} m，"
        f"杯口收在 z={{z{last}:.2f}} 的半径 {{r{last}:.2f}} m，顶部保持开放。"
    )
    chapters.append({"kind": "profile", "title": "放腹与杯口", "prep": p3, "result": r3, "rings": ch3})

    probes = spec["probes"]
    chapters.append({
        "kind": "fill", "title": "F 填面封住杯底",
        "prep": (
            "现在整只花器只有最底下一圈是开放的。用 Alt+左键沿着底部边界选中整圈"
            "（{segments} 条边），按 F 把这一圈填成一个 {segments} 边形封住杯底；"
            "这一章的模型仍是未加修改器的控制网格，方便直接检查杯口开放、杯底封闭。"
        ),
        "result": (
            "底部边界环被一个 {segments} 边形封住，杯口保持开放；控制网格上从杯口放一束竖直射线"
            "能一路落到杯底，从杯底下方往上则立刻撞到封底。"
        ),
        "probes": copy.deepcopy(probes["fill"]),
        "tol": 0.005,
        "titles": {"loop": "选中最底部边界环", "fill": "F 填面封住杯底", "exit": "返回物体模式"},
        "loop_view": [18, -14], "exit_view": [18, 16],
    })
    chapters.append({
        "kind": "finish", "title": "细分与实体化",
        "prep": (
            "回到物体模式收尾：先加一级细分曲面把逐圈挤出的折线拉成连续陶瓷曲面，"
            "再用 {wall:.2f} m 实体化。薄壳法线朝内，负偏移向外加厚，保留原杯腔轮廓；最后平滑着色。"
        ),
        "result": (
            "细分曲面 → 实体化 {wall:.2f} m：杯口保留开放内腔，杯壁与杯底出现约 {wall:.2f} m 的真实厚度，"
            f"底部半径约 {{r{imax}:.2f}} m、总高 {{top:.2f}} m，高脚花器完成。"
        ),
        "subsurf": int(spec.get("subsurf", 1)),
        "offset": float(spec.get("offset", -1)),
        "thickness": float(spec["proportion"]["wall"]),
        "probes": copy.deepcopy(probes["finish"]),
        "titles": {"sub": "添加一级细分曲面", "solid": "实体化向外加厚", "smooth": "平滑着色"},
    })
    return {
        "name": intent["name"], "object": intent["object"], "segments": int(spec["proportion"]["segments"]),
        "meta": meta, "chapters": chapters,
    }


def provisional_contracts(name, spec):
    fill_n = len(spec["probes"]["fill"])
    finish_n = len(spec["probes"]["finish"])
    return {name: {
        "fill": {"modifiers": [], "rays": [[1.0]] * fill_n},
        "finish": {
            "size": [1.0, 1.0, float(spec["proportion"]["total_height"])], "center": [0, 0, 1.0],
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


def measure_silhouette(lesson_path, object_name, sample_zs):
    verts, tris = evaluated_snapshot(lesson_path)[object_name]
    values = []
    for z in sample_zs:
        hits = measure_mod.ray_hits(verts, tris, [0, 0, float(z)], [1, 0, 0])
        values.append(float(hits[0]) if hits else None)
    return values


def silhouette_errors(surface, lesson_path, object_name, sample_zs):
    measured = measure_silhouette(lesson_path, object_name, sample_zs)
    rows = []
    for z, r in zip(sample_zs, measured):
        target = surface.r(z)
        rows.append({"z": round(float(z), 4), "target": round(target, 4),
                     "measured": None if r is None else round(r, 4),
                     "error": None if r is None else round(r - target, 4)})
    return rows


def summarize(rows):
    errs = [abs(r["error"]) for r in rows if r["error"] is not None]
    worst = max((r for r in rows if r["error"] is not None), key=lambda r: abs(r["error"]))
    return {"max_abs_error": round(max(errs), 4), "rms_error": round(math.sqrt(sum(e * e for e in errs) / len(errs)), 4),
            "worst_z": worst["z"], "worst_error": worst["error"]}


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


def plan_and_export(blender, intent, target, contracts, lesson_path):
    lesson = planner.plan(target, contracts)
    lesson_path.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    export_lesson(blender, lesson_path)
    return lesson


def run_experiment(intent_path=INTENT, blender=None, iterations=6, verbose=True):
    intent = json.loads(Path(intent_path).read_text(encoding="utf-8"))
    spec = intent.get("intent", intent)
    blender = blender or blender_command()
    surface = IntentSurface(spec)
    sampling = spec["sampling"]
    accept_tol = float(sampling.get("accept_tol", 0.012))
    max_rings = int(sampling.get("max_rings", 22))
    object_name = intent["object"]

    ring_zs = adaptive_rings(surface, float(sampling["chord_tol"]), float(sampling["min_dz"]))
    ring_radii = [surface.r(z) for z in ring_zs]
    sample_zs = sorted(set(surface.dense_samples()))
    history = []
    contracts = provisional_contracts(intent["name"], spec)

    for it in range(1, iterations + 1):
        target = build_target(intent, spec, surface, ring_zs, ring_radii)
        plan_and_export(blender, intent, target, contracts, LESSON_OUT)
        rows = silhouette_errors(surface, LESSON_OUT, object_name, sample_zs)
        stats = summarize(rows)
        history.append({
            "iteration": it, "rings": len(ring_zs), "ring_z": [round(z, 4) for z in ring_zs],
            "control_radii": [round(r, 4) for r in ring_radii],
            "max_abs_error": stats["max_abs_error"], "rms_error": stats["rms_error"],
            "worst_z": stats["worst_z"], "worst_error": stats["worst_error"],
        })
        if verbose:
            print(f"iter {it}: rings={len(ring_zs)} max_err={stats['max_abs_error']} "
                  f"rms={stats['rms_error']} worst_z={stats['worst_z']}", flush=True)
        if stats["max_abs_error"] <= accept_tol:
            break

        # Residual correction at existing rings (cancel subdivision shrinkage).
        err_rows = [r for r in rows if r["error"] is not None]
        ez = [r["z"] for r in err_rows]
        ee = [r["error"] for r in err_rows]
        new_radii = []
        for z, r in zip(ring_zs, ring_radii):
            # At the exact top rim a horizontal ray can miss; interpolate nearby error.
            residual = _interp_xy(ez, [-e for e in ee], z)  # residual = target - measured
            new_radii.append(max(0.02, r + residual))
        ring_radii = new_radii

        # Add a ring where the silhouette is still locally worst and poorly served.
        worst = max(err_rows, key=lambda r: abs(r["error"]))
        if (abs(worst["error"]) > accept_tol * 1.5 and len(ring_zs) < max_rings
                and min(abs(worst["z"] - z) for z in ring_zs) > 0.025):
            insert_z = round(worst["z"], 2)
            if insert_z in ring_zs:
                insert_z = round((worst["z"] + min(ring_zs, key=lambda z: abs(z - worst["z"]))) / 2.0, 2)
            if insert_z in ring_zs:
                continue
            old_zs, old_rs = list(ring_zs), list(ring_radii)
            ring_zs = sorted(old_zs + [insert_z])
            ring_radii = [_interp_xy(old_zs, old_rs, z) for z in ring_zs]
            idx = ring_zs.index(insert_z)
            approx_r = _interp_xy(old_zs, old_rs, insert_z) + (worst["target"] - worst["measured"])
            ring_radii[idx] = max(0.02, approx_r)
            if verbose:
                print(f"  insert ring at z={insert_z} (error {worst['error']})", flush=True)

    final_target = build_target(intent, spec, surface, ring_zs, ring_radii)
    TARGET_OUT.write_text(json.dumps(final_target, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Measure and freeze fill/finish contracts from the current exported lesson.
    frozen = measure_mod.measure(final_target, LESSON_OUT)
    contracts_out = {intent["name"]: frozen}
    CONTRACTS_OUT.write_text(json.dumps(contracts_out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Regenerate with the frozen contracts, export and run the real geometry gate.
    lesson = plan_and_export(blender, intent, final_target, contracts_out, LESSON_OUT)
    checked = subprocess.run(
        [sys.executable, str(ROOT / "engine/check.py"), str(LESSON_OUT)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    check_ok = checked.returncode == 0 and "geometry OK" in checked.stdout
    rows = silhouette_errors(surface, LESSON_OUT, object_name, sample_zs)
    stats = summarize(rows)
    k1, k2, iw, imax = _chapter_indices(surface, ring_zs)
    steps = sum(len(ch["steps"]) for ch in lesson["chapters"])
    evidence = {
        "intent": str(Path(intent_path).name),
        "intent_surface": {
            "z_floor": surface.z0, "z_foot_top": surface.z_foot, "z_waist": surface.z_waist,
            "z_stem_top": surface.z_stem_top, "z_belly_max": surface.z_belly,
            "z_neck": surface.z_neck, "z_rim": surface.H,
        },
        "decided": {
            "ring_count": len(ring_zs),
            "rings_per_chapter": [k1, k2 - k1, len(ring_zs) - k2],
            "ring_z": [round(z, 4) for z in ring_zs],
            "control_radii": [round(r, 4) for r in ring_radii],
            "max_radius_ring_index": imax,
            "max_radius_ring_z": round(ring_zs[imax], 4),
            "max_control_radius": round(max(ring_radii), 4),
            "waist_ring_z": round(ring_zs[iw], 4),
            "steps": steps,
        },
        "iterations": history,
        "final": {"max_abs_error": stats["max_abs_error"], "rms_error": stats["rms_error"],
                  "worst_z": stats["worst_z"], "worst_error": stats["worst_error"],
                  "accept_tol": accept_tol, "geometry_check": "OK" if check_ok else checked.stdout[-500:],
                  "check_stdout": checked.stdout.strip().splitlines()[-3:]},
        "frozen_contracts": frozen,
        "final_samples": rows,
    }
    EVIDENCE_OUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if verbose:
        print(f"final: rings={len(ring_zs)} steps={steps} max_err={stats['max_abs_error']} "
              f"geometry={'OK' if check_ok else 'FAIL'}", flush=True)
    if not check_ok:
        raise RuntimeError("final lesson failed engine/check.py:\n" + checked.stdout + checked.stderr)
    return evidence


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--intent", default=str(INTENT))
    parser.add_argument("--iterations", type=int, default=6)
    parser.add_argument("--blender", default=None)
    args = parser.parse_args(argv)
    run_experiment(Path(args.intent), args.blender, args.iterations)


if __name__ == "__main__":
    main()