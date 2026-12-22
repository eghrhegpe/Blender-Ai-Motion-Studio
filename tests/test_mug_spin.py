# test-suite: manual
"""Real Blender stock/Spin sweep and native editing proof; no production lesson changes."""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import mkdtemp

ROOT = Path(__file__).resolve().parents[1]
VARIANTS = ROOT / "courses/mug/variants"
SOURCE = ROOT / "courses/mug/mug.json"
sys.path[:0] = [str(VARIANTS), str(ROOT / "engine")]
from check_spin_geometry import measure, negative_controls
from toolchain import blender_command


def run(blender, script, work, *args):
    result = subprocess.run(
        [blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
         "-P", str(script), "--", *map(str, args)],
        cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", timeout=180,
    )
    (work / "blender.log").write_text(result.stdout, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{script.name}: {result.returncode}\n{result.stdout[-3000:]}")
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default=blender_command())
    parser.add_argument("--evidence", type=Path, help="new directory; preserves Blender models and report")
    args = parser.parse_args()
    if args.evidence:
        root = args.evidence.resolve()
        root.mkdir(parents=True, exist_ok=False)
    else:
        root = Path(mkdtemp(prefix="mug-spin-"))
    before = SOURCE.read_bytes()
    report = {}
    for name, segments in (("stock", None), ("spin4", 4), ("spin8", 8),
                           ("spin12", 12), ("spin16", 16), ("reverse", -8)):
        work = root / name
        work.mkdir()
        course = work / "mug.json"
        course.write_bytes(before)
        script = ROOT / "engine/export.py" if segments is None else VARIANTS / "spin_export.py"
        extra = () if segments is None else (segments,)
        run(args.blender, script, work, course, *extra)
        output = work / "output/mug"
        if segments is None:
            stock = measure(output)
            assert stock["steps"] == 55 and not stock["failures"], stock
            assert [len(v) for v in stock["rays"].values()] == [2, 2, 4, 0, 0, 2]
            report[name] = stock
            report["negative_controls"] = negative_controls(output, stock["rays"])
        else:
            row = measure(output, stock["rays"])
            assert row["steps"] == 34, row
            report[name] = row
            if segments == 4:
                assert "size" in row["failures"], row
            elif segments < 0:
                assert {"杯把弧段", "bridge.topology.self_intersections",
                        "final.topology.self_intersections"} <= set(row["failures"]), row
                assert row["topology"]["bridge"]["boundaries"] == 0, row
            else:
                assert not row["failures"], row
        print(name, report[name]["size"], report[name]["failures"], flush=True)
    # Use Blender's own GUI-equivalent Delete/Select/Bridge operations and
    # save/reopen edit probe, rather than reusing only the engine's bridge.
    work = root / "native-edit"
    work.mkdir()
    proof = work / "proof"
    output = run(args.blender, VARIANTS / "native_spin_edit.py", work, "--out", proof)
    assert "Native Spin GUI-equivalent proof PASS" in output, output[-2000:]
    report["gui_equivalent_native_edit"] = json.loads(
        (proof / "native-spin-edit.json").read_text(encoding="utf-8")
    )
    assert report["gui_equivalent_native_edit"]["reopened_edit"]["moved"] == 48
    assert SOURCE.read_bytes() == before
    (root / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n",
                                      encoding="utf-8")
    print("MUG SPIN OK:", root)


if __name__ == "__main__":
    main()
