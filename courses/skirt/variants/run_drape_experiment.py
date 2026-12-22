"""Compare independent skirt controls, relaxed keys and native cloth on a fixed proxy.

All controls start from the same editable fitted cage. A collision-free result
alone is not an acceptable garment, and simulation is not a production rig.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import struct

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fit_pose_probe import measure_current_pose, probe
from stride_quality import capture, measure, phase_signature
from run_stride_experiment import CASES, self_contact
import stride_corrective
import drape_projected
import drape_sector_rig
import drape_cloth


def clear(row):
    return not any(p["penetrating"] for p in row["collision"].values())


def ranking(row):
    """Prefer clearance then the smallest worst edge distortion at screening endpoint."""
    q = row["quality"]["readings"]["edge_length_ratio"]
    hits = sum(p["inside_vertices"] + p["intersecting_triangles"] for p in row["collision"].values())
    return (not row["quality"]["invariant_pass"], hits > 0, hits, max(q["max"], 1/q["min"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fit", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    source = args.fit.resolve(strict=True)
    receipt = json.loads((source.parent / "report.json").read_text(encoding="utf-8"))
    if not (receipt.get("geometry_controls_passed") and receipt.get("reopened", {}).get("passed")
            and receipt.get("blender") == bpy.app.version_string):
        parser.error("use a passing fitted replay with its same-version report")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    signature = hashlib.sha256(source.read_bytes()).hexdigest()

    def reopen(path=source):
        bpy.ops.wm.open_mainfile(filepath=str(path))

    reopen()
    basis = capture()
    report = {"schema": 1, "blender": bpy.app.version_string, "fit_sha256": signature,
              "source_replay_receipt": receipt["source_replay_receipt"],
              "timeline_frames": list(drape_cloth.SAMPLES),
              "neutral_hem_crest_angles_deg": phase_signature(basis),
              "scope": "single synthetic proxy; finite sample/trajectory; not real character QA",
              "proxy_controls": probe()["controls"], "screening": {}, "routes": {}}

    def snapshot(left, right, *, self_check=False):
        bpy.context.view_layer.update()
        row = {"collision": measure_current_pose(left, right), "quality": measure(basis)}
        if self_check:
            row["nonadjacent_self_intersections"] = self_contact()
        return row

    def screen(name, route, candidates):
        rows = []
        for kwargs in candidates:
            reopen()
            params = route.install(**kwargs)
            route.set_pose(50, -14)
            rows.append({"kwargs": kwargs, "setup": params, **snapshot(50, -14)})
        report["screening"][name] = rows
        # Sector rig is intended as a low-distortion baseline, not a
        # zero-at-all-costs solver. If any choices avoid warnings, prioritize those.
        pool = [row for row in rows if not row["quality"]["warnings"]] if name == "sector" else []
        return min(pool or rows, key=ranking)["kwargs"]

    projected = screen("projected", drape_projected, [{"cap": c} for c in drape_projected.ALLOWED_CAPS])
    sector = screen("sector", drape_sector_rig, drape_sector_rig.CANDIDATES)

    # The old radial route (same fixed 75mm) remains the unmodified control.
    for name, route, kwargs in (("radial", stride_corrective, {}),
                                ("projected", drape_projected, projected),
                                ("sector", drape_sector_rig, sector)):
        reopen()
        setup = route.install(**kwargs)
        data = {"setup": setup, "kwargs": kwargs, "poses": {}}
        for label, left, right in CASES:
            route.set_pose(left, right)
            data["poses"][label] = snapshot(left, right, self_check=label in {"standing", "left_50", "right_50"})
            if label == "left_50":
                bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{name}-left50.blend"))
        route.set_pose(0, 0)
        data["reset"] = snapshot(0, 0)
        bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{name}-neutral.blend"))
        # Denser independent angle holdout; record collision on all samples,
        # not only the training angle. No claim of continuous time proof.
        data["dense"] = {}
        for side in ("left", "right"):
            for k in range(1, 21):
                a = 2.5*k
                pose = (a, -.28*a) if side == "left" else (-.28*a, a)
                label = f"{side}_{a:g}"
                if label in data["poses"]:
                    data["dense"][label] = data["poses"][label]
                else:
                    route.set_pose(*pose)
                    data["dense"][label] = snapshot(*pose)
        # A repeat of a non-endpoint after reversed movement must give same values.
        route.set_pose(37.5, -10.5)
        data["return_midpoint"] = snapshot(37.5, -10.5)
        data["timeline_samples"] = {}
        for frame in drape_cloth.SAMPLES:
            left, right = drape_cloth._pose(frame)
            route.set_pose(left, right)
            data["timeline_samples"][str(frame)] = snapshot(left, right)
        reopen(out / f"{name}-left50.blend")
        data["reopen_left50"] = snapshot(50, -14)
        report["routes"][name] = data

    def cage_coordinates():
        return [tuple(v.co) for v in bpy.context.scene.objects["Skirt_Main"].data.vertices]

    def update_hash(digest, points):
        digest.update(struct.pack("<"+"f"*(3*len(points)), *(v for p in points for v in p)))

    # Cloth has a genuine sequential state. The solver's cage is captured
    # separately; downstream measurement must not toggle the live Cloth stack.
    for name, collision in (("cloth", True), ("cloth_no_collision", False)):
        reopen()
        meta = drape_cloth.install(collision=collision)
        data = {"setup": meta, "samples": {}, "trajectory_collision": {}}
        digest = hashlib.sha256()
        saved_cages = {}
        for frame in range(1, drape_cloth.FRAME_END + 1):
            left, right = drape_cloth.advance(frame)
            points = cage_coordinates()
            update_hash(digest, points)
            if collision and frame in (32, 68):
                saved_cages[frame] = points
            data["trajectory_collision"][str(frame)] = {"angles": [left, right],
                                                        "collision": measure_current_pose(left, right)}
            if frame in drape_cloth.SAMPLES:
                data["samples"][str(frame)] = snapshot(left, right, self_check=frame in (1, 32, 68))
        data["cage_trajectory_sha256"] = digest.hexdigest()
        report["routes"][name] = data
        if collision:
            # Replay from a fresh file WITHOUT the per-frame QA probes, to
            # detect accidental scene/cache effects from measurement itself.
            reopen()
            drape_cloth.install(collision=True)
            repeat = hashlib.sha256()
            for frame in range(1, drape_cloth.FRAME_END + 1):
                drape_cloth.advance(frame)
                update_hash(repeat, cage_coordinates())
            data["probe_free_repeat_sha256"] = repeat.hexdigest()
            data["probe_free_repeat_matches"] = (digest.hexdigest() == repeat.hexdigest())
            # Save honest static snapshots, not an unbaked cache pretending to animate.
            data["snapshot_reopen"] = {}
            for frame, points in saved_cages.items():
                reopen()
                target = bpy.context.scene.objects["Skirt_Main"].data
                for v, co in zip(target.vertices, points, strict=True):
                    v.co = co
                target.update()
                bpy.context.view_layer.update()
                path = out / f"cloth-frame{frame}-snapshot.blend"
                bpy.ops.wm.save_as_mainfile(filepath=str(path))
                bpy.ops.wm.open_mainfile(filepath=str(path))
                left, right = drape_cloth._pose(frame)
                data["snapshot_reopen"][str(frame)] = snapshot(left, right)

    report["input_unchanged"] = hashlib.sha256(source.read_bytes()).hexdigest() == signature
    checks = {"input_unchanged": report["input_unchanged"]}
    checks["cloth_repeat"] = report["routes"]["cloth"]["probe_free_repeat_matches"]
    checks["body_collision_negative"] = any(
        any(part["penetrating"] for part in row["collision"].values())
        for row in report["routes"]["cloth_no_collision"]["trajectory_collision"].values())
    for name in ("radial", "projected", "sector"):
        data = report["routes"][name]
        q = data["reset"]["quality"]
        checks[f"{name}_reset"] = (clear(data["reset"]) and q["invariant_pass"] and
                                     q["readings"]["body_max_motion_m"] <= 2e-6)
        for postfix, label, other in (("return", "left_37.5", "return_midpoint"),
                                      ("reopen", "left_50", "reopen_left50")):
            a, b = data["poses"][label], data[other]
            checks[f"{name}_{postfix}"] = (
                a["collision"] == b["collision"] and
                a["quality"]["invariants"] == b["quality"]["invariants"] and
                a["quality"]["warnings"] == b["quality"]["warnings"] and
                abs(a["quality"]["readings"]["body_max_motion_m"] -
                    b["quality"]["readings"]["body_max_motion_m"]) <= 2e-6)
    cloth = report["routes"]["cloth"]
    for frame, row in cloth["snapshot_reopen"].items():
        original = cloth["samples"][frame]
        checks[f"cloth_static_snapshot_{frame}"] = (
            original["collision"] == row["collision"] and
            original["quality"]["invariants"] == row["quality"]["invariants"] and
            original["quality"]["warnings"] == row["quality"]["warnings"] and
            abs(original["quality"]["readings"]["body_max_motion_m"] -
                row["quality"]["readings"]["body_max_motion_m"]) <= 2e-6)
    report["experiment_controls"] = checks
    (out / "drape.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)+"\n",
                                    encoding="utf-8")
    if not all(checks.values()):
        raise RuntimeError("experiment control differed; inspect drape.json before claiming reproducibility")

    print("DRAPE_EXPERIMENT: completed; inspect clearance and distortion, not a pass verdict")


if __name__ == "__main__":
    main()
