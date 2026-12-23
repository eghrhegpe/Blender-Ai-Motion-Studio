"""Inspect upstream MPFB/Anny source target basis without importing PyTorch.

This is raw source shape data, including helper vertices, not final posed
Anny skin or a demonstration of native bone/measurement independence.
"""
import argparse,ast,gzip,hashlib,json,subprocess
from pathlib import Path
import numpy as np

LABELS={"waist":("torso","measure-waist-circ"),"shoulder":("torso","measure-shoulder-dist"),
        "upperarm":("arms","measure-upperarm-length"),"forearm":("arms","measure-lowerarm-length")}

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    source=a.source/"src/anny";assets=source/"data/mpfb2"
    obj=assets/"3dobjs/base.obj"
    v=np.array([[float(x) for x in line.split()[1:4]] for line in obj.read_text().splitlines() if line.startswith("v ")])
    py=source/"anthropometry.py"
    ids=next(ast.literal_eval(n.value) for n in ast.parse(py.read_text()).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="BASE_MESH_WAIST_VERTICES" for t in n.targets))
    d={}; hashes={str(obj.relative_to(a.source)):sha(obj),str(py.relative_to(a.source)):sha(py)}
    for label,(region,name) in LABELS.items():
        d[label]={}
        for sign in ("incr","decr"):
            file=assets/f"targets/{region}/{name}-{sign}.target.gz"
            raw=np.loadtxt(gzip.open(file,"rt"));idx=raw[:,0].astype(int)
            assert np.array_equal(idx,raw[:,0]) and len(np.unique(idx))==len(idx) and idx.min()>=0 and idx.max()<len(v)
            diff=np.zeros_like(v);diff[idx]=raw[:,1:4];d[label][sign]=diff
            hashes[str(file.relative_to(a.source))]=sha(file)
    report={"source_commit":subprocess.check_output(["git","-C",str(a.source),"rev-parse","HEAD"],text=True).strip(),
        "asset_hashes":hashes,"raw_vertex_count":len(v),"waist_path_count":len(ids),"scope":"raw base and authored displacements including helpers; not full Anny inference"}
    report["targets"]={k:{"positive_nonzero_vertices":int(np.count_nonzero(np.linalg.norm(x["incr"],axis=1)>0)),
        "negative_nonzero_vertices":int(np.count_nonzero(np.linalg.norm(x["decr"],axis=1)>0)),
        "opposite_residual_fraction":float(np.linalg.norm(x["incr"]+x["decr"])/max(np.linalg.norm(x["incr"]),np.linalg.norm(x["decr"])))} for k,x in d.items()}
    report["positive_pairs"]={}
    for i,k in enumerate(d):
        for l in list(d)[i+1:]:
            x,y=d[k]["incr"],d[l]["incr"]
            report["positive_pairs"][k+"_"+l]={"common_vertices":int(np.count_nonzero((np.linalg.norm(x,axis=1)>0)&(np.linalg.norm(y,axis=1)>0))),
              "cosine":float(np.sum(x*y)/(np.linalg.norm(x)*np.linalg.norm(y)))}
    profile={}
    for n in (-1,-.5,0,.5,1):
        q=(v+abs(n)*d["waist"]["incr" if n>=0 else "decr"])[ids]
        # Upstream raw MakeHuman coordinates in decimetres.
        profile[str(n)]=float(10*np.linalg.norm(q-np.roll(q,1,axis=0),axis=1).sum())
    report["raw_waist_cm"]=profile
    a.out.write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=="__main__":main()
