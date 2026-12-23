"""Bounded rest-space waist and independent skirt-length edit primitives."""
import numpy as np


def waist_shape(points, center, z, amount, *, half_height=.14):
    """Radial extent multiplier +0..8% at the waist; no rest-bone edit."""
    v=np.asarray(points,dtype=float)
    center=np.asarray(center,dtype=float)
    if (v.ndim!=2 or v.shape[1]!=3 or center.shape!=(2,) or not
        np.isfinite(v).all() or not np.isfinite(center).all() or not np.isfinite(z)
        or not 0<=amount<=1 or not np.isfinite(half_height) or half_height<=0):
        raise ValueError("invalid bounded waist edit")
    distance=abs(v[:,2]-z)/half_height
    bump=np.where(distance<1.,np.cos(np.pi*np.minimum(distance,1)/2)**4,0.)
    out=v.copy()
    out[:,:2]+= .08*amount*bump[:,None]*(v[:,:2]-center)
    return out


def skirt_length(points, top, hem, amount):
    """Length edit 0..15mm; preserve waist point identities and XY shape."""
    v=np.asarray(points,dtype=float)
    if v.ndim!=2 or v.shape[1]!=3 or not np.isfinite(v).all() or not 0<=amount<=1:
        raise ValueError("invalid bounded skirt length")
    top,hem=np.asarray(top,dtype=int),np.asarray(hem,dtype=int)
    if not len(top) or not len(hem) or min(top.min(),hem.min())<0 or max(top.max(),hem.max())>=len(v) or set(top)&set(hem):
        raise ValueError("invalid ring identity")
    z=v[top,2].mean()
    length=z-v[hem,2].mean()
    if length<=1e-6:
        raise ValueError("invalid skirt length")
    out=v.copy()
    out[:,2]-=.015*amount*(z-v[:,2])/length
    out[top]=v[top]
    return out
