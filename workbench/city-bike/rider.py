"""Bake an original segmented cyclist onto ride.blend, in the rear axle frame."""
from math import pi, sin, cos, sqrt
from pathlib import Path
import bpy
from mathutils import Vector as V, Matrix

s=bpy.context.scene
s.frame_set(1)
o=s.objects
frame=o['Ground correction']
hub=V((-.54,0,.335))
steer0=o['Steering'].matrix_world.inverted()
parts=bpy.data.collections.new('Sora • rider')
s.collection.children.link(parts)


def paint(name,color):
    m=bpy.data.materials.new(name)
    m.diffuse_color=(*color,1)
    return m


coat=paint('Marigold',(.98,.38,.047))
blue=paint('Ink denim',(.035,.076,.125))
navy=paint('Night',(.012,.027,.047))
white=paint('Vanilla',(.95,.82,.57))
teal=paint('Petrol',(.023,.26,.23))
skin=paint('Honey',(.78,.40,.232))
hair=paint('Chestnut',(.079,.028,.018))
coral=paint('Tomato',(.82,.058,.022))


def node(name,pos,parent=frame):
    obj=bpy.data.objects.new(name,None)
    parts.objects.link(obj)
    obj.parent=parent
    obj.location=V(pos)-hub if parent==frame else pos
    obj.empty_display_size=.022
    return obj


def lathe(name,parent,mat,rings,n=24):
    # z, longitudinal and lateral radii, centre offset
    verts=[(cx+rx*cos(i*2*pi/n),ry*sin(i*2*pi/n),z)
           for z,rx,ry,cx in rings for i in range(n)]
    faces=[tuple(reversed(range(n)))]
    for row in range(0,len(verts)-n,n):
        for i in range(n):
            a,b=row+i,row+(i+1)%n
            faces.append((a,b,b+n,a+n))
    faces.append(tuple(range(len(verts)-n,len(verts))))
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(verts,[],faces)
    obj=bpy.data.objects.new(name,mesh)
    parts.objects.link(obj)
    obj.parent=parent
    mesh.materials.append(mat)
    for p in mesh.polygons:
        p.use_smooth=len(p.vertices)==4
    return obj


def oval(name,parent,mat,offset,radii):
    angles=[i*pi/14 for i in range(-7,8)]
    obj=lathe(name,parent,mat,[(radii[2]*sin(a),radii[0]*max(.001,cos(a)),
                                 radii[1]*max(.001,cos(a)),0) for a in angles])
    obj.location=offset
    return obj


seat=node('Seat contact',(-.265,0,.90))
oval('Seat of trousers',seat,blue,(0,0,.096),(.118,.151,.096))
body=node('Jacket',(-.25,0,1.00))
body.rotation_euler.y=.44
lathe('Shell',body,coat,[(-.01,.112,.151,0),(.028,.122,.158,0),
    (.12,.112,.145,0),(.29,.123,.158,0),(.405,.114,.178,0),
    (.445,.09,.154,0),(.482,.071,.082,0)])
for h,w,d in [(0,.115,.154),(.34,.124,.171)]:
    lathe('Reflective tape',body,white,[(z,w,d,0) for z in (h,h+.014)])
oval('Folded hood',body,coat,(-.081,0,.435),(.095,.158,.081))
oval('Neck',body,skin,(0,0,.498),(.063,.067,.097))
oval('Scarf',body,coral,(0,0,.477),(.105,.109,.049))

head=node('Look ahead',(-.005,0,1.595))
oval('Face',head,skin,(.016,0,0),(.112,.113,.135))
oval('Hair',head,hair,(-.036,0,.023),(.11,.122,.141))
oval('Bun',head,hair,(-.148,0,-.023),(.069,.078,.069))
oval('Nose',head,skin,(.124,0,-.028),(.017,.018,.017))
oval('Smile',head,hair,(.113,0,-.065),(.004,.023,.003))
for sign in (-1,1):
    oval('Ear',head,skin,(.002,sign*.111,-.024),(.022,.014,.031))
    oval('Eye',head,navy,(.111,sign*.061,-.007),(.01,.009,.018))
    oval('Glint',head,white,(.118,sign*.065,0),(.003,)*3)
    oval('Fringe',head,hair,(.073,sign*.084,.044),(.031,.027,.06))
    strap=oval('Strap',head,navy,(.044,sign*.103,-.022),(.009,.006,.087))
    strap.rotation_euler.y=-.23
oval('Peak',head,teal,(.099,0,.061),(.092,.119,.014))
lathe('Helmet',head,teal,[(.035,.146,.142,-.012),(.079,.15,.143,-.012),
    (.13,.127,.122,-.015),(.165,.086,.086,-.018),(.181,.043,.043,-.02),
    (.186,.008,.008,-.02)])
lathe('Helmet band',head,white,[(z,.151,.144,-.012) for z in (.052,.069)])
for y in (-.057,0,.057):
    oval('Vent',head,navy,(-.017,y,.185-abs(y)*.26),(.053,.011,.005))


def link(name,length,r1,r2,mat):
    obj=node(name,(0,0,0))
    obj.rotation_mode='QUATERNION'
    lathe(name+' cloth',obj,mat,[(z,r,r,0) for z,r in
          [(0,r1*.9),(.03,r1),(length*.68,r2*1.08),(length,r2)]])
    oval(name+' seam',obj,mat,(0,0,0),(r1*.94,)*3)
    return obj


def solve(pair,a,b,pole,l1,l2):
    line=b-a
    d=line.length
    assert abs(l1-l2)<d<l1+l2,(pair[0].name,d)
    axis=line/d
    along=(l1*l1-l2*l2+d*d)/(2*d)
    mid=a+along*axis+sqrt(l1*l1-along*along)*(pole-axis*pole.dot(axis)).normalized()
    for obj,start,end in [(pair[0],a,mid),(pair[1],mid,b)]:
        q=(end-start).to_track_quat('Z','Y')
        if q.dot(obj.rotation_quaternion)<0:
            q.negate()
        obj.location=start
        obj.rotation_quaternion=q
        obj.keyframe_insert(data_path='location')
        obj.keyframe_insert(data_path='rotation_quaternion')


rig=[]
for sign,side in [(1,'L'),(-1,'R')]:
    leg=(link('Thigh.'+side,.425,.072,.062,blue),link('Shin.'+side,.415,.067,.043,blue))
    arm=(link('Sleeve.'+side,.294,.071,.054,coat),link('Forearm.'+side,.27,.059,.037,coat))
    lathe('Cuff',arm[1],teal,[(.24,.042,.042,0),(.272,.04,.04,0)])
    lathe('Ankle stripe',leg[1],white,[(.365,.048,.048,0),(.38,.047,.047,0)])
    foot=node('Sole.'+side,(0,sign*.017,.009),o['Pedal '+str(sign)])
    lathe('Outsole',foot,white,[(0,.125,.049,-.025),(.018,.129,.053,-.025)])
    oval('Trainer',foot,teal,(-.026,0,.05),(.125,.051,.037))
    oval('Heel',foot,teal,(-.087,0,.059),(.061,.049,.044))
    for x in (-.044,-.021,0):
        oval('Lace',foot,white,(x,0,.085),(.005,.026,.004))
    grip=V((.2315,sign*.2445,1.055))
    hand=node('Grip.'+side,steer0 @ grip,o['Steering'])
    hand.rotation_euler=steer0.to_euler()
    # Local X along the actual swept grip. Leave room for the raised wrap.
    glove=node('Palm.'+side,(0,0,0),hand)
    tangent=V((.121,-sign*.035,.010)).normalized()
    normal=V((0,0,1)).cross(tangent).normalized()
    glove.rotation_euler=Matrix((tangent,normal,tangent.cross(normal))).transposed().to_euler()
    oval('Glove',glove,navy,(-.006,0,.0417),(.047,.035,.025))
    oval('Patch',glove,teal,(-.006,0,.0647),(.026,.022,.004))
    for j in range(5):
        is_thumb=j==4
        direction=-sign if is_thumb else sign
        x=.029 if is_thumb else (j-1.5)*.019
        curve=bpy.data.curves.new('Knuckle','CURVE')
        curve.dimensions='3D'
        curve.bevel_depth=.009
        curve.bevel_resolution=3
        curve.use_fill_caps=True
        spline=curve.splines.new('POLY')
        spline.points.add(16)
        for k,point in enumerate(spline.points):
            a=k*(2.03 if is_thumb else 2.76)/16
            point.co=(x,direction*.0258*sin(a),.0258*cos(a),1)
        finger=bpy.data.objects.new('Thumb' if is_thumb else 'Finger',curve)
        parts.objects.link(finger)
        finger.parent=glove
        curve.materials.append(navy)
    rig.append((sign,leg,arm,foot,hand))

for f in range(1,146):
    s.frame_set(f)
    inv=frame.matrix_world.inverted()
    head.rotation_euler.z=.65*o['Steering'].rotation_euler.z
    head.rotation_euler.x=-.58*frame.rotation_euler.x
    head.keyframe_insert(data_path='rotation_euler')
    for sign,leg,arm,foot,hand in rig:
        ankle=inv @ foot.matrix_world @ V((-.077,0,.076))
        wrist=inv @ hand.matrix_world @ V((-.025,0,.069))
        solve(leg,V((-.231,sign*.124,.999))-hub,ankle,V((1,sign*.30,0)),.425,.415)
        solve(arm,V((-.07,sign*.164,1.388))-hub,wrist,V((-.8,sign*.39,-1)),.294,.27)

# Raise the tracking shot to include the helmet.
cam=s.camera
for k in cam.animation_data.action.fcurves.find('location',index=2).keyframe_points:
    k.co.y+=.365
cam.data.lens=46
s.frame_set(1)
s.render.filepath='//rider.png'
bpy.ops.wm.save_as_mainfile(filepath=str(Path(__file__).resolve().parent/'rider.blend'))
