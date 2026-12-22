"""Generate native cloth cage trajectories on matched static and left/right poses."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import drape_cloth


def coordinates():
    return np.array([v.co[:] for v in bpy.context.scene.objects["Skirt_Main"].data.vertices], dtype="<f4")


def generate(source):
    trajectories = {}
    for name, motion in (("moving", "left"), ("standing", "standing"), ("moving_right", "right")):
        bpy.ops.wm.open_mainfile(filepath=str(source))
        baseline = coordinates()
        if name == "moving":
            trajectories["baseline"] = baseline
        elif not np.array_equal(trajectories["baseline"], baseline):
            raise RuntimeError("teacher input changed")
        setup = drape_cloth.install(collision=True, motion=motion)
        frames = []
        poses = []
        for f in range(1, drape_cloth.FRAME_END + 1):
            poses.append(drape_cloth.advance(f))
            frames.append(coordinates())
        trajectories[name] = np.stack(frames)
        trajectories[name+"_poses"] = np.array(poses, dtype="<f4")
    return trajectories


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fit", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    source = args.fit.resolve(strict=True)
    out = args.out.resolve()
    if out.exists() or out.suffix != ".npz":
        parser.error("provide a new .npz teacher path")
    sha = hashlib.sha256(source.read_bytes()).hexdigest()
    data = generate(source)
    data["fit_sha256"] = np.array(sha)
    data["blender"] = np.array(bpy.app.version_string)
    if hashlib.sha256(source.read_bytes()).hexdigest() != sha:
        raise RuntimeError("teacher input changed")
    np.savez_compressed(out, **data)
    print(json.dumps({"fit_sha256":sha,"blender":bpy.app.version_string,
        "trajectory_sha256": {k: hashlib.sha256(data[k].tobytes()).hexdigest()
                              for k in ("moving","standing","moving_right")}}, indent=2))


if __name__ == "__main__":
    main()
