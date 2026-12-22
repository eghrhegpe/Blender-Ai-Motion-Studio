# test-suite: blender order=15
"""Real Blender controls for the bow's first ring scale (no film rendering)."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import BLENDER_ENV, blender_command


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--blender", default=blender_command(), help=f"defaults to {BLENDER_ENV} or the standard install")
    args = cli.parse_args()
    source = json.loads((ROOT / "courses/bow/bow.json").read_text(encoding="utf-8"))
    full_lesson = copy.deepcopy(source)
    source["chapters"] = source["chapters"][:1]
    steps = source["chapters"][0]["steps"] = source["chapters"][0]["steps"][:10]
    # The truncated ten-step fixture stops before subdivision/smoothing, so the full chapter's
    # evaluated-outcome expectation does not apply here; span checking is tested on its own.
    source["chapters"][0].pop("expect", None)
    assert steps[5]["cmd"] == "S X 1.5" and steps[8]["cmd"] == "S Z 0.25"
    # This independent expectation is held constant even in the wrong-axis recipe.
    assert steps[8]["expect"]["selection_world_span_ratio"] == {"Y": 1.0, "Z": 0.25}
    with TemporaryDirectory(prefix="bow-intent-") as root:
        for label, index, command, expected_error in (
            ("original", None, None, None),
            ("wider", 5, "S X 2.0", None),
            ("wrong-axis", 8, "S Y 0.25", "step 9"),
        ):
            lesson = copy.deepcopy(source)
            if index is not None:
                lesson["chapters"][0]["steps"][index]["cmd"] = command
            path = Path(root) / label / "bow.json"
            path.parent.mkdir()
            path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
            exported = run([args.blender, "-b", "--factory-startup", "-t", "2",
                            "--python-exit-code", "1", "--python", ROOT/"engine/export.py", "--", path])
            assert exported.returncode == 0, exported.stdout + exported.stderr
            checked = run([sys.executable, ROOT/"engine/check.py", path])
            if expected_error:
                assert (checked.returncode != 0 and expected_error in checked.stderr
                        and "selection world span ratio" in checked.stderr), checked.stdout + checked.stderr
            else:
                assert checked.returncode == 0 and "geometry OK" in checked.stdout, checked.stdout + checked.stderr
            print(label, "rejected" if expected_error else "accepted")

        for label, seed in (("notch", None), ("wrong-notch", [-.3, -1, .04])):
            lesson = copy.deepcopy(full_lesson)
            step = lesson["chapters"][4]["steps"][22]
            assert step["title"] == "选中底边中点"
            if seed is not None:
                step["near"] = seed
            path = Path(root) / label / "bow.json"
            path.parent.mkdir()
            path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
            exported = run([args.blender, "-b", "--factory-startup", "-t", "2",
                            "--python-exit-code", "1", "--python", ROOT/"engine/export.py", "--", path])
            assert exported.returncode == 0, exported.stdout + exported.stderr
            evidence = run([sys.executable, ROOT/"courses/bow/notch_evidence.py",
                            path.parent/"output/bow/topology.json"])
            if seed is None:
                assert evidence.returncode == 0, evidence.stderr
                assert json.loads(evidence.stdout)["moved_vertices"] == 1
            else:
                assert (evidence.returncode != 0 and "terminal bottom boundary" in evidence.stderr
                        ), evidence.stdout + evidence.stderr
            print(label, "rejected" if seed else "accepted")


if __name__ == "__main__":
    main()
