# test-suite: blender order=20
"""End-to-end gates for the two proportion-transfer variants.

For each committed variant lesson:
  export -> engine/check.py (selection visibility + pause points + geometry)
  -> vessel_probe.py -> shared contract (contracts.json)
  -> native replay file -> fresh Blender replay -> structural signature match.
"""
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import blender_command
import test_native_replay as nr

VARIANTS = ROOT / "courses/goblet_cavity/variants"


def run(cmd, timeout=300, cwd=None):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd)


def main():
    blender = blender_command()
    with TemporaryDirectory(prefix="goblet-variants-") as td:
        root = Path(td)
        for name in ("goblet_cup", "goblet_compote"):
            src = VARIANTS / f"{name}.json"
            lesson = json.loads(src.read_text(encoding="utf-8"))
            assert sum(len(c["steps"]) for c in lesson["chapters"]) == 44
            case_dir = root / name
            case_dir.mkdir()
            stem = name.replace("_", "-")
            course = case_dir / f"{stem}.json"
            course.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
            exp = run([blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
                       "--python", ROOT / "engine/export.py", "--", course])
            assert exp.returncode == 0, exp.stdout + exp.stderr
            chk = run([sys.executable, ROOT / "engine/check.py", course])
            assert chk.returncode == 0 and "geometry OK" in chk.stdout, chk.stdout + chk.stderr
            probe_json = case_dir / "probe.json"
            pr = run([blender, "-b", case_dir / "output" / stem / "model.blend",
                      "--python-exit-code", "1", "--python", ROOT / "courses/goblet_cavity/vessel_probe.py",
                      "--", probe_json])
            assert pr.returncode == 0, pr.stdout + pr.stderr
            sys.path.insert(0, str(ROOT / "courses/goblet_cavity"))
            from vessel_evidence_core import validate_vessel
            contract = json.loads((VARIANTS / "contracts.json").read_text(encoding="utf-8"))[name]
            summary = validate_vessel(json.loads(probe_json.read_text(encoding="utf-8")), contract, name)

            replay_script = case_dir / f"{name}_replay.py"
            nr.generate(course, replay_script)
            clean = root / f"{name}-clean"
            clean.mkdir()
            replay_out = root / f"{name}-replay"
            rr = nr.invoke(blender, replay_script, "--output", replay_out, cwd=clean)
            assert rr.returncode == 0, rr.stdout
            nr.assert_complete(replay_out)
            nr.assert_match(nr.signature(case_dir / "output" / stem), nr.signature(replay_out),
                            f"{name} native replay")
            print(json.dumps({
                "variant": name, "check": chk.stdout.strip().splitlines()[-1],
                "cavity_liters": summary["cavity_liters"],
                "wall_true_min_mm": round(summary["wall_true_min_m"] * 1000, 2),
                "control_loops": summary["control_loops"],
                "native_replay": "matched",
            }, ensure_ascii=False))


if __name__ == "__main__":
    main()