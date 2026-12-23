"""Neutral-left training; transferred editable radial keys and held-out poses."""
import bpy
import numpy as np
from mathutils import Vector
from fit_pose_probe import _evaluated_surfaces
from fit_verify import MAIN
from real_body_clearance import BodyClearance

SIGMA_ANGLE=.45
SIGMA_Z=.065
SEAM_FADE=.08
EXIT_MARGIN=.006
SAMPLING_LIMIT=.16  # .14 refused six actual neutral-left exits; bounded retry only

def _polar(points,center):
    xy=points[:,:2]-center[:2]
    r=np.linalg.norm(xy,axis=1)
    if np.any(r<1e-8):
        raise ValueError("radial query near center")
    return np.arctan2(xy[:,1],xy[:,0]),r,xy/r[:,None]

def _field(pts,samples,center):
    angles,_,direction=_polar(pts,center)
    depth=center[2]-pts[:,2]
    if not len(samples):
        return np.zeros_like(pts)
    angle=(angles[:,None]-samples[None,:,0]+np.pi)%(2*np.pi)-np.pi
    dz=depth[:,None]-samples[None,:,1]
    weighted=samples[None,:,2]*np.exp(-.5*((angle/SIGMA_ANGLE)**2+(dz/SIGMA_Z)**2))
    d=weighted.max(axis=1)
    f=np.clip(depth/SEAM_FADE,0,1)
    d*=f*f*(3-2*f)
    return np.c_[direction*d[:,None],np.zeros(len(pts))]

def self_test():
    center=np.array([0.,0.,1.])
    points=np.array([[.1,0.,1.],[.1,0.,.8],[-.1,0.,.8]])
    samples=np.array([[0.,.2,.04]])
    d=_field(points,samples,center)
    np.testing.assert_array_equal(d[0],0.)
    np.testing.assert_array_equal(d[:,2],0.)
    np.testing.assert_array_equal(_field(points,samples[:0],center),0.)
    reflected=samples.copy(); reflected[:,0]=np.pi-reflected[:,0]
    mirror=points.copy(); mirror[:,0]*=-1
    expect=d.copy(); expect[:,0]*=-1
    np.testing.assert_allclose(_field(mirror,reflected,center),expect,atol=1e-12)
    if not (0<np.linalg.norm(d[1]) and np.linalg.norm(d[2])<.001):
        raise AssertionError("radial field locality")
    return 5

def learn(oracle,center):
    p=np.asarray(_evaluated_surfaces()[MAIN][0])
    angle,_,direction=_polar(p,center)
    rows=[]; unknown=0
    for i,q in enumerate(p):
        tag,_=oracle.point(q)
        if tag=="unknown":
            unknown+=1
        if tag not in {"inside","contact"}:
            continue
        _,_,idx,t=oracle.tree.ray_cast(Vector(q),Vector((*direction[i],0.)),SAMPLING_LIMIT)
        if idx is None or t is None:
            unknown+=1
            continue
        rows.append((angle[i],center[2]-q[2],float(t+EXIT_MARGIN)))
    if unknown:
        raise ValueError(f"{unknown} ambiguous/unusable radial exits")
    return np.asarray(rows,dtype=float).reshape((-1,3))

def install_keys(base,waist,data,shape,*,fields=None):
    obj=bpy.context.scene.objects[MAIN]
    if obj.data.shape_keys is not None:
        raise ValueError("fresh fitted standing skirt required")
    q=np.asarray(base["parts"][MAIN]["points"])
    top=base["parts"][MAIN]["top"]
    center=q[top].mean(0)
    if fields is None:
        if shape!="neutral":
            raise ValueError("corrective training must use neutral")
        i=data["pose_labels"].tolist().index("left50")
        samples=learn(BodyClearance(data[f"{shape}_pose_vertices"][i],data["faces"].tolist(),
                                    waist_z=waist,leg_z=waist-.20),center)
        fields={"samples":samples}
    samples=fields["samples"]
    reflected=np.array(samples,copy=True)
    reflected[:,0]=np.pi-reflected[:,0]
    obj.shape_key_add(name="Basis",from_mix=False)
    inv=obj.matrix_world.inverted()
    for name,ss in (("RealBody.L50",samples),("RealBody.ReflectedR50",reflected)):
        delta=_field(q,ss,center); delta[top]=0.
        key=obj.shape_key_add(name=name,from_mix=False)
        for dst,xyz in zip(key.data,q+delta,strict=True):
            dst.co=inv@Vector(xyz)
        key.value=0.
    bpy.context.view_layer.update()
    return fields

def set_pose(label):
    coeff={"standing":(0.,0.),"left30":(.6,0.),"left50":(1.,0.),"right50":(0.,1.)}[label]
    # Labels and angle ratios are locked by the reference receipt, not live driver.
    keys=bpy.context.scene.objects[MAIN].data.shape_keys.key_blocks
    keys["RealBody.L50"].value,keys["RealBody.ReflectedR50"].value=coeff
    bpy.context.view_layer.update()
