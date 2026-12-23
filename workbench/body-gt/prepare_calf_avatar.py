"""Prepare local rest-space calf-slider endpoints using existing E4 primitives."""
import argparse
import json
from pathlib import Path
import numpy as np
import hashlib

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
import e4_direct_controls as controls
from e4_sock_experiment import derive_sock, chain
from e4_rest_binding import lbs


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    ref=a.reference.resolve(strict=True); receipt=json.loads((ref.parent/"report.json").read_text())
    if receipt["reference_sha256"]!=sha(ref):
        raise ValueError("reference receipt mismatch")
    a.out.mkdir(parents=True,exist_ok=False)
    with np.load(ref,allow_pickle=False) as d:
        names=d["bone_labels"].tolist(); parents=d["bone_parents"].tolist()
        rest=d["neutral_rest_bone_poses"]; heads=d["neutral_rest_bone_heads"]
        v=d["neutral_rest_vertices"].astype(float); quads=d["faces"]
        w=d["vertex_bone_weights"]; ids=d["vertex_bone_indices"]
        knee,ankle=[heads[names.index(n),2] for n in ("lowerleg01.R","foot.R")]
        # Rest-space landmarks; E4 defaults describe identity-pose space.
        controls.Z_KNEE,controls.Z_ANKLE=float(knee),float(ankle)
        axes={}
        mid=(knee+ankle)/2
        for side,mask in (("R",v[:,0]>.02),("L",v[:,0]<-.02)):
            points=v[mask & (abs(v[:,2]-mid)<.05)]
            if not len(points):
                raise ValueError("calf axis unavailable")
            axes[side]=points[:,:2].mean(axis=0)
        levels=np.array([0.,.5,1.])
        bodies=np.asarray([controls.deform_calf_girth(v,.08*x,axes) for x in levels])
        socks=[derive_sock(body,quads,ankle+.02,knee-.03,names,w,ids) for body in bodies]
        for s in socks[1:]:
            if not np.array_equal(s["source_index"],socks[0]["source_index"]) or not np.array_equal(s["quads"],socks[0]["quads"]):
                raise ValueError("patch identity changed")
        s=socks[0]
        sock=np.asarray([x["vertices"] for x in socks])
        posed=chain(rest,names,parents,[("upperleg01.R","x",30.),("lowerleg01.R","x",40.),("foot.R","x",20.)])
        poses=np.asarray([rest,posed])
        body_expected=np.asarray([[lbs(b,rest,t,w,ids) for t in poses] for b in bodies])
        # Native endpoint shape-key interpolation; compare it against actual
        # independently refitted middle garment, without claiming exact normals.
        interpolated=np.asarray([sock[0],(sock[0]+sock[-1])/2,sock[-1]])
        sock_expected=np.asarray([[lbs(b,rest,t,s["weights"],s["indices"]) for t in poses] for b in interpolated])
        fitted_expected=np.asarray([[lbs(b,rest,t,s["weights"],s["indices"]) for t in poses] for b in sock])
        stale_expected=np.asarray([lbs(sock[0],rest,t,s["weights"],s["indices"]) for t in poses])
        if sha(ref)!=receipt["reference_sha256"]:
            raise ValueError("reference changed")
        np.savez_compressed(a.out/"calf-avatar.npz",levels=levels,bodies=bodies,socks=sock,
                            sock_faces=s["quads"],sock_weights=s["weights"],sock_indices=s["indices"],
                            source_index=s["source_index"],poses=poses,body_expected=body_expected,
                            sock_expected=sock_expected,fitted_expected=fitted_expected,stale_expected=stale_expected)
    (a.out/"report.json").write_text(json.dumps({"reference_sha256":sha(ref),
        "slider_data_sha256":sha(a.out/"calf-avatar.npz"),"scope":"E4 rest calf +8%, E4 offset sock patch; no bone rest edit, not E5 independent sock"},indent=2)+"\n")


if __name__=="__main__":
    main()
