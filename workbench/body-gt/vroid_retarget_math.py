"""Strict two-sphere knee solve for the V06 trajectory-retarget experiment.

Same triangle geometry as rigcheck-tools/core/anim_ik_math.py::solve_knee,
but rejects both unreachable limits and ambiguous bend planes instead of
clamping a target or silently choosing an unrelated pole. All units metres.
"""
import numpy as np

def knee_for_target(hip,ankle,thigh,shin,pole):
    h,a,p=map(lambda v:np.asarray(v,dtype=float),(hip,ankle,pole))
    if any(v.shape!=(3,) or not np.isfinite(v).all() for v in (h,a,p)) or not np.isfinite([thigh,shin]).all() or min(thigh,shin)<=0:
        raise ValueError("invalid finite joint data")
    delta=a-h;d=np.linalg.norm(delta)
    if d<=1e-10 or d<abs(thigh-shin)-1e-9 or d>thigh+shin+1e-9:
        raise ValueError("unreachable ankle target")
    u=delta/d
    x=(thigh*thigh-shin*shin+d*d)/(2*d)
    rad2=thigh*thigh-x*x
    if rad2<-1e-9:raise ValueError("unreachable knee radius")
    radius=np.sqrt(max(0.,rad2))
    if radius<1e-10:return h+x*u
    p=p-u*np.dot(u,p);n=np.linalg.norm(p)
    if n<1e-9:raise ValueError("degenerate source bend plane")
    return h+x*u+radius*p/n
