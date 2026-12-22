# test-suite: blender order=16
"""End-to-end gates for the four bow structural variants.

For each committed variant lesson:
  regenerate it from make_variants.py and compare with the committed JSON
  -> export with real Blender -> engine/check.py (step expectations + static contracts)
  -> native replay in a clean directory -> structural signature match.
Then run one semantic mutant per variant; the chapter contracts must reject it.
"""
import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import blender_command
import test_native_replay as nr

VARIANTS = ROOT / "courses/bow/variants"


def load_maker():
    spec = importlib.util.spec_from_file_location("bow_make_variants", VARIANTS / "make_variants.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(cmd, timeout=300):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def write_lesson(root, stem, lesson):
    case = root / stem
    case.mkdir(parents=True)
    path = case / f"{stem}.json"
    path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
    return case, path


def export(blender, path):
    result = run([blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
                  "--python", ROOT / "engine/export.py", "--", path])
    assert result.returncode == 0, result.stdout + result.stderr


def check(path):
    return run([sys.executable, ROOT / "engine/check.py", path])


def find_step(lesson, chapter, predicate):
    hit = [s for s in lesson["chapters"][chapter]["steps"] if predicate(s)]
    assert len(hit) == 1, hit
    return hit[0]


def mutants():
    """(name, chapter, mutate, expected check message fragment)"""
    def wide_flat(lesson):
        step = find_step(lesson, 1, lambda s: s["cmd"] == "G X 0.6")
        step["cmd"] = "G X 0.3"

    def offset(lesson):
        step = find_step(lesson, 3, lambda s: s["cmd"] == "G Z 0.45")
        step["cmd"] = "G Z 0.25"

    def asym(lesson):
        step = find_step(lesson, 4, lambda s: s["cmd"] == "G Z 0.06")
        step["cmd"] = "G Z 0.15"

    def extra_rings(lesson):
        steps = lesson["chapters"][1]["steps"]
        idx = next(i for i, s in enumerate(steps) if s.get("title") == "左翼补一条静止支撑线")
        steps.pop(idx)

    def extra_rings_anchor(lesson):
        step = find_step(lesson, 2, lambda s: s["cmd"] == "LOOP")
        step["near"] = [0.1, -1, 1]

    return (
        ("bow_wide_flat", "bow_wide_flat", wide_flat, "Chapter 2 蝴蝶结 size"),
        ("bow_offset", "bow_offset", offset, "Chapter 4 束带 center"),
        ("bow_asym", "bow_asym", asym, "Chapter 5 飘带右 notch depth"),
        ("bow_extra_rings", "bow_extra_rings", extra_rings, "Chapter 2 蝴蝶结 not symmetric about X=0"),
        ("bow_extra_rings", "bow_extra_rings_anchor", extra_rings_anchor, "LOOP expected a ring of 18 edges"),
    )


def main():
    blender = blender_command()
    maker = load_maker()
    generated = dict(maker.variants())
    committed = {name: json.loads((VARIANTS / f"{name}.json").read_text(encoding="utf-8"))
                 for name in generated}
    assert list(generated) == ["bow_wide_flat", "bow_offset", "bow_asym", "bow_extra_rings"]
    for name in generated:
        assert generated[name] == committed[name], f"{name}.json is stale; run make_variants.py"

    with TemporaryDirectory(prefix="bow-variants-") as tmp:
        root = Path(tmp)
        for name, lesson in generated.items():
            stem = name.replace("_", "-")
            case, path = write_lesson(root / "variants", stem, lesson)
            export(blender, path)
            chk = check(path)
            assert chk.returncode == 0 and "geometry OK" in chk.stdout, chk.stdout + chk.stderr
            replay_script = case / f"{stem}_replay.py"
            nr.generate(path, replay_script)
            clean = root / f"{stem}-clean"
            clean.mkdir()
            replay_out = root / f"{stem}-replay"
            rr = nr.invoke(blender, replay_script, "--output", replay_out, cwd=clean)
            assert rr.returncode == 0, rr.stdout
            nr.assert_complete(replay_out)
            nr.assert_match(nr.signature(case / "output" / stem), nr.signature(replay_out),
                            f"{name} native replay")
            print(json.dumps({"variant": name, "steps": sum(len(c["steps"]) for c in lesson["chapters"]),
                              "check": chk.stdout.strip().splitlines()[-1], "native_replay": "matched"},
                             ensure_ascii=False))

        for name, label, mutate, expected in mutants():
            lesson = copy.deepcopy(committed[name])
            mutate(lesson)
            stem = label.replace("_", "-") + "-mutant"
            _, path = write_lesson(root / "mutants", stem, lesson)
            export(blender, path)
            chk = check(path)
            assert chk.returncode != 0 and expected in chk.stderr, chk.stdout + chk.stderr
            print(json.dumps({"mutant": label, "rejected": True, "expected": expected}, ensure_ascii=False))
    print("4 variants exported, checked and natively replayed; 5 semantic mutants rejected")


if __name__ == "__main__":
    main()