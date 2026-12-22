"""Optional Anny 0.6.2, local-only reference probe; no course/engine integration."""
from __future__ import annotations
import argparse
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from engine.geometry_structure import face_components, surface_topology

VERSION = "0.6.2"
LABELS = ("standing", "left30", "left50", "right50")
ANGLES = ((0.,0.), (30.,-8.4), (50.,-14.), (-14.,50.))


def topology(vertices, faces):
    v, q = np.asarray(vertices,dtype=float), np.asarray(faces)
    if (v.ndim != 2 or v.shape[1] != 3 or not np.isfinite(v).all()
            or q.ndim != 2 or q.shape[1] != 4 or not len(q)
            or not np.issubdtype(q.dtype,np.integer) or q.min() < 0 or q.max() >= len(v)
            or np.any(np.diff(np.sort(q,axis=1),axis=1) == 0)):
        raise ValueError("expected a nonempty finite indexed quad mesh with valid corners")
    fs=q.tolist()
    source=surface_topology(len(v),fs)
    source.pop("genus",None)
    _, labels=face_components(fs)
    labels=np.asarray(labels)
    parts=[]
    for i in sorted(set(labels.tolist())):
        quad=q[labels==i]
        vt=np.unique(quad)
        t=np.concatenate((quad[:,[0,1,2]],quad[:,[0,2,3]]))
        a,b,c=(v[t[:,j]] for j in range(3))
        volume=float(np.einsum("ij,ij->",a,np.cross(b,c))/6.)
        row=surface_topology(len(v),quad.tolist())
        row.update(id=i,signed_volume_m3=volume,bounds_m=[v[vt].min(0).tolist(),v[vt].max(0).tolist()])
        parts.append(row)
    source["unused_vertices"]=int(len(v)-source["vertices"])
    source["components"]=sorted(parts,key=lambda p:-p["faces"])
    return source,labels


def descendants(index,parents):
    todo,selected=[index],set()
    while todo:
        i=todo.pop()
        if i in selected:
            raise ValueError("bone parent graph contains a cycle")
        selected.add(i)
        todo.extend(j for j,p in enumerate(parents) if p==i and j!=i)
    return sorted(selected)


def _tree(names,parents):
    if len(names)!=len(parents) or len(set(names))!=len(names) or not names:
        raise ValueError("invalid bone identities")
    if np.any((parents[1:]<0)|(parents[1:]>=len(names))):
        raise ValueError("invalid bone parent")
    if parents[0] not in (-1,0) or len(descendants(0,parents))!=len(names):
        raise ValueError("expected rooted connected bone hierarchy")


def anchors(names,parents,heads):
    def match(options):
        found=[names.index(n) for n in options if n in names]
        if len(found)!=1:
            raise ValueError(f"unverified bone identity {options}; available: {names}")
        return found[0]
    chains,signs=[],[]
    for side in ("L","R"):
        thigh=match(tuple(f"{n}.{side}" for n in ("thigh","upperleg","upperleg01")))
        shin=match(tuple(f"{n}.{side}" for n in ("calf","shin","lowerleg","lowerleg01")))
        foot=match((f"foot.{side}",))
        foot_children=set(descendants(foot,parents))
        toes=[i for i,n in enumerate(names) if n.endswith("."+side) and n.startswith("toe") and i in foot_children]
        if not toes or shin not in descendants(thigh,parents) or foot not in descendants(shin,parents):
            raise ValueError("missing toe witness or unverified hip/knee/ankle hierarchy")
        hipz,kneez,anklez=heads[[thigh,shin,foot],2]
        toe=heads[toes].mean(0)
        dy=float(toe[1]-heads[foot,1])
        if not (hipz-kneez>.12 and kneez-anklez>.12 and abs(dy)>.025
                and abs(dy)>abs(toe[0]-heads[foot,0])):
            raise ValueError("world axes not witnessed by hip/knee/ankle and toes")
        chains.append((thigh,shin,foot))
        signs.append(math.copysign(1.,dy))
    if signs[0]!=signs[1]:
        raise ValueError("feet disagree on forward direction")
    s=signs[0]
    canonical=np.diag([s,s,1.,1.])
    left,right=(heads[c[0],0]*s for c in chains)
    if not left<-.025 or not right>.025:
        raise ValueError("canonical X hemisphere disagrees with anatomical side labels")
    return canonical,chains


def world_poses(rest,chains,parent,angles,forward_sign):
    result=np.asarray(rest).copy()
    for chain,degrees in zip(chains,angles,strict=True):
        hip,knee,_=chain
        t=math.radians(forward_sign*degrees)
        R=np.array([[1,0,0],[0,math.cos(t),-math.sin(t)],[0,math.sin(t),math.cos(t)]])
        h=rest[hip,:3,3]
        C=np.eye(4); C[:3,:3]=R; C[:3,3]=h-R@h
        idx=descendants(hip,parent)
        result[idx]=C@rest[idx]
        dy=float((result[knee,1,3]-rest[knee,1,3])*forward_sign)
        if (abs(degrees)>1e-6 and dy*degrees<=0.) or np.linalg.norm(result[hip,:3,3]-h)>2e-6:
            raise ValueError("requested hip rotation did not yield expected knee direction/pivot")
    return result


def run(out):
    import anny
    import torch
    from probe_anny import NEUTRAL, VARIANTS
    if importlib.metadata.version("anny")!=VERSION:
        raise ValueError(f"this audit is locked to Anny {VERSION}")
    if out.exists():
        raise ValueError("output directory must be new")
    torch.set_num_threads(1)
    model=anny.Anny(local_changes="default",facial_actions="all",topology="anny-quads",
                    rig="anny",skinning_method="lbs").to(dtype=torch.float32)
    def as_np(x):
        return x.detach().cpu().numpy()
    faces=as_np(model.faces).astype("<i4")
    names=list(model.bone_labels)
    parent=np.asarray(model.bone_parents,dtype="<i4")
    _tree(names,parent)
    weights=as_np(model.vertex_bone_weights).astype("<f4")
    skin_ids=as_np(model.vertex_bone_indices).astype("<i4")
    active=weights>0
    if (weights.shape!=skin_ids.shape or weights.shape[0]!=13718
            or not np.isfinite(weights).all() or np.any(weights<0)
            or np.any((skin_ids[active]<0)|(skin_ids[active]>=len(names)))
            or np.max(np.abs(weights.sum(1)-1))>1e-5):
        raise ValueError("upstream skin weights malformed or not normalized")
    arrays=dict(faces=faces,vertex_ids=np.arange(len(weights),dtype="<i4"),
                bone_labels=np.asarray(names),bone_parents=parent,vertex_bone_weights=weights,
                vertex_bone_indices=skin_ids,pose_labels=np.asarray(LABELS))
    report={"schema":1,"anny":VERSION,"torch":torch.__version__,"topology":"anny-quads",
            "rig":"anny","skinning":"lbs","pose_parameterization":"world","pose_angles_deg":dict(zip(LABELS,ANGLES)),
            "axis":"+Y anterior, +Z up, left limb -X; no translation, no scale",
            "license":"Generated local only; Anny code Apache-2.0, MPFB2 source assets CC0; no new redistribution approval",
            "variants":{}}
    first=None
    with torch.inference_mode():
        for key,phenotype in [("neutral",dict(NEUTRAL)),("weight_med",dict(NEUTRAL,**VARIANTS["weight_med"][0]))]:
            identity=torch.eye(4).expand(1,len(names),4,4).clone()
            init=model(pose_parameters=identity,phenotype_kwargs=phenotype)
            rest=as_np(init["rest_bone_poses"])[0]
            heads=as_np(init["rest_bone_heads"])[0]
            v=as_np(init["rest_vertices"])[0]
            if rest.shape!=(len(names),4,4) or v.shape!=(len(weights),3) or not np.allclose(rest[:,:3,3],heads,atol=2e-6):
                raise ValueError("upstream rest transforms disagree with rest heads")
            canonical,chains=anchors(names,parent,heads)
            if first is None:
                first=canonical
            elif not np.array_equal(first,canonical):
                raise ValueError("body shape changed source coordinate semantics")
            posed=np.stack([world_poses(rest,chains,parent,a,canonical[1,1]) for a in ANGLES])
            out_data=model(pose_parameters=torch.from_numpy(posed),phenotype_kwargs=phenotype,
                           pose_parameterization="world")
            actual=as_np(out_data["bone_poses"]); vp=as_np(out_data["vertices"])
            if (actual.shape!=posed.shape or not np.allclose(actual,posed,atol=1e-6)
                    or vp.shape!=(len(LABELS),*v.shape) or not np.isfinite(vp).all()
                    or not np.allclose(vp[0],v,atol=3e-6)):
                raise ValueError("Anny world-pose oracle did not match construction")
            can3=canonical[:3,:3]
            rv=(v@can3.T).astype("<f4")
            topo,parts=topology(rv,faces)
            if (len(rv)!=13718 or faces.shape!=(13710,4) or len(names)!=104
                    or not topo["closed"] or not topo["orientation_consistent"] or topo["unused_vertices"]):
                raise ValueError("frozen Anny source topology differs from probe")
            if "face_component_ids" not in arrays:
                arrays["face_component_ids"]=parts.astype("<i4")
            elif not np.array_equal(parts,arrays["face_component_ids"]):
                raise ValueError("body shape changed component identity")
            arrays.update({f"{key}_rest_vertices":rv,
                 f"{key}_rest_bone_heads":(heads@can3.T).astype("<f4"),
                 f"{key}_rest_bone_poses":(canonical@rest).astype("<f4"),
                 f"{key}_pose_vertices":(vp@can3.T).astype("<f4"),
                 f"{key}_pose_bone_poses":(canonical@actual).astype("<f4")})
            report["variants"][key]={"phenotype":phenotype,"topology":topo,
                 "leg_chain_names":[[names[i] for i in chain] for chain in chains],
                 "hip_rest_heads_canonical_m":[(can3@heads[chain[0]]).tolist() for chain in chains],
                 "source_knee_y_deltas_m":(actual[:,[c[1] for c in chains],1,3]-rest[[c[1] for c in chains],1,3]).tolist()}
    arrays["source_to_canonical"]=first
    report["face_order_sha256"]=hashlib.sha256(faces.tobytes()).hexdigest()
    out.mkdir(parents=True,exist_ok=False)
    path=out/"anny_reference.npz"
    np.savez_compressed(path,**arrays)
    report["reference_sha256"]=hashlib.sha256(path.read_bytes()).hexdigest()
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(f"Anny reference: {path}",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    run(p.parse_args().out.resolve())
