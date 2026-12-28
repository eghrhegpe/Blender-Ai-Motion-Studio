"""Proof-only capture sampling experiment for a verified V2 chapter plan.

The original camera plan and all source/output frames remain intact. A hold
explicitly refers to the earlier *actual capture* of the same source state
and the same held camera. No native frames or GUI evidence are synthesized.
This is a sidecar, not a replacement camera plan or release proof. Consumers capture every keyframe and independently verify its camera/readback;
held output frames must not be counted as native observations.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

POLICY = "verified-v2-orbit-hold-experiment-v1"
MAX_HOLD_SECONDS = 0.5
MAX_ANGLE_DEGREES = 0.05
# Only the neutral full-chapter orbit of an otherwise unclassified operation
# or an already verified repeated step may hold. All special teaching,
# boundary, layout/detail, visibility-close and unknown modes capture as-is.
ELIGIBLE = {
    ("focus", True, "unclassified operation: preserve"),
    ("growth", False, "verified repeated parameter pattern"),
}


def _vector(value):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("invalid camera vector")
    if not all(type(v) in (int, float) and math.isfinite(v) for v in value):
        raise ValueError("nonfinite camera vector")
    return tuple(value)


def _camera(c):
    if not isinstance(c, dict) or set(c) != {
        "projection", "eye", "target", "up", "fov", "orthoHeight"
    }:
        # A newly added optic is not silently omitted from identity.
        raise ValueError("unknown or incomplete camera fields")
    eye, target, up = (_vector(c[k]) for k in ("eye", "target", "up"))
    if c["projection"] not in ("perspective", "orthographic"):
        raise ValueError("unknown projection")
    if any(type(c[k]) not in (int, float) or not math.isfinite(c[k])
           for k in ("fov", "orthoHeight")):
        raise ValueError("invalid camera optics")
    if not 5 < c["fov"] < 120 or not c["orthoHeight"] > 0:
        raise ValueError("invalid camera optics")
    direction = tuple(x-y for x, y in zip(eye, target))
    radius = math.hypot(*direction)
    if not radius > 1e-6 or not math.hypot(*up) > 1e-6:
        raise ValueError("degenerate camera")
    return eye, target, up, direction, radius


def _orbit_delta(a, b):
    """Return angular change for a stationary-target, fixed optics Y-up orbit.

    Refuse pans, zooms, pitch changes and changed projection rather than assume
    that a small yaw is enough to prove equivalent framing. This deliberately
    changes the *planned camera* of a held frame, not the underlying geometry.
    """
    ae, at, au, av, ar = _camera(a)
    be, bt, bu, bv, br = _camera(b)
    if (
        a["projection"] != "perspective" or b["projection"] != "perspective"
        or at != bt or au != bu or au != (0, 1, 0)
        or a["fov"] != b["fov"] or a["orthoHeight"] != b["orthoHeight"]
        or abs(ar-br) > max(ar, br)*1e-10
        or abs(ae[1]-be[1]) > max(ar, br)*1e-10
    ):
        return None
    # atan2 avoids precision loss for the tiny camera increments under study.
    ax, ay, az = (x/ar for x in av)
    bx, by, bz = (x/br for x in bv)
    cross = (ay*bz-az*by, az*bx-ax*bz, ax*by-ay*bx)
    return math.degrees(math.atan2(math.hypot(*cross), ax*bx+ay*by+az*bz))


def make_schedule(plan_bytes: bytes, *, protect_steps=()):
    """Derive deterministic references without modifying any original plan row."""
    if not isinstance(protect_steps, (list, tuple)):
        raise ValueError("protect_steps must be a list or tuple")
    p = json.loads(plan_bytes)
    group = p.get("sourceGroup", {})
    fps = p.get("fps")
    if (p.get("semanticPolicy") not in ("verified-chapter-semantic-v2","verified-chapter-semantic-v3")
            or group.get("kind") != "verified-native-chapter-span"
            or type(fps) is not int or fps < 1 or fps > 24 or 24 % fps):
        raise ValueError("only a verified V2 native chapter plan is eligible")
    start, count = p.get("sourceStart"), p.get("sourceStepCount")
    if type(start) is not int or start < 1 or type(count) is not int or count < 1:
        raise ValueError("invalid source span")
    end = start + count - 1
    if (group.get("start"), group.get("end"), p.get("prebuiltContextCount")) != (start,end,start-1):
        raise ValueError("source span mismatch")
    special = {start,end}
    special.update(protect_steps)
    special.update(group.get("repSteps", []))
    if group.get("layout"):
        special.update(group["layout"].get("repSteps", []))
    for layout in group.get("layoutGroups", []):
        special.update(layout.get("layout", {}).get("repSteps", []))
    close = p.get("visibilityClose", {})
    if close:
        special.update(close.get("steps", []))
        special.update(close.get("groupSteps", []))
    if any(type(s) is not int or not start <= s <= end for s in special):
        raise ValueError("protected step outside source span")
    frames = p.get("frames")
    if not isinstance(frames, list) or not frames:
        raise ValueError("missing frames")
    by_step = {}
    prior = start - 1
    for i, r in enumerate(frames):
        s = r.get("sourceStep")
        if (r.get("frame") != i or type(s) is not int or s < start or s > end
                or not prior <= s <= prior+1
                or i == 0 and s != start
                or type(r.get("representative")) is not bool
                or not isinstance(r.get("mode"), str) or not isinstance(r.get("why"), str)):
            raise ValueError("source frame order/metadata mismatch")
        _camera(r.get("camera"))
        by_step.setdefault(s, []).append(r)
        prior = s
    if prior != end or len(by_step) != count:
        raise ValueError("missing source states")
    repeat = group.get("repeatedSteps", [])
    if (not isinstance(repeat, list) or any(type(s) is not int or not start <= s <= end for s in repeat)
            or len(set(repeat)) != len(repeat)):
        raise ValueError("invalid repeat evidence")
    repeat = set(repeat)
    max_frames = max(1, math.floor(fps * MAX_HOLD_SECONDS))
    rows = []
    stats = Counter()
    maximum_angle = 0.0
    for step, step_rows in by_step.items():
        # If any part of a state is a special/unknown shot, do not sample any
        # of it. Never copy a native capture across a state boundary.
        neutral = step not in special and all(
            (r["mode"], r["representative"], r["why"]) in ELIGIBLE
            and ((r["mode"] == "growth") == (step in repeat))
            for r in step_rows
        )
        key = None
        for r in step_rows:
            i = r["frame"]
            angle = None if key is None else _orbit_delta(key["camera"], r["camera"])
            hold = (
                neutral and key is not None and i-key["frame"] < max_frames
                and angle is not None and angle <= MAX_ANGLE_DEGREES
            )
            if not hold:
                key = r
            else:
                maximum_angle = max(maximum_angle, angle)
            disposition = "hold" if hold else "native-capture"
            stats[disposition] += 1
            rows.append({
                "planFrame":i, "sourceStep":step,
                "startEncodedFrame":i*24//fps,"endEncodedFrame":(i+1)*24//fps,
                "disposition":disposition, "nativeCapturePlanFrame":key["frame"],
                # The effective camera is exactly the keyframe camera. A
                # future runtime must use that actual captured result.
                "cameraPlanFrame":key["frame"],
            })
    return {
        "schema":"arachne-director-hold-sidecar-v1", "policy":POLICY,
        "publicReleaseEligible":False, "nativeProof":False,
        "sourcePlanSha256":hashlib.sha256(plan_bytes).hexdigest(),
        "sourceRange":{"start":start,"end":end}, "sourceStates":count,
        "fps":fps, "outputFps":24, "outputFrames":len(frames)*24//fps,
        "planFrames":len(frames), "plannedNativeCaptures":stats["native-capture"],
        "heldPlanFrames":stats["hold"], "maxHoldSeconds":MAX_HOLD_SECONDS,
        "maxOrbitDeltaDegrees":MAX_ANGLE_DEGREES,
        "observedPlanMaxOrbitDeltaDegrees":maximum_angle,
        "protectedSteps":sorted(special),
        "rows":rows,
    }


def verify_schedule(plan_bytes, sidecar, *, protect_steps=()):
    """Recompute from independent, already-verified source bytes; no self-issued claim."""
    if sidecar != make_schedule(plan_bytes, protect_steps=protect_steps):
        raise ValueError("hold schedule differs from source/ policy")
    return True



def verify_runtime_receipt(runtime):
    """Independently match the clean official sampling runtime tuple."""
    # Current official Windows package or official Linux CI runtime only.
    pins={
        ("win32","9b5084f59ce06e45e129710192a976996c4f2f61",
         "9005106c7e91d6506f4c9f87a3594907fca5bb7971872ec8ad10e15b60963b4f"),
        ("linux","33470d940a1320e71ec06b82cf1d9b911e504a4d",
         "12145fec7310932343bb18101501071d2fd2ee3d21b5321cbd77c932eb7b68cf"),
        ("linux","fefa56c33d593cef0d112ed7af4baac38e156b97",
         "4efec3282f57abc967b613489c4b1a29265c3161030920e7fa0f262362e71d61"),
    }
    if (runtime.get("version")!="0.4.0" or runtime.get("sourceDirty") is not False
            or (runtime.get("platform"),runtime.get("sourceCommit"),runtime.get("cliSha256")) not in pins
            or (runtime["platform"]=="win32" and
                (runtime.get("archiveSha256"),runtime.get("manifestSha256"))!=(
                "a9ff0df6effb02dc69975e332644b166ce869364c379c1bd087f1a75eff395a2",
                "dec295dd2e670ed8a66b25d4c3c794be03949f6a932b4ab809494a0d75c03106"))):
        raise ValueError("capture sampling actual-runtime receipt does not match official pinned tuple")
    return True

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan",type=Path)
    parser.add_argument("sidecar",type=Path)
    parser.add_argument("--protect-step",type=int,action="append",default=[])
    parser.add_argument("--verify-existing",action="store_true")
    args=parser.parse_args()
    source=args.plan.read_bytes()
    if args.verify_existing:
        verify_schedule(source,json.loads(args.sidecar.read_bytes()),protect_steps=args.protect_step)
        result=json.loads(args.sidecar.read_bytes())
    else:
        result=make_schedule(source,protect_steps=args.protect_step)
        # Never overwrite the source plan or a prior experiment.
        with args.sidecar.open("x",encoding="utf8") as f:
            json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!="rows"},ensure_ascii=False))


if __name__=="__main__":
    main()
