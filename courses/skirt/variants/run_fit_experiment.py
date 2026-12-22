"""Run a non-production skirt fitting experiment on an independently replayed model.

Blender invocation and reproduction are documented in FIT-EXPERIMENT.md.
No original asset (nor the formal lesson) is modified.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2]))

from fit_geometry import apply_fit
from fit_verify import capture, verify
from fit_pose_probe import probe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    source = args.baseline.resolve(strict=True)
    if source.suffix.lower() != ".blend":
        parser.error("expected a native .blend replay result")
    # The standard standalone replay already emits a frozen source receipt.
    # Verify it against the current checkout before accepting a baseline.
    receipt = json.loads((source.parent / "replay.json").read_text(encoding="utf-8"))
    repo = HERE.parents[2]
    inputs = {name: repo / "engine" / name for name in
              ("scene.py", "mesh_ops.py", "snapshot_rows.py", "export.py")}
    inputs["skirt.json"] = HERE.parent / "skirt.json"
    expected = {name: hashlib.sha256(path.read_bytes()).hexdigest()
                for name, path in inputs.items()}
    if (receipt.get("schema") != 1 or receipt.get("course") != "skirt"
            or receipt.get("steps") != 85 or receipt.get("inputs_sha256") != expected
            or receipt.get("blender") != bpy.app.version_string):
        parser.error("baseline replay receipt does not match this 85-step source and Blender version")
    out = args.out.resolve()
    if out.exists():
        parser.error("output directory must be new; never overwrite evidence")
    out.mkdir(parents=True)
    signature = hashlib.sha256(source.read_bytes()).hexdigest()

    def reopen():
        bpy.ops.wm.open_mainfile(filepath=str(source))

    reopen()
    frozen = capture()
    report = {
        "schema": 1,
        "blender": bpy.app.version_string,
        "baseline_sha256": signature,
        "source_replay_receipt": receipt,
        "scope": "synthetic body/pose pressure probe only; no rig, cloth simulation or real-character certification",
        "baseline": {"pose_probe": probe()},
        "cases": {},
    }
    for name in ("fit", "leak", "scale"):
        reopen()
        metrics = apply_fit(name)
        verdict = verify(frozen)
        row = {"geometry": metrics, "verification": verdict}
        if name == "fit" and verdict["passed"]:
            # Save before invoking the read-only pressure probe; this is an editable garment only.
            bpy.ops.wm.save_as_mainfile(filepath=str(out / "fit.blend"))
        if name == "fit":
            row["pose_probe"] = probe()
        report["cases"][name] = row
    report["baseline_unchanged"] = hashlib.sha256(source.read_bytes()).hexdigest() == signature
    def failed_checks(name):
        return {key for key, val in report["cases"][name]["verification"]["checks"].items()
                if not val["passed"]}

    # A negative control must be rejected for its intended physical failure,
    # not merely because the verifier crashed or an unrelated invariant broke.
    report["geometry_controls_passed"] = (
        report["baseline_unchanged"]
        and report["cases"]["fit"]["verification"]["passed"]
        and not report["cases"]["leak"]["verification"]["passed"]
        and not report["cases"]["scale"]["verification"]["passed"]
        and {"control_interface", "Skirt_Waistband_waist_target"} <= failed_checks("leak")
        and {"hem_unchanged_xy_lowered_40mm", "waistband_height_and_taper",
             "Skirt_Main_solidify", "Skirt_Waistband_solidify"} <= failed_checks("scale")
    )
    # A newly saved asset must still satisfy the independent checks on reopen.
    if report["cases"]["fit"]["verification"]["passed"]:
        bpy.ops.wm.open_mainfile(filepath=str(out / "fit.blend"))
        report["reopened"] = verify(frozen)
        report["geometry_controls_passed"] = bool(
            report["geometry_controls_passed"] and report["reopened"]["passed"]
        )
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False,
                                                allow_nan=False) + "\n", encoding="utf-8")
    print("FIT_EXPERIMENT:", "PASS" if report["geometry_controls_passed"] else "FAIL")
    if not report["geometry_controls_passed"]:
        raise RuntimeError("geometry or deliberate negative control did not meet experiment contract")


if __name__ == "__main__":
    main()
