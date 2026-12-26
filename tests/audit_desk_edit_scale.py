"""Independent oracle for actual desk's nine edit-mode scale endpoints.

Not a GUI input receipt. Compares selected world-space vertices against the
Blender median-point transform, and every non-target object's complete exported
mesh/transform and alias partition. This frozen desk happens to have initially
centred selection sets; it cannot prove arbitrary non-centred pivot behavior.
"""
from __future__ import annotations
import argparse, hashlib, json, math
from pathlib import Path
import numpy as np
EDIT_S=(3,4,5,14,15,16,39,40,41)
def need(ok,msg):
    if not ok:raise AssertionError(msg)
def close(a,b,msg,tol=5e-6):
    need(np.shape(a)==np.shape(b) and np.allclose(a,b,rtol=0,atol=tol),msg)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def rotation(r):
    x,y,z=r;c=math.cos;s=math.sin
    return np.array([[c(z),-s(z),0],[s(z),c(z),0],[0,0,1]])@np.array([[c(y),0,s(y)],[0,1,0],[-s(y),0,c(y)]])@np.array([[1,0,0],[0,c(x),-s(x)],[0,s(x),c(x)]])
def world(pool,row):
    data=np.asarray(pool[row[0]],dtype=float);need(data.ndim==2 and data.shape[1]>=7 and np.isfinite(data).all(),'invalid actual face corners')
    return (data[:,:3]*row[3])@rotation(row[2]).T+row[1]
def compare_sets(a,b,msg,tol=5e-6):
    # Both directions; a triangle corner soup repeats actual edit vertices.
    a=np.unique(np.asarray(a),axis=0);b=np.unique(np.asarray(b),axis=0)
    need(len(a)>0 and len(b)>0,msg+' empty vertices')
    d=np.linalg.norm(a[:,None,:]-b[None,:,:],axis=2)
    need(max(d.min(0).max(),d.min(1).max())<=tol,msg)
def names(s):
    n={o[4]:o for o in s};need(len(n)==len(s),'duplicate snapshot object identity')
    return n
def aliases(s):
    # Mesh keys can churn, but equivalence of existing object names cannot.
    d={}
    for row in s:d.setdefault(row[0],set()).add(row[4])
    return {name:frozenset(group) for group in d.values() for name in group}
def topology(t):
    need(t is not None,'edit topology unavailable');v=np.asarray(t['v']);e=np.asarray(t['e']);f=t['f'];sel=t['sel']
    need(v.ndim==2 and v.shape[1]==3 and np.isfinite(v).all(),'invalid edit vertices')
    need(e.ndim==2 and e.shape[1]==2 and ((e>=0)&(e<len(v))).all(),'invalid edges')
    need(all(len(x)>=3 and all(0<=i<len(v) for i in x) for x in f),'invalid faces')
    need(len(sel)==3 and all(len(set(x))==len(x) and all(0<=i<n for i in x) for x,n in zip(sel,[len(v),len(e),len(f)])),'invalid selection')
    return v,e,f,sel
def audit(course,mesh,topology_rows):
    steps=[x for ch in course['chapters'] for x in ch['steps']];pool,snaps=mesh
    need(len(steps)==57 and len(snaps)==58 and len(topology_rows)==57,'actual desk cardinality')
    active=None;reports=[];other_comparisons=0
    for i in EDIT_S:
        step=steps[i-1];op,ax,ratio=step['cmd'].split();need(op=='S' and ax in 'XYZ' and len(ax)==1,'not an edit-S source step')
        factor=float(ratio);need(factor>0 and math.isfinite(factor),'invalid scale factor')
        old,new=snaps[i-1],snaps[i];B,A=names(old),names(new);b,a=old[-1],new[-1];active=a[4]
        need(b[4]==active and set(B)==set(A),'active target identity changed')
        need(aliases(old)==aliases(new),'existing alias partition changed')
        # Existing target not a shared mesh for these edit-S steps; otherwise
        # edit-mode mesh changes would propagate to linked participants and
        # cannot honestly be checked as unchanged bystanders.
        need(aliases(old)[active]==frozenset([active]),'edit target shared mesh outside this fixture scope')
        for n in B:
            if n==active:continue
            for k in (1,2,3):close(B[n][k],A[n][k],f'step{i} spectator {n} transform',tol=1e-8)
            close(pool[B[n][0]],pool[A[n][0]],f'step{i} spectator {n} local corners',tol=1e-8)
            close(world(pool,B[n]),world(pool,A[n]),f'step{i} spectator {n} world corners',tol=1e-8)
            other_comparisons+=1
        for k in (1,2,3):close(b[k],a[k],f'step{i} edit S object transform changed')
        t0,t1=topology_rows[i-2],topology_rows[i-1]
        v0,e0,f0,s0=topology(t0);v1,e1,f1,s1=topology(t1)
        need(t0['mode']==t1['mode'] and np.array_equal(e0,e1) and f0==f1 and s0==s1 and len(v0)==len(v1),'edit S topology/selection changed')
        ids=s0[0];need(ids,'empty selected vertex set')
        # Blender MEDIAN_POINT uses arithmetic mean of selected vertices.
        pivot=v0[ids].mean(0);k='XYZ'.index(ax);f=np.ones(3);f[k]=factor
        expected=v0.copy();expected[ids]=pivot+(v0[ids]-pivot)*f
        close(v1,expected,f'step{i} actual selected-vertex median scale')
        untouched=sorted(set(range(len(v0)))-set(ids))
        if untouched:close(v1[untouched],v0[untouched],f'step{i} unselected vertices moved')
        compare_sets(world(pool,b),v0,f'step{i} pre-edit topology/mesh mismatch')
        compare_sets(world(pool,a),v1,f'step{i} post-edit topology/mesh mismatch')
        observed=np.ptp(v1[ids],axis=0);want=np.ptp(expected[ids],axis=0)
        close(observed,want,f'step{i} selected span')
        reports.append({'step':i,'activeName':active,'axis':ax,'factor':factor,'selectedVertices':len(ids),'unselectedVertices':len(untouched),'pivotWorldM':pivot.tolist(),'selectedSpanM':observed.tolist(),'targetExtentM':np.ptp(v1,axis=0).tolist(),'maxCoordinateErrorM':float(np.abs(v1-expected).max()),'unchangedBystanders':sorted(set(B)-{active})})
    return {'stepCount':len(reports),'steps':reports,'unchangedSpectatorComparisons':other_comparisons,'scope':'actual Blender export only; centred median/axis-specific selection fixture; no GUI claims'}
def main():
    p=argparse.ArgumentParser();p.add_argument('course',type=Path);p.add_argument('export',type=Path);a=p.parse_args()
    r=audit(json.loads(a.course.read_bytes()),json.loads((a.export/'mesh.json').read_bytes()),json.loads((a.export/'topology.json').read_bytes()));r['source']={k:sha(v) for k,v in {'course':a.course,'mesh':a.export/'mesh.json','topology':a.export/'topology.json'}.items()};print(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
