"""Small research-only local shape fields in upright metre coordinates.

These are intentionally restricted to an authored T-rest model. They are not
an anatomical landmark detector, a universal retargeter, or a voxel solver.
"""
import numpy as np

def smoothstep(t):
    t=np.clip(t,0,1)
    return t*t*(3-2*t)

def waist(v,center,low,peak,high,fraction):
    if not low<peak<high or not -.3<=fraction<=.3:raise ValueError("invalid waist band or fraction")
    v=np.asarray(v,dtype=float);q=v.copy();z=v[:,2]
    w=np.where(z<=peak,smoothstep((z-low)/(peak-low)),smoothstep((high-z)/(high-peak)))
    q[:,:2]=np.asarray(center)+(v[:,:2]-center)*(1-fraction*w[:,None])
    return q

def shoulder(v,mid_x,half_span,z_shoulder,fraction):
    """Move arm region rigidly and blend only through a shoulder-height band.

    Negative fraction widens. For the authored T-pose, both distal arms are
    in the plateau; moving each complete bone chain by the same X offset
    preserves its intrinsic lengths. Return the geometric blend witness.
    """
    if not half_span>0 or not -.3<=fraction<=.3:raise ValueError("invalid shoulder span or fraction")
    v=np.asarray(v,dtype=float);q=v.copy();dx=v[:,0]-mid_x
    w=smoothstep((np.abs(dx)-half_span*.55)/(half_span*.45+.05))
    z=v[:,2]
    w*=smoothstep((z-(z_shoulder-.12))/.06)*smoothstep(((z_shoulder+.13)-z)/.05)
    q[:,0]-=np.sign(dx)*half_span*fraction*w
    return q,w
