"""Validate both proportion-transfer variants against the shared vessel contract.

Usage: python3 courses/goblet_cavity/variants/verify_variants.py /tmp/variants
where /tmp/variants/<name>/probe.json is output of vessel_probe.py.
Contracts in contracts.json are static review targets, not generated.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from vessel_evidence_core import validate_vessel


def main():
    root = Path(sys.argv[1])
    contracts = json.loads((HERE / "contracts.json").read_text(encoding="utf-8"))
    ok_all = True
    for name, contract in contracts.items():
        probe = json.loads((root / name / "probe.json").read_text(encoding="utf-8"))
        try:
            summary = validate_vessel(probe, contract, name)
            print(json.dumps({"name": name, "ok": True, **{
                k: summary[k] for k in (
                    "cavity_liters", "wall_true_min_m", "wall_face_center_nearest_m",
                    "control_loops", "control_loop_order_is_path", "overall_m",
                    "cavity_crosscheck_rel_diff")}}, ensure_ascii=False))
        except ValueError as exc:
            ok_all = False
            print(json.dumps({"name": name, "ok": False, "error": str(exc)}, ensure_ascii=False))
    print("ALL PASS" if ok_all else "FAIL")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()