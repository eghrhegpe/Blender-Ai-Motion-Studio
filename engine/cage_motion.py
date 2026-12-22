"""Mesh cage queries with unchanged nearest-hit tie order."""
import numpy as np


def nearest_cage_motion(pos, cage, origins):
    motion = cage - origins
    rows = np.empty_like(pos, dtype=motion.dtype)
    for start in range(0, len(pos), 1024):
        batch = pos[start:start+1024]
        nearest = ((batch[:, None, :] - cage[None, :, :])**2).sum(-1).argmin(1)
        rows[start:start+len(batch)] = motion[nearest]
    return rows


def _unique_targets(pos):
    """Group only identical XYZ bytes; keep signed zeros and NaN payloads distinct."""
    if len(pos) < 2:
        return pos, None
    coords = np.ascontiguousarray(pos)
    keys = coords.view(np.dtype((np.void, coords.dtype.itemsize * 3))).ravel()
    _, first, inverse = np.unique(keys, return_index=True, return_inverse=True)
    if len(first) == len(pos):
        return pos, None
    return coords[first], inverse


def _row_major_xyz(a):
    """Accept native float64 rows such as the strided XYZ view of mesh data."""
    return (a.dtype == np.dtype(np.float64) and a.strides[-1] == a.itemsize
            and all(outer >= inner * count
                    for outer, inner, count in zip(a.strides, a.strides[1:], a.shape[1:])))


def project_surface(triangles, normals, pos):
    """Reuse repeated corners while retaining the original source face order."""
    # A dtype or layout change can pick different BLAS arithmetic near a tie.
    if not all(_row_major_xyz(a) for a in (triangles, normals, pos)):
        return _project_surface(triangles, normals, pos)
    targets, inverse = _unique_targets(pos)
    if inverse is not None and len(targets) == 1:
        # One-row matmul can use a different dot-product kernel; rounding
        # near an equidistant face can change the selected normal.
        targets, inverse = pos, None
    points, face_normals = _project_surface(triangles, normals, targets)
    if inverse is None:
        return points, face_normals
    return points[inverse], face_normals[inverse]


def _project_surface(A, N, P):
    nz=N/np.maximum(np.linalg.norm(N,axis=1,keepdims=True),1e-9)
    best=np.full(len(P),1e9);BP=np.zeros_like(P);BN=np.zeros_like(P)
    for k in range(len(A)):
        a0,b,c=A[k];ab=b-a0;ac=c-a0;ap=P-a0
        d1=ab@ab;d2=ab@ac;d3=ac@ac;det=d1*d3-d2*d2
        r1=ap@ab;r2=ap@ac
        s=(d3*r1-d2*r2)/det;t=(d1*r2-d2*r1)/det
        q=a0+s[:,None]*ab+t[:,None]*ac
        d=np.where((s>=0)&(t>=0)&(s+t<=1),np.linalg.norm(P-q,axis=1),1e9);Q=q
        for S0,E0 in ((a0,b),(b,c),(c,a0)):
            dv=E0-S0;tt=np.clip(((P-S0)@dv)/(dv@dv),0,1);Qe=S0+tt[:,None]*dv;de=np.linalg.norm(P-Qe,axis=1)
            m=de<d;d=np.where(m,de,d);Q=np.where(m[:,None],Qe,Q)
        m=d<best;best=np.where(m,d,best);BP[m]=Q[m];BN[m]=nz[k]
    return BP,BN
