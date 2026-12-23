"""Transport the designed circumferential detail in a deformed cage's local frame.

Research-only, does not solve or certify collision. The frozen skirt grid is
derived from edges (not vertex IDs, azimuth bins or posed coordinates).
"""
import numpy as np


def cage_grid(edges, top, n=288, columns=32):
    graph = [set() for _ in range(n)]
    for a, b in edges:
        if not 0 <= a < n or not 0 <= b < n or a == b:
            raise ValueError("invalid edge")
        graph[a].add(b)
        graph[b].add(a)
    top = set(top)
    if len(top) != columns or any(not 0 <= a < n or len(graph[a] & top) != 2 for a in top):
        raise ValueError("invalid top ring")
    ring = [min(top)]
    while len(ring) < columns:
        nexts = (graph[ring[-1]] & top) - set(ring)
        if not nexts:
            raise ValueError("broken ring")
        ring.append(min(nexts))
    if ring[0] not in graph[ring[-1]]:
        raise ValueError("open ring")
    rows = [ring]
    visited = set(ring)
    while len(visited) < n:
        nexts = [graph[a] - visited for a in rows[-1]]
        if any(len(ns) != 1 for ns in nexts):
            raise ValueError("ambiguous meridian")
        row = [next(iter(ns)) for ns in nexts]
        if len(set(row)) != columns or any(row[(i+1)%columns] not in graph[a] for i,a in enumerate(row)):
            raise ValueError("invalid next ring")
        visited.update(row)
        rows.append(row)
    if len(rows) < 2:
        raise ValueError("too few rows")
    return np.asarray(rows)


def _smooth(grid):
    # Binomial kernel removes the alternating peak/trough component.
    return (np.roll(grid, 1, axis=1) + 2*grid + np.roll(grid, -1, axis=1)) / 4


def _unit(v):
    norms = np.linalg.norm(v, axis=-1, keepdims=True)
    if np.any(norms < 1e-9):
        raise ValueError("degenerate local frame")
    return v/norms


def _frames(envelope):
    tangent = _unit(np.roll(envelope, -1, axis=1)-np.roll(envelope, 1, axis=1))
    vertical = np.empty_like(envelope)
    vertical[1:-1] = envelope[2:]-envelope[:-2]
    vertical[0] = envelope[1]-envelope[0]
    vertical[-1] = envelope[-1]-envelope[-2]
    meridian = _unit(vertical - (vertical*tangent).sum(axis=-1,keepdims=True)*tangent)
    return np.stack([tangent, meridian, np.cross(tangent, meridian)], axis=-1)


def restore(rest, deformed, grid, amount=1.):
    """Blend teacher detail toward rest detail in transported local frames.

    Keeps the teacher's low-frequency envelope approximately, not exactly:
    smoothing of the reconstructed detail may not be zero on curved rings.
    Exact at amount=0 and on a rigid motion; pinned top unchanged.
    """
    rest, deformed = (np.asarray(p,dtype=float) for p in (rest,deformed))
    if (rest.shape != deformed.shape or rest.ndim != 2 or rest.shape[1] != 3 or
        grid.ndim != 2 or set(grid.ravel()) != set(range(len(rest))) or grid.size != len(rest) or
        not np.isfinite(rest).all() or not np.isfinite(deformed).all() or not 0 <= amount <= 1):
        raise ValueError("invalid transport inputs")
    r, p = rest[grid], deformed[grid]
    er, ep = _smooth(r), _smooth(p)
    fr, fp = _frames(er), _frames(ep)
    local = np.einsum('...ji,...j->...i', fr, r-er)
    detail = np.einsum('...ij,...j->...i', fp, local)
    fade = np.linspace(0., 1., grid.shape[0])[:,None,None]
    # Avoid pulling the fixed waist ring into the edited cloth.
    blended = p + amount*fade*(detail-(p-ep))
    result = deformed.copy()
    result[grid] = blended
    return result


def sector_masks(grid):
    """Four raised-cosine overlapping sectors in frozen ring-index space."""
    n=grid.shape[1]
    if n%4:
        raise ValueError("sector count must divide the ring")
    u=np.arange(n)/(n/4)
    masks=[]
    for i in range(4):
        d=np.abs((u-i+2)%4-2)
        w=np.where(d<1.,.5+.5*np.cos(np.pi*d),0.)
        result=np.zeros(grid.size)
        result[grid]=np.broadcast_to(w,grid.shape)
        masks.append(result)
    return np.asarray(masks)


def ring_detail_errors(rest, deformed, grid):
    """Frame-invariant high-pass detail error by original ring, millimetres."""
    r,p=np.asarray(rest)[grid],np.asarray(deformed)[grid]
    er,ep=_smooth(r),_smooth(p)
    a=np.einsum('...ji,...j->...i',_frames(er),r-er)
    b=np.einsum('...ji,...j->...i',_frames(ep),p-ep)
    return np.sqrt(np.mean(np.sum((a-b)**2,axis=-1),axis=1))*1000


def local_detail_error(rest, deformed, grid):
    """Original hem-only detail error; keep its measurement contract."""
    return float(ring_detail_errors(rest,deformed,grid)[-1])
