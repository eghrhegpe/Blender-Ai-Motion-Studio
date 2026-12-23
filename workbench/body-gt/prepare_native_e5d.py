"""Generate local E5-D inputs, with frozen Anny receipt and offline skinning oracles."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

import e5d_pose_optimized as d
import e5_independent_sock as e5
from e4_rest_binding import descendants


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(reference, out, leg_delta=d.DELTA):
    digest = sha(reference)
    if json.loads(reference.with_name("report.json").read_text())["reference_sha256"] != digest:
        raise ValueError("source receipt mismatch")
    out.mkdir(parents=True, exist_ok=False)
    with np.load(reference, allow_pickle=False) as src:
        names = src["bone_labels"].tolist()
        parents = src["bone_parents"].tolist()
        v = src["neutral_rest_vertices"].astype(float)
        rest = src["neutral_rest_bone_poses"].astype(float)
        heads = src["neutral_rest_bone_heads"]
        slots = src["vertex_bone_weights"]
        idx = src["vertex_bone_indices"]
        faces = src["faces"]
        tris = e5.tris_of(faces)
        leg_roots = [names.index("upperleg01."+side) for side in "RL"]
        leg = sorted(set(leg_roots).union(*(descendants(i, parents) for i in leg_roots)))
        z_c = heads[names.index("upperleg02.R"), 2]
        m = v[:, 2] < z_c
        v[m, 2] = z_c + (v[m, 2]-z_c)*(1+leg_delta)
        for i in leg:
            if rest[i, 2, 3] < z_c:
                rest[i, 2, 3] = z_c + (rest[i, 2, 3]-z_c)*(1+leg_delta)
        # E5.section_loop selects negative X. Frozen canonical X may be the
        # opposite of raw Anny X; infer side from the bind positions.
        side = min("RL", key=lambda s:rest[names.index("upperleg01."+s),0,3])
        other = "L" if side == "R" else "R"
        knee, ankle = (rest[names.index(name+"."+side), 2, 3] for name in ("lowerleg01","foot"))
        assigned = [(bone.rsplit(".",1)[0]+"."+side,axis,deg) for bone,axis,deg in d.ROTS]
        wrong = [(bone.rsplit(".",1)[0]+"."+other,axis,deg) for bone,axis,deg in d.ROTS]
        W = np.zeros((len(v), len(names)))
        row = np.broadcast_to(np.arange(len(v))[:,None], slots.shape)
        valid = (slots > 0) & (idx >= 0)
        np.add.at(W, (row[valid], idx[valid]), slots[valid])
        W /= W.sum(axis=1, keepdims=True)
        poses = np.asarray([rest,
            e5.chain_pose(rest,names,parents,[(b,a,x*.5) for b,a,x in assigned]),
            e5.chain_pose(rest,names,parents,assigned),
            e5.chain_pose(rest,names,parents,wrong)])
        body_eval = np.asarray([e5.lbs_dense(v,rest,target,W) for target in poses])
        report = {}
        for tag, lo, hi, nr, ns in (
                ("sock", ankle+.02, knee+d.OVER_KNEE_M, 56, 80),
                ("boot_shaft", ankle+.015, knee-.03, 44, 64)):
            verts, quads, _, _, info = d.build_tube(v,tris,lo,hi,4.,nr=nr,ns=ns)
            w0 = e5.transfer_weights(verts,v,W,rest,names,parents,set(leg),"surface_interp")
            weight = d.smooth_weights(w0,quads,4)
            if not info["watertight"] or not np.allclose(weight.sum(1),1.):
                raise ValueError("invalid closed E5-D tube or unnormalized weights")
            dq = np.asarray([d.dqs(verts,rest,target,weight) for target in poses])
            max_move = np.linalg.norm(dq-verts,axis=-1).max(axis=1)
            if max_move[2] < .05 or max_move[3] > 1e-6:
                raise ValueError(f"{tag}: same-/opposite-side motion controls failed: {max_move}")
            info["offline_dqs_max_motion_mm"] = (1000*max_move).tolist()
            np.savez_compressed(out/f"{tag}.npz", verts=verts, quads=quads, weights=weight,
                dqs=dq,
                lbs=np.asarray([e5.lbs_dense(verts,rest,target,weight) for target in poses]))
            report[tag] = info
            print(tag, info["vertices"], info["achieved_static_min_clearance_mm"], flush=True)
        np.savez_compressed(out/"body.npz", neutral_rest_vertices=v, neutral_rest_bone_poses=rest,
                            faces=faces, bone_labels=src["bone_labels"], bone_parents=src["bone_parents"],
                            vertex_bone_weights=slots, vertex_bone_indices=idx, poses=poses, body_eval=body_eval)
    if sha(reference) != digest:
        raise ValueError("source changed during preparation")
    (out/"report.json").write_text(json.dumps({"reference_sha256":digest,
        "files_sha256":{n:sha(out/n) for n in ("body.npz","sock.npz","boot_shaft.npz")},
        "assets":report,"leg_delta":leg_delta,"tube_bone_side":side,"opposite_side":other}, indent=2, allow_nan=False)+"\n")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference", required=True, type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--leg-delta",type=float,choices=(0.,d.DELTA),default=d.DELTA)
    args=p.parse_args()
    prepare(args.reference.resolve(strict=True),args.out.resolve(),args.leg_delta)


if __name__ == "__main__":
    main()
