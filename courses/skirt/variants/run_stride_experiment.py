"""Compare three editable pose routes on the fitted skirt, not a production rig."""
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
from engine.topology_math import self_intersections
from stride_quality import capture, measure, phase_signature, twist_negative
import stride_rig
import stride_corrective


# The endpoint used by the original experiment; smaller steps and the
# reflected stride are holdouts, not new training targets.
ANGLES = (7.5, 15, 22.5, 30, 37.5, 45, 47.5, 50)
CASES = [("standing", 0, 0)]
CASES += [(f"left_{a:g}", a, -.28*a) for a in ANGLES]
CASES += [(f"right_{a:g}", -.28*a, a) for a in ANGLES]


def self_contact():
    """Nonadjacent self-intersection pairs within each evaluated garment part."""
    result = {}
    dg = bpy.context.evaluated_depsgraph_get()
    for name in ("Skirt_Main", "Skirt_Waistband"):
        obj = bpy.context.scene.objects[name].evaluated_get(dg)
        mesh = obj.to_mesh()
        try:
            mesh.calc_loop_triangles()
            vertices = np.array([obj.matrix_world @ v.co for v in mesh.vertices])
            tris = np.array([tuple(t.vertices) for t in mesh.loop_triangles], dtype=int)
            result[name] = self_intersections(vertices, tris)
        finally:
            obj.to_mesh_clear()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fit", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    source = args.fit.resolve(strict=True)
    if source.suffix.lower() != ".blend":
        parser.error("expected fitted native .blend")
    receipt = json.loads((source.parent / "report.json").read_text(encoding="utf-8"))
    if not (receipt.get("geometry_controls_passed") and receipt.get("reopened", {}).get("passed")
            and receipt.get("blender") == bpy.app.version_string):
        parser.error("fitted model must come from a passing same-version fit experiment")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    signature = hashlib.sha256(source.read_bytes()).hexdigest()

    def reopen(path=source):
        bpy.ops.wm.open_mainfile(filepath=str(path))

    reopen()
    baseline = capture()
    original_probe = probe()
    report = {"schema": 1, "blender": bpy.app.version_string, "fit_sha256": signature,
              "source_replay_receipt": receipt["source_replay_receipt"],
              "neutral_hem_crest_angles_deg": phase_signature(baseline),
              "scope": "single synthetic body, sampled poses; not full animation, cloth or true-character acceptance",
              "proxy_controls": original_probe["controls"], "cases": CASES, "routes": {}}

    def snapshot(left, right, *, self_check=False):
        bpy.context.view_layer.update()
        row = {"collision": measure_current_pose(left, right), "quality": measure(baseline)}
        if self_check:
            row["nonadjacent_self_intersections"] = self_contact()
        return row

    report["routes"]["static"] = {"poses": {n: snapshot(l, r, self_check=n in {"standing", "left_50", "right_50"}) for n, l, r in CASES}}
    reopen()
    twist_negative()
    report["quality_negative"] = snapshot(0, 0, self_check=True)

    for name, route, kwargs in (("armature", stride_rig, {}),
                                ("corrective", stride_corrective, {}),
                                ("forward", stride_corrective, {"direction": "forward"})):
        reopen()
        meta = route.install(**kwargs)
        data = {"setup": meta, "poses": {}}
        for label, left, right in CASES:
            route.set_pose(left, right)
            data["poses"][label] = snapshot(left, right, self_check=label in {"standing", "left_50", "right_50"})
            if label == "left_50":
                bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{name}-left50.blend"))
        route.set_pose(0, 0)
        data["reset"] = snapshot(0, 0)
        bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{name}-neutral.blend"))
        # Save/reopen posed asset, preserving its current state without rerunning install.
        reopen(out / f"{name}-left50.blend")
        data["reopen_left50"] = snapshot(50, -14)
        report["routes"][name] = data
    # Screen only the training endpoint; no claim of multi-pose validation
    # for these six deliberately small, fixed hybrid candidates.
    report["hybrid_endpoint_screen"] = []
    for weight in (.15, .25):
        for amplitude in (.035, .050, .060):
            reopen()
            rig = stride_rig.install(max_thigh_weight=weight, side_fade=.20)
            correction = stride_corrective.install(amplitude=amplitude)
            stride_rig.set_pose(50, -14)
            stride_corrective.set_pose(50, -14)
            report["hybrid_endpoint_screen"].append({
                "rig": rig, "corrective": correction, "pose": [50, -14],
                **snapshot(50, -14)})
    reopen()
    meta = stride_corrective.install(amplitude=.065, direction="forward")
    stride_corrective.set_pose(50, -14)
    report["forward_lower_amplitude_endpoint"] = {"setup": meta, **snapshot(50, -14)}
    report["source_unchanged"] = hashlib.sha256(source.read_bytes()).hexdigest() == signature
    def clear(row):
        return not any(obj["penetrating"] for obj in row["collision"].values())

    def neutral(row):
        q = row["quality"]
        return clear(row) and q["invariant_pass"] and not q["warnings"] and (
            q["readings"]["body_max_motion_m"] <= 2e-6)

    report["experiment_controls"] = {
        "static_standing_clear": clear(report["routes"]["static"]["poses"]["standing"]),
        "static_stride_interference": not clear(report["routes"]["static"]["poses"]["left_50"]),
        "collision_free_twist_rejected_by_quality": clear(report["quality_negative"])
            and "edge_strain" in report["quality_negative"]["quality"]["warnings"]
            and "hem_azimuth_drift" in report["quality_negative"]["quality"]["warnings"],
        "source_unchanged": report["source_unchanged"],
    }
    for name in ("armature", "corrective", "forward"):
        data = report["routes"][name]
        report["experiment_controls"][name+"_standing_and_reset"] = (
            neutral(data["poses"]["standing"]) and neutral(data["reset"]))
        before, after = data["poses"]["left_50"], data["reopen_left50"]
        report["experiment_controls"][name+"_reopen"] = (
            before["collision"] == after["collision"] and
            before["quality"]["invariants"] == after["quality"]["invariants"] and
            before["quality"]["warnings"] == after["quality"]["warnings"] and
            abs(before["quality"]["readings"]["body_max_motion_m"] -
                after["quality"]["readings"]["body_max_motion_m"]) <= 2e-6)
    # This is an experiment, not a gate requiring artificial zero intersections.
    (out / "stride.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n",
                                     encoding="utf-8")
    if not all(report["experiment_controls"].values()):
        raise RuntimeError("invalid experiment controls; see stride.json")
    print("STRIDE_EXPERIMENT: completed; inspect clearance AND deformation evidence")


if __name__ == "__main__":
    main()
