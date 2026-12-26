"""Bake a separate KAZE S-bend take from the saved straight-line rig."""
from math import pi, sin, atan, tan, degrees, hypot
from pathlib import Path
import bpy
from mathutils import Vector, Matrix

s=bpy.context.scene
s.frame_set(1)
o=s.objects
root=o['Travel']
rear=o['Rear wheel']
front=o['Front wheel']
pitch=o['Ground correction']
s.frame_end=145
root.animation_data_clear()
pitch.driver_remove('rotation_euler',1)
root['rear_rad']=root['front_rad']=0.
for obj,ratio in [(rear,1),(front,1),(o['Crank spindle'],.5),
                  (o['Pedal -1'],-.5),(o['Pedal 1'],-.5)]:
    driver=obj.animation_data.drivers.find('rotation_euler',index=1).driver
    driver.variables[0].targets[0].data_path='["front_rad"]' if obj==front else '["rear_rad"]'
    driver.expression=f'travel * {ratio}'

# Recover a meridian from the actual axisymmetric tyre, before spinning.
profile=[(v.co.x,v.co.y) for v in o['Rear Whitewall'].data.vertices
         if v.co.x>0 and abs(v.co.z)<1e-8]
hub=rear.location.copy()
origin=o['Headset axis'].location.copy()
axis=o['Headset axis'].rotation_quaternion @ Vector((0,0,1))
span=front.location-hub
speed=2.6
substeps=4
dt=1/(s.render.fps*substeps)


def bottom(rotation):
    """Lowest tyre point in the unspun wheel frame."""
    x,y,z=rotation[2]
    norm=hypot(x,z)
    r,w=min(profile,key=lambda p:y*p[1]-norm*p[0])
    return Vector((-r*x/norm,w,-r*z/norm))


def pose(t):
    turn=.32*sin(2*pi*t/6)**3
    bank=-atan(speed**2*tan(turn)*axis.z/(9.81*span.x))
    steer=Matrix.Rotation(turn,3,axis)
    offset=origin+steer @ (span-origin)
    tilt=0.
    for _ in range(4):
        back=Matrix.Rotation(tilt,3,'Y') @ Matrix.Rotation(bank,3,'X')
        fork=back @ steer
        delta=back @ offset
        height=-(back @ bottom(back)).z
        tilt+=(height+delta.z+(fork @ bottom(fork)).z)/delta.x
    return (turn,bank,tilt,height), [(Vector(),back),(delta,fork)]


def advance(old,new):
    # Integrate no-slip at the instantaneous tread points, including motion
    # due to banking and steering. Coordinates are rear-centred, before yaw.
    slip=[]
    for (c0,r0),(c1,r1) in zip(old,new):
        mid=(r0+r1)*.5
        p=bottom(mid)
        drift=c1-c0+(r1-r0) @ p
        q=(c0+c1)*.5+mid @ p
        yaw=Vector((-q.y,q.x,0))
        spin=mid @ Vector((p.z,0,-p.x))
        slip.append((drift,yaw,spin))
    (dr,yr,sr),(df,yf,sf)=slip
    rear_step=speed*dt/.335
    # Subtract the two contact equations to eliminate translation.
    rhs=dr+sr*rear_step-df
    arm=yf-yr
    det=arm.x*sf.y-arm.y*sf.x
    yaw=(rhs.x*sf.y-rhs.y*sf.x)/det
    front_step=(arm.x*rhs.y-arm.y*rhs.x)/det
    shift=-(dr+sr*rear_step+yr*yaw)
    shift.z=0
    return shift,yaw,rear_step,front_step


position=hub.copy()
heading=0.
path=[]
cam=s.camera
cam.parent=None
cam.data.lens=58
cam_offset=Vector((1.05,-3.38,2.3))
cam.rotation_euler=(-cam_offset).to_track_quat('-Z','Y').to_euler()
for i in range((s.frame_end-1)*substeps+1):
    (turn,bank,tilt,height),current=pose(i*dt)
    if i:
        shift,yaw,dr,df=advance(previous,current)
        position+=Matrix.Rotation(heading+yaw/2,3,'Z') @ shift
        heading+=yaw
        root['rear_rad']+=dr
        root['front_rad']+=df
    previous=current
    if i%substeps:
        continue
    frame=1+i//substeps
    position.z=height
    root.rotation_euler.z=heading
    root.location=position-Matrix.Rotation(heading,3,'Z') @ hub
    pitch.rotation_euler=(bank,tilt,0)
    root['steering_deg']=degrees(turn)
    for prop in ('location','rotation_euler','["steering_deg"]','["rear_rad"]','["front_rad"]'):
        root.keyframe_insert(data_path=prop,frame=frame)
    pitch.keyframe_insert(data_path='rotation_euler',frame=frame)
    cam.location=root.location+cam_offset+Vector((0,0,.54))
    cam.keyframe_insert(data_path='location',frame=frame)
    path.append((position.copy(),heading))
for obj in (root,pitch,cam):
    for curve in obj.animation_data.action.fcurves:
        for key in curve.keyframe_points:
            key.interpolation='LINEAR'

# Fixed roadside markings provide a reference in the tracking shot.
paint=bpy.data.materials.new('Warm white')
paint.diffuse_color=(.96,.85,.62,1)
for i in range(-32,len(path)+32,6):
    index=max(0,min(i,len(path)-1))
    p,a=path[index]
    for side in (-1,1):
        loc=Vector((p.x,p.y,.001))+Matrix.Rotation(a,3,'Z') @ Vector(((i-index)*speed/24,.67*side,0))
        bpy.ops.mesh.primitive_cube_add(size=1,location=loc,rotation=(0,0,a))
        dash=bpy.context.object
        dash.dimensions=(.32,.036,.002)
        dash.data.materials.append(paint)
s.frame_set(1)
s.render.filepath='//ride.png'
bpy.ops.wm.save_as_mainfile(filepath=str(Path(__file__).resolve().parent/'ride.blend'))
