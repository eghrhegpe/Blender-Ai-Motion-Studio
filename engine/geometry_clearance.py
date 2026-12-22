"""Surface clearance of a fixed straight circular sweep of evaluated meshes.

Both endpoint planes must be strictly exterior to every supplied mesh vertex.
This deliberately excludes partial-path clipping, arbitrary routes and solid
occupancy certification for open/self-intersecting meshes.
"""
import math
import numpy as np


def _cross(a, b):
    return a[0]*b[1] - a[1]*b[0]


def _radial_distance(triangle):
    # Normalize before the area tests: a fixed squared-length epsilon would
    # miss tiny filled triangles. A collinear projection is still a segment.
    scale = float(np.max(np.abs(triangle)))
    if scale == 0:
        return 0.
    a, b, c = triangle / scale
    edges = ((a,b),(b,c),(c,a))
    signs = [_cross(q-p, -p) for p,q in edges]
    if _cross(b-a,c-a) != 0 and (min(signs)>=0 or max(signs)<=0):
        return 0.
    best = math.inf
    for p,q in edges:
        v = q-p
        vv = float(v@v)
        t = min(1.,max(0.,float(-p@v)/vv)) if vv else 0.
        best = min(best, math.hypot(*(p+t*v)))
    return best*scale


def straight_clearance(meshes, start, end):
    """Return (surface radius, mesh name, triangle index) in world units.

    meshes: iterable of (name, world-space Nx3 vertices, Mx3 triangle indices).
    The radius is the minimum distance to the axis over all filled triangles,
    including degenerate projections. Equal-radius contact is not free space.
    Invalid or unbounded input raises ValueError rather than silently passing.
    """
    start,end = np.asarray(start,dtype=float),np.asarray(end,dtype=float)
    if start.shape!=(3,) or end.shape!=(3,) or not np.isfinite([start,end]).all():
        raise ValueError("finite 3D endpoints required")
    delta=end-start
    length=math.hypot(*delta)
    if not math.isfinite(length) or length==0:
        raise ValueError("nonzero finite axis required")
    axis=delta/length
    helper=np.eye(3)[np.argmin(np.abs(axis))]
    u=np.cross(axis,helper)
    u/=np.linalg.norm(u)
    v=np.cross(axis,u)
    basis=np.stack((u,v),axis=1)
    best=None
    for name,vertices,triangles in meshes:
        xyz=np.asarray(vertices,dtype=float)
        faces=np.asarray(triangles)
        if xyz.ndim!=2 or xyz.shape[1]!=3 or not len(xyz) or not np.isfinite(xyz).all():
            raise ValueError(f"{name}: nonempty finite vertices required")
        if (faces.ndim!=2 or faces.shape[1]!=3 or not len(faces)
                or faces.dtype.kind not in "iu" or faces.min()<0 or faces.max()>=len(xyz)):
            raise ValueError(f"{name}: valid nonempty triangle indices required")
        rel=xyz-start
        axial=rel@axis
        if not np.isfinite(rel).all() or not ((axial>0)&(axial<length)).all():
            raise ValueError(f"{name}: endpoint planes must be exterior")
        projected=rel@basis
        if not np.isfinite(projected).all():
            raise ValueError(f"{name}: nonfinite projected geometry")
        for index,triangle in enumerate(projected[faces]):
            candidate=(_radial_distance(triangle),name,index)
            if best is None or candidate<best:
                best=candidate
    if best is None or not math.isfinite(best[0]):
        raise ValueError("nonempty finite mesh scene required")
    return best
