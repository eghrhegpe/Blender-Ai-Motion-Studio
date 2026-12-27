"""Bounded same-archive, native A/B capture experiment; never publication proof.

Select the most displaced eligible neutral focus and repeated-growth key groups
from an independently verified, unchanged V2 plan. Keep two boundary control
captures. A really captures every chosen original camera; B really captures
only the corresponding keys. Held output rows are references, not captures.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

from arachne_capture_hold import verify_schedule, _orbit_delta

ROOT = Path(__file__).resolve().parents[2]
POLICY = "bounded-native-hold-ab-v1"
MAX_SELECTED = 24
SCHEMA = "arachne-native-hold-ab-probe-v1"
# Experiment acceptance budgets, not production image equivalence thresholds.
BUDGET = {
    "sameCameraCompositedRGBMAE": 1.0,
    "heldRGBMAE": 2.0,
    "alphaMAE": 1.0,
    "strongRGBChangeFraction": .01,
    "alphaMaskChangeFraction": .005,
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def select(plan_bytes, sidecar_bytes):
    p = json.loads(plan_bytes)
    side = json.loads(sidecar_bytes)
    verify_schedule(plan_bytes, side)
    rows = side["rows"]
    frames = p["frames"]
    groups = {}
    for r in rows:
        groups.setdefault(r["nativeCapturePlanFrame"], []).append(r)
    selected = set()
    picked = []
    for mode in ("focus", "growth"):
        candidates = []
        for key, group in groups.items():
            if len(group) > 1 and frames[key]["mode"] == mode:
                deltas = [_orbit_delta(frames[key]["camera"], frames[r["planFrame"]]["camera"])
                          for r in group]
                candidates.append((max(deltas), len(group), -key, group))
        if candidates:
            _, _, _, group = max(candidates, key=lambda c: c[:3])
            selected.update(row["planFrame"] for row in group)
            picked.append({"mode":mode, "sourceStep":group[0]["sourceStep"],
                           "planFrames":[row["planFrame"] for row in group]})
    if not selected:
        raise ValueError("no eligible native hold group in verified plan")
    # Keep two true-camera controls. Select only independently protected
    # original chapter boundary rows, no detail/ease/reveal substitution.
    boundary = p["sourceStart"]
    control = [r["planFrame"] for r in rows
               if r["sourceStep"] == boundary and r["disposition"] == "native-capture"
               and frames[r["planFrame"]]["mode"] != "visibility-close"][:2]
    selected.update(control)
    chosen = [rows[i] for i in sorted(selected)]
    if (not control or len(chosen) > MAX_SELECTED
            or any(r["nativeCapturePlanFrame"] not in selected or
                   r["sourceStep"] != rows[r["nativeCapturePlanFrame"]]["sourceStep"]
                   for r in chosen)):
        raise ValueError("bounded subset must retain all effective camera keys")
    return {
        "policy":POLICY, "nativeProof":False, "publicReleaseEligible":False,
        "sourcePlanSha256":sha(plan_bytes), "sourceHoldSha256":sha(sidecar_bytes),
        "fullSourceStates":side["sourceStates"],"fullOutputFrames":side["outputFrames"],
        "fullPlanFrames":side["planFrames"],"selectedRows":chosen,
        "sampledGroups":picked,"controlPlanFrames":control,
        "expectedA":len(chosen),
        "expectedB":sum(r["disposition"] == "native-capture" for r in chosen),
        "expectedHeld":sum(r["disposition"] == "hold" for r in chosen),
    }


def _near_camera(actual, expected):
    if not isinstance(actual,dict) or actual.get("projection") != expected["projection"]:
        return False
    for k in ("eye","target","up"):
        vals=actual.get(k)
        if (not isinstance(vals,list) or len(vals)!=3
                or any(type(a) not in (float,int) or not math.isfinite(a)
                       or abs(a-b)>1e-6 for a,b in zip(vals,expected[k]))):
            return False
    for k in ("fov", "orthoHeight"):
        a=actual.get(k)
        if type(a) not in (float,int) or not math.isfinite(a):
            return False
        # Native perspective readback orthoHeight is derived/inactive, same
        # rule as production checkCamera; orthographic height must match.
        if k=="fov" or expected["projection"]=="orthographic":
            if abs(a-expected[k])>1e-6:
                return False
    return True


def _image(file, width, height):
    import numpy as np
    from PIL import Image
    with Image.open(file) as im:
        if im.format!="PNG" or im.mode!="RGBA" or im.size!=(width,height):
            raise ValueError("actual native PNG must be full RGBA extent")
        return np.array(im,dtype=np.uint8)


def compare_pixels(a,b):
    # Composite each raw native alpha over the exact same neutral background.
    # Hidden zero-alpha RGB does not affect what an observer would see.
    import numpy as np
    def composite(x):
        alpha=x[:,:,3:4].astype(np.float64)/255.
        return x[:,:,:3].astype(np.float64)*alpha+np.array([36,52,60])*(1-alpha)
    d=np.abs(composite(a)-composite(b))
    alpha=np.abs(a[:,:,3].astype(np.int16)-b[:,:,3].astype(np.int16))
    return {
        "compositedRGBMAE":float(d.mean()),
        "alphaMAE":float(alpha.mean()),
        "strongRGBChangeFraction":float((d.max(axis=2)>16).mean()),
        "alphaMaskChangeFraction":float(((a[:,:,3]>=128)!=(b[:,:,3]>=128)).mean()),
    }


def _triangles(glb, proof, steps):
    sys.path.insert(0,str(ROOT/"scripts"))
    from arachne_glb_bounds import verified_document
    from arachne_director_verify import _prefix_triangles
    doc,_=verified_document(glb,proof)
    return _prefix_triangles(doc,steps,len(steps))


def _finite_ms(v):
    return type(v) in (int,float) and math.isfinite(v) and v>=0


def verify_report(plan_bytes, sidecar_bytes, spec, triangles, source_hashes, directory):
    directory=Path(directory)
    selection=select(plan_bytes,sidecar_bytes)
    report=json.loads((directory/"hold-ab-report.json").read_bytes())
    p=json.loads(plan_bytes)
    if (report.get("schema")!=SCHEMA or report.get("status")!="passed"
            or report.get("publicReleaseEligible") is not False
            or report.get("complete") is not False
            or report.get("nativeProof") is not False
            or report.get("encodedFrameCount")!=0
            or report.get("holdABSelection")!=selection
            or report.get("cameraPlanSHA256")!=selection["sourcePlanSha256"]
            or report.get("source")!=source_hashes
            or report.get("range")!={"start":p["sourceStart"],"end":p["sourceStart"]+p["sourceStepCount"]-1}
            or report.get("totalSteps")!=len(spec["steps"])
            or (directory/"lesson.mp4").exists() or (directory/"frame-manifest.json").exists()):
        raise ValueError("experiment source/report binding or isolation mismatch")
    provenance=report.get("provenance",{})
    # Current official Windows package or official Linux CI runtime only.
    pins={
        ("win32","9b5084f59ce06e45e129710192a976996c4f2f61",
         "9005106c7e91d6506f4c9f87a3594907fca5bb7971872ec8ad10e15b60963b4f"),
        ("linux","33470d940a1320e71ec06b82cf1d9b911e504a4d",
         "12145fec7310932343bb18101501071d2fd2ee3d21b5321cbd77c932eb7b68cf"),
        ("linux","fefa56c33d593cef0d112ed7af4baac38e156b97",
         "4efec3282f57abc967b613489c4b1a29265c3161030920e7fa0f262362e71d61"),
    }
    runtime=provenance.get("holdABRuntime",{})
    if provenance.get("projectOpen",{}).get("opened") is not True:
        raise ValueError("missing native archive-open receipt")
    if (runtime.get("version")!="0.4.0" or runtime.get("sourceDirty") is not False
            or (runtime.get("platform"),runtime.get("sourceCommit"),runtime.get("cliSha256")) not in pins
            or (runtime["platform"]=="win32" and
                (runtime.get("archiveSha256"),runtime.get("manifestSha256"))!=(
                "a9ff0df6effb02dc69975e332644b166ce869364c379c1bd087f1a75eff395a2",
                "dec295dd2e670ed8a66b25d4c3c794be03949f6a932b4ab809494a0d75c03106"))):
        raise ValueError("experiment actual-runtime receipt does not match official pinned tuple")
    w,h=report.get("width"),report.get("height")
    if (w,h)!=(1280,720):
        raise ValueError("bounded experiment requires actual standard 720p viewport")
    names=[s["name"] for s in spec["steps"]]
    rows=selection["selectedRows"]; expected=[("A",r) for r in rows]
    expected += [("B",r) for r in rows if r["disposition"]=="native-capture"]
    records=report.get("frames",[])
    if (report.get("frameCount")!=len(expected) or len(records)!=len(expected)
            or report.get("renderedDistinctStates")!=len({r["sourceStep"] for r in rows})):
        raise ValueError("missing/extra actual native captures")
    pixels={};by_key={};files=set()
    for got,(side,r) in zip(records,expected):
        i,step=r["planFrame"],r["sourceStep"]
        key=(side,i); filename=f"frames/hold-{side.lower()}-{i:06d}.png"
        if (got.get("pass")!=side or got.get("planFrame")!=i or got.get("step")!=step
            or got.get("file")!=filename or got.get("disposition")!="native-capture"
            or got.get("visibleNames")!=names[:step] or got.get("triangles")!=triangles[step]
            or not _near_camera(got.get("actualCamera"),p["frames"][i]["camera"])
            or not _finite_ms(got.get("nativeMs")) or not _finite_ms(got.get("captureMs"))
            or got["captureMs"]>got["nativeMs"]+1e-6):
            raise ValueError("actual native capture identity/state/camera/timing mismatch")
        f=directory/filename
        if f.is_symlink() or f.parent.is_symlink() or sha(f.read_bytes())!=got.get("sha256"):
            raise ValueError("native PNG bytes/hash mismatch")
        arr=_image(f,w,h)
        if not arr[:,:,3].any():
            raise ValueError("actual native capture is empty")
        anchor=got.get("screenAnchor")
        if anchor is not None:
            if (not isinstance(anchor,list) or len(anchor)!=2
                    or not all(type(v) in (int,float) and math.isfinite(v) for v in anchor)
                    or not (0<=anchor[0]<w and 0<=anchor[1]<h)
                    or not arr[math.floor(anchor[1]),math.floor(anchor[0]),3]):
                raise ValueError("claimed native anchor not in opaque/visible image coverage")
        files.add(filename);pixels[key]=arr;by_key[key]=got
    if set(x.relative_to(directory).as_posix() for x in (directory/"frames").glob("*.png"))!=files:
        raise ValueError("unaccounted PNGs in experiment")
    native=provenance.get("native",{})
    exp_outputs=[{"planFrame":r["planFrame"],"step":r["sourceStep"],
                  "disposition":r["disposition"],"nativeCapturePlanFrame":r["nativeCapturePlanFrame"]}
                 for r in rows]
    if native.get("holdABOutputs")!=exp_outputs:
        raise ValueError("B output reference mapping mismatch")
    passes=native.get("holdABPasses",[])
    if (len(passes)!=2 or [x.get("pass") for x in passes]!=["A","B"]
            or any(x.get("warmupCaptures")!=1 or not _finite_ms(x.get("warmupMs"))
                   or not _finite_ms(x.get("wallMs")) for x in passes)):
        raise ValueError("missing measured independent A/B passes and explicit warmups")
    comparisons=[];failed=[]
    for r in rows:
        i,key=r["planFrame"],r["nativeCapturePlanFrame"]
        a,b=pixels[("A",i)],pixels[("B",key)]
        metrics=compare_pixels(a,b)
        is_hold=r["disposition"]=="hold"
        threshold=BUDGET["heldRGBMAE" if is_hold else "sameCameraCompositedRGBMAE"]
        anchors_preserved=not by_key[("A",i)].get("screenAnchor") or bool(by_key[("B",key)].get("screenAnchor"))
        ok=(metrics["compositedRGBMAE"]<=threshold and metrics["alphaMAE"]<=BUDGET["alphaMAE"]
              and metrics["strongRGBChangeFraction"]<=BUDGET["strongRGBChangeFraction"]
              and metrics["alphaMaskChangeFraction"]<=BUDGET["alphaMaskChangeFraction"]
              and anchors_preserved)
        comparisons.append({"planFrame":i,"effectiveBPlanFrame":key,"disposition":r["disposition"],
                            **metrics,"visibleAnchorPreserved":anchors_preserved,"withinBudget":ok})
        if not ok:failed.append(i)
    timing={}
    for side in ("A","B"):
        ms=[r for r in records if r["pass"]==side]
        timing[side]={"actualCaptures":len(ms),"nativeMs":sum(r["nativeMs"] for r in ms),
                      "captureMs":sum(r["captureMs"] for r in ms),
                      "passWallMs":next(x["wallMs"] for x in passes if x["pass"]==side)}
    return {"schema":"arachne-hold-ab-independent-check-v1","status":"passed" if not failed else "failed-quality-budget",
            "publicReleaseEligible":False,"nativeProof":False,"actualSourceArchiveSha256":source_hashes["archiveSha256"],
            "sourcePlanSha256":selection["sourcePlanSha256"],"selection":selection,
            "timing":timing,"budgets":BUDGET,"failedFrames":failed,"comparisons":comparisons}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    pick=sub.add_parser("select");pick.add_argument("plan",type=Path);pick.add_argument("sidecar",type=Path)
    check=sub.add_parser("verify")
    for a in ("plan","sidecar","input","archive","bundle"):
        check.add_argument(a,type=Path)
    args=parser.parse_args()
    plan,side=args.plan.read_bytes(),args.sidecar.read_bytes()
    if args.cmd=="select":
        print(json.dumps(select(plan,side),ensure_ascii=False));return
    # Recompute original full chapter plan with the unchanged production verifier.
    subprocess.run([sys.executable,str(ROOT/"scripts/arachne_director_plan.py"),
                    str(args.input/"steps.json"),str(args.plan),"--verify-existing"],check=True,stdout=sys.stderr)
    steps=(args.input/"steps.json").read_bytes();glb=(args.input/"model.glb").read_bytes();archive=args.archive.read_bytes()
    proof=json.loads((args.input/"proof.json").read_bytes());spec=json.loads(steps)
    source={"stepsSha256":sha(steps),"glbSha256":sha(glb),"archiveSha256":sha(archive),
            "v8GitBlob":"590ad52aaef95db5e66cc5150ce9d190803174a6"}
    if (proof.get("stepsSha256")!=source["stepsSha256"] or proof.get("glbSha256")!=source["glbSha256"]
            or proof.get("catalogInputs",{}).get("scene.arcd",{}).get("sha256")!=source["archiveSha256"]
            or proof.get("allOriginalNodeMappingsVerified") is not True or spec.get("glassAnnex")):
        raise ValueError("exact unchanged native archive/steps/GLB source required; material annex unsupported")
    result=verify_report(plan,side,spec,_triangles(glb,proof,spec["steps"]),source,args.bundle)
    print(json.dumps(result,ensure_ascii=False))
    if result["status"]!="passed":
        sys.exit(1)


if __name__=="__main__":
    main()
