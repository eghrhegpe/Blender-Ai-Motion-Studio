# test-suite: manual
"""Real Blender route comparison, standalone replay, assembly and negative controls."""
import argparse
import copy
import hashlib
import json
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path

from test_native_replay import ROOT, assert_complete, assert_match, generate, invoke, ok, signature
from toolchain import blender_command

VARIANTS = ROOT / "courses/nightstand/variants"
sys.path.insert(0, str(VARIANTS))
from rotated_route import SOURCE, rotated_route


def assembly(blender, reference, model, mode, report, linked):
    flags = ["--linked"] if linked else []
    proc = invoke(blender, VARIANTS / "check_rotated_assembly.py",
                  reference, model, "--mode", mode, *flags,
                  "--self-test", "--json", report, cwd=model.parent)
    ok(proc)
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["fixed_geometry_unchanged"] and len(data["negative_controls"]) == 3
    assert data["exact_world_facets_match_10um"] is (True if mode=="exact" else None)
    # Test the existing 141 discrete slide positions as well; the thickness
    # oracle is shape-specific and is not a general collision solver.
    proc = subprocess.run([blender, "-b", "-t", "2", str(model),
                           "--python-exit-code", "1", "-P",
                           str(ROOT / "tests/test_nightstand.py")],
                          capture_output=True, text=True, timeout=120)
    ok(proc)
    assert "141 positions OK" in proc.stdout
    return data


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--blender", default=blender_command())
    ap.add_argument("--evidence", type=Path, help="new directory for native .blend and JSON evidence")
    args=ap.parse_args()
    if args.evidence:
        args.evidence=args.evidence.resolve()
        args.evidence.mkdir(parents=True,exist_ok=False)
    original=SOURCE.read_bytes()
    lesson=json.loads(original)
    invalid=copy.deepcopy(lesson)
    invalid["chapters"][1]["steps"][2]["cmd"]="I 0.05"
    try:
        rotated_route(invalid)
    except ValueError:
        pass
    else:
        raise AssertionError("stale derivation accepted a changed cabinet wall")
    with TemporaryDirectory(prefix="nightstand-rotated-") as tmp:
        base=Path(tmp)
        stock=base/"stock"; stock.mkdir()
        source=stock/"nightstand.json"; source.write_bytes(original)
        ok(invoke(args.blender,ROOT/"engine/export.py",source,cwd=stock))
        reference=stock/"output/nightstand/model.blend"
        assembly(args.blender,reference,reference,"exact",stock/"assembly.json",False)
        if args.evidence:
            shutil.copyfile(reference,args.evidence/"stock.blend")
            shutil.copyfile(stock/"assembly.json",args.evidence/"stock.json")
        print("Stock: 48 steps; 141 travel positions; 3/3 negative controls rejected",flush=True)

        for exact in (False,True):
            mode="exact" if exact else "direct"
            case=base/mode; case.mkdir()
            course=case/"nightstand.json"
            variant=rotated_route(lesson,exact=exact)
            steps=sum(len(c["steps"]) for c in variant["chapters"])
            assert len(lesson["chapters"])==7 and steps == (47 if exact else 42)
            course.write_text(json.dumps(variant,ensure_ascii=False),encoding="utf-8")
            ok(invoke(args.blender,ROOT/"engine/export.py",course,cwd=case))
            output=case/"output/nightstand"
            subprocess.run([sys.executable,str(ROOT/"engine/check.py"),str(course)],
                           cwd=ROOT,check=True,timeout=120)
            replay,native=case/"replay.py",case/"native"
            generate(course,replay);ok(invoke(args.blender,replay,"--output",native,cwd=case))
            assert_complete(native)
            assert_match(signature(output),signature(native),f"{mode} standalone replay")
            report=case/"assembly.json"
            result=assembly(args.blender,reference,native/"model.blend",mode,report,True)
            if args.evidence:
                shutil.copyfile(native/"model.blend",args.evidence/f"{mode}.blend")
                shutil.copyfile(report,args.evidence/f"{mode}.json")
            walls=result["drawers"]["下层抽屉"]["walls_m"]
            bottom=result["drawers"]["下层抽屉"]["bottom_m"]
            print(f"{mode}: {steps} steps; walls mm {[round(x*1000,3) for x in walls]}; bottom {bottom*1000:.3f}mm; replay, assembly and 141 travel positions OK",flush=True)
    assert hashlib.sha256(SOURCE.read_bytes()).digest()==hashlib.sha256(original).digest()


if __name__=="__main__":
    main()
