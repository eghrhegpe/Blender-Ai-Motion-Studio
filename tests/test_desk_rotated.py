# test-suite: manual
"""Native A/B/C desk comparison. Includes wider-cabinet and rotated-axis exercises."""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from test_native_replay import ROOT, invoke, ok, generate, assert_complete, assert_match, signature
from test_desk_layout import assembly, check
from test_desk_direct import check_mesh_sharing, DIRECT_GROUPS
from test_desk_linked import PROBE
from toolchain import blender_command

VARIANTS = ROOT / "courses/desk/variants"
sys.path.insert(0, str(VARIANTS))
from direct_route import DeskSpec, direct_route, SOURCE
from rotated_route import rotated_route


def build(blender, folder, lesson):
    folder.mkdir(parents=True)
    course=folder/"desk.json"
    course.write_text(json.dumps(lesson,ensure_ascii=False),encoding="utf8")
    ok(invoke(blender,ROOT/"engine/export.py",course,cwd=folder))
    result=check(course)
    ok(result)
    print(result.stdout.strip(),flush=True)
    out=folder/"output/desk"
    assembly(out)
    return course,out


def oracle(blender, ref, model, width, mode):
    result=invoke(blender,VARIANTS/"check_rotated_desk.py",ref,model,
                  "--cabinet-width",width,"--mode",mode,"--self-test","--edit-probe",cwd=model.parent)
    ok(result)
    row=json.loads(next(line.removeprefix("DESK_ROTATED ") for line in result.stdout.splitlines()
                        if line.startswith("DESK_ROTATED ")))
    assert row["fixed_geometry_unchanged"] and row["mesh_data_count"]==5
    assert len(row["negative_controls"])==3 and all(x["rejected"] for x in row["negative_controls"])
    return row


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--blender",default=blender_command())
    ap.add_argument("--evidence",type=Path,help="new directory for default native models and JSON")
    args=ap.parse_args()
    if args.evidence:
        args.evidence=args.evidence.resolve()
        args.evidence.mkdir(parents=True,exist_ok=False)
    before=SOURCE.read_bytes()
    with TemporaryDirectory(prefix="desk-rotated-") as td:
        root=Path(td)
        for width in (.44,.50):
            spec=DeskSpec(cabinet_w=width)
            work=root/str(width);work.mkdir()
            base=direct_route(spec)
            assert sum(len(c["steps"]) for c in base["chapters"])==57
            _,ref=build(args.blender,work/"baseline",base)
            if args.evidence and width==.44:
                shutil.copyfile(ref/"model.blend",args.evidence/"baseline.blend")
            for exact in (False,True):
                mode="exact" if exact else "direct"
                lesson=rotated_route(spec,exact=exact)
                assert sum(len(c["steps"]) for c in lesson["chapters"])==(60 if exact else 55)
                course,out=build(args.blender,work/mode,lesson)
                model=out/"model.blend"
                if width==.44:
                    script,native=work/mode/"replay.py",work/mode/"native"
                    generate(course,script)
                    ok(invoke(args.blender,script,"--output",native,cwd=work/mode))
                    assert_complete(native)
                    assert_match(signature(out),signature(native),f"desk {mode} standalone replay")
                    model=native/"model.blend"
                    # Reuse the established native shared-mesh edit and
                    # independent movement exercise on the rotated objects.
                    edited=work/mode/"edited.blend"
                    run=subprocess.run([args.blender,"-b","-t","2",str(model),"--python-exit-code","1",
                                         "--python-expr",PROBE.format(linked=True,output=str(edited))],
                                       text=True,capture_output=True,encoding="utf8",errors="replace",timeout=120)
                    ok(run)
                    print(next(l for l in run.stdout.splitlines() if l.startswith("DESK_LINKED ")))
                    check_mesh_sharing(args.blender,edited,DIRECT_GROUPS,8)
                data=oracle(args.blender,ref/"model.blend",model,width,mode)
                print(f"width={width:.2f} {mode}: {data['drawers']['下层抽屉']}",flush=True)
                if args.evidence and width==.44:
                    shutil.copyfile(model,args.evidence/f"{mode}.blend")
                    (args.evidence/f"{mode}.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    assert SOURCE.read_bytes()==before


if __name__=="__main__":
    main()
