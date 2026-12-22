"""Distill a left-stride native Cloth teacher into editable pose controls."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fit_pose_probe import measure_current_pose, probe
from stride_quality import capture, measure, phase_signature
from run_stride_experiment import CASES, self_contact
from distill_common import validated_teacher, mirror_indices
import drape_cloth
import drape_projected
import drape_sector_rig
import distill_keys
import distill_projected
import distill_sector


def clear(row):
    return not any(p["penetrating"] for p in row["collision"].values())


def rank(row):
    q = row["quality"]["readings"]["edge_length_ratio"]
    hits = sum(v["inside_vertices"] + v["intersecting_triangles"] for v in row["collision"].values())
    return (not row["quality"]["invariant_pass"], hits > 0, hits,
            max(q["max"], 1/q["min"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fit", type=Path, required=True)
    parser.add_argument("--teacher", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    fit = args.fit.resolve(strict=True)
    teacher_path = args.teacher.resolve(strict=True)
    fit_sha = hashlib.sha256(fit.read_bytes()).hexdigest()
    teacher_sha = hashlib.sha256(teacher_path.read_bytes()).hexdigest()
    with np.load(teacher_path, allow_pickle=False) as source:
        teacher = {k: source[k] for k in source.files}
    if str(teacher["fit_sha256"]) != fit_sha or str(teacher["blender"]) != bpy.app.version_string:
        parser.error("teacher must be generated from this exact same-version fitted file")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)

    def reopen(path=fit):
        bpy.ops.wm.open_mainfile(filepath=str(path))

    reopen()
    obj = bpy.context.scene.objects["Skirt_Main"]
    neutral = validated_teacher(teacher, obj)
    mirror = mirror_indices(obj)
    if teacher["moving_right"].shape != (68, 288, 3) or not np.isfinite(teacher["moving_right"]).all():
        raise ValueError("invalid held-out right trajectory")
    # Deliberately do not pass held-out right data or pose-derived outcomes into training.
    train = {k: teacher[k] for k in ("baseline", "moving", "standing")}
    basis = capture()
    report = {"schema": 1, "blender": bpy.app.version_string, "fit_sha256": fit_sha,
              "teacher_sha256": teacher_sha, "neutral_hem_crest_angles_deg": phase_signature(basis),
              "teacher_motion_sha256": {k: hashlib.sha256(teacher[k].tobytes()).hexdigest()
                                       for k in ("moving", "standing", "moving_right")},
              "training_fields": list(train),
              "scope": "synthetic proxy, left-only endpoint training, finite poses; not production",
              "mirrored_points": len(mirror), "proxy_controls": probe()["controls"],
              "screening": {}, "routes": {}, "teacher_motion": {}}

    def snapshot(left, right, *, self_check=False):
        bpy.context.view_layer.update()
        row = {"collision": measure_current_pose(left, right), "quality": measure(basis)}
        if self_check:
            row["nonadjacent_self_intersections"] = self_contact()
        return row

    # Native teacher is evaluated only as an observation/reference. Gravity
    # settlement and right-stride data never enter the learned parameters.
    for key, motion in (("moving", "left"), ("standing", "standing"), ("moving_right", "right")):
        reopen()
        data = {}
        for frame in drape_cloth.SAMPLES:
            mesh = bpy.context.scene.objects["Skirt_Main"].data
            for v, pos in zip(mesh.vertices, teacher[key][frame-1], strict=True):
                v.co = pos
            mesh.update()
            left, right = drape_cloth.pose_at(frame, motion)
            row = snapshot(left, right)
            row["max_motion_residual_m"] = float(np.linalg.norm(
                teacher[key][frame-1]-teacher["standing"][frame-1], axis=1).max())
            data[str(frame)] = row
            if key != "standing" and frame in (32, 68):
                # Static cage view only; no fake cloth cache.
                bpy.ops.wm.save_as_mainfile(filepath=str(out / f"teacher-{motion}-frame{frame}.blend"))
        report["teacher_motion"][key] = data

    def learned_screen(name, route, candidates):
        rows = []
        for kwargs in candidates:
            reopen()
            meta = route.install(train, **kwargs)
            route.set_pose(50, -14)
            rows.append({"kwargs": kwargs, "setup": meta, **snapshot(50, -14)})
        report["screening"][name] = rows
        return min(rows, key=rank)["kwargs"]

    key_choice = learned_screen("keys", distill_keys,
                                [{"mode": k} for k in distill_keys.MODES])
    blend_choice = learned_screen("blend", distill_projected,
                                  distill_projected.CANDIDATES)
    # Both low-dimensional fits are meaningful design alternatives; evaluate
    # both, not silently select one using right/holdout scores.
    specs = (("projected_control", drape_projected, {"cap": 1.30}, False),
             ("sector_control", drape_sector_rig, {"sectors": 4, "kind": "slide"}, False),
             ("distilled_key", distill_keys, key_choice, True),
             ("distilled_blend", distill_projected, blend_choice, True),
             ("distilled_sector_xy", distill_sector, {"mode": "xy"}, True),
             ("distilled_sector_radial", distill_sector, {"mode": "radial"}, True))
    for name, route, kwargs, learned in specs:
        reopen()
        setup = route.install(train, **kwargs) if learned else route.install(**kwargs)
        data = {"setup": setup, "kwargs": kwargs, "poses": {}, "dense": {}}
        for label, left, right in CASES:
            route.set_pose(left, right)
            data["poses"][label] = snapshot(left, right, self_check=label in {"standing","left_50","right_50"})
            if label == "left_50":
                bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{name}-left50.blend"))
        for side in ("left", "right"):
            for k in range(1,21):
                a = 2.5*k
                label = f"{side}_{a:g}"
                if label in data["poses"]:
                    data["dense"][label] = data["poses"][label]
                else:
                    pose = (a,-.28*a) if side=="left" else (-.28*a,a)
                    route.set_pose(*pose)
                    data["dense"][label] = snapshot(*pose)
        route.set_pose(37.5,-10.5)
        data["return"] = snapshot(37.5,-10.5)
        route.set_pose(0,0)
        data["reset"] = snapshot(0,0)
        bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{name}-neutral.blend"))
        reopen(out / f"{name}-left50.blend")
        data["reopen"] = snapshot(50,-14)
        report["routes"][name] = data

    controls = {"fit_unchanged": hashlib.sha256(fit.read_bytes()).hexdigest() == fit_sha,
                "teacher_unchanged": hashlib.sha256(teacher_path.read_bytes()).hexdigest() == teacher_sha,
                "right_excluded_from_training": set(train) == {"baseline","moving","standing"}}
    for name, data in report["routes"].items():
        controls[name+"_reset"] = (clear(data["reset"]) and data["reset"]["quality"]["invariant_pass"]
                                   and data["reset"]["quality"]["readings"]["body_max_motion_m"] <= 2e-6)
        for postfix, label in (("return","left_37.5"),("reopen","left_50")):
            a, b = data["poses"][label], data[postfix]
            controls[name+"_"+postfix] = (
                a["collision"] == b["collision"] and a["quality"]["invariants"] == b["quality"]["invariants"]
                and a["quality"]["warnings"] == b["quality"]["warnings"]
                and abs(a["quality"]["readings"]["body_max_motion_m"]-
                        b["quality"]["readings"]["body_max_motion_m"]) <= 2e-6)
    report["experiment_controls"] = controls
    (out / "distill.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n",
                                     encoding="utf-8")
    if not all(controls.values()):
        raise RuntimeError("experiment control failed; inspect distill.json")
    print("DISTILL_EXPERIMENT: completed; no production verdict")


if __name__ == "__main__":
    main()
