"""Pure-NumPy triangle intersection helpers used by the topology contract."""
import numpy as np


def orientation_conflicts(tri):
    """Count edges whose two adjacent triangles traverse it in the same direction."""
    if not len(tri):return 0
    seen={}
    for row in tri:
        a,b,c=int(row[0]),int(row[1]),int(row[2])
        for x,y in ((a,b),(b,c),(c,a)):
            k=(x,y) if x<y else (y,x)
            seen.setdefault(k,[]).append(1 if x<y else -1)
    return sum(1 for d in seen.values() if len(d)==2 and d[0]==d[1])


def self_intersections(points,tri):
    """Count pairs of non-adjacent triangles whose surfaces intersect (uniform grid + SAT)."""
    from itertools import combinations
    if not len(tri):return 0
    p=points[tri];lo=p.min(1)-1e-9;hi=p.max(1)+1e-9
    span=hi.max(0)-lo.min(0);cell=max(float(span.max())/32,1e-5);origin=lo.min(0)
    i0=np.floor((lo-origin)/cell).astype(int);i1=np.floor((hi-origin)/cell).astype(int)
    grid={}
    for idx in range(len(tri)):
        for x in range(i0[idx,0],i1[idx,0]+1):
            for y in range(i0[idx,1],i1[idx,1]+1):
                for z in range(i0[idx,2],i1[idx,2]+1):
                    grid.setdefault((x,y,z),[]).append(idx)
    pairs=set()
    for cell_tris in grid.values():
        for a,b in combinations(cell_tris,2):
            pairs.add((a,b) if a<b else (b,a))
    if not pairs:return 0
    ij=np.array(list(pairs),int);i,j=ij[:,0],ij[:,1]
    share=np.zeros(len(i),bool)
    for a in range(3):
        for b in range(3):share|=(tri[i,a]==tri[j,b])
    keep=(~share)&np.all(lo[i]<=hi[j]+1e-9,1)&np.all(lo[j]<=hi[i]+1e-9,1)
    i,j=i[keep],j[keep]
    if not len(i):return 0
    A,B=p[i],p[j]
    eA=np.stack([A[:,1]-A[:,0],A[:,2]-A[:,1],A[:,0]-A[:,2]],1)
    eB=np.stack([B[:,1]-B[:,0],B[:,2]-B[:,1],B[:,0]-B[:,2]],1)
    nA=np.cross(eA[:,0],-eA[:,2]);nB=np.cross(eB[:,0],-eB[:,2])
    axes=[nA,nB]
    for x in range(3):
        for y in range(3):axes.append(np.cross(eA[:,x],eB[:,y]))
    for x in range(3):
        axes.append(np.cross(eA[:,x],nA));axes.append(np.cross(eB[:,x],nB))
    axes=np.stack(axes,1);valid=np.linalg.norm(axes,axis=2)>1e-12
    pa=np.einsum('npc,nkc->nkp',A,axes);pb=np.einsum('npc,nkc->nkp',B,axes)
    sep=((pa.max(2)<pb.min(2)-1e-9)|(pb.max(2)<pa.min(2)-1e-9))&valid
    return int(np.count_nonzero(~sep.any(1)))

