"""Step-through bicycle chassis. Coordinates in metres."""
import sys
from pathlib import Path
from math import sin, cos, tau
import bpy
from mathutils import Vector as V

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'modeling-knowledge'))
import mk_lib as mk


def build(coll, mat):
    def rod(name, a, b, r, color='steel'):
        a, b = V(a), V(b)
        obj = mk.cylinder_between(name, (a+b)/2, b-a, r, (b-a).length,
                                  coll, mat[color], smooth=False)
        for p in obj.data.polygons:
            p.use_smooth = len(p.vertices) == 4
        mk.add_bevel(obj, width=min(.001, r*.15, (b-a).length*.2),
                     segments=3, apply=False)
        return obj

    def tube(name, pts, r, color='pine', taper=None):
        data = bpy.data.curves.new(name, 'CURVE')
        data.dimensions = '3D'
        data.bevel_depth = r
        data.bevel_resolution = 4
        data.use_fill_caps = True
        path = data.splines.new('BEZIER')
        path.bezier_points.add(len(pts)-1)
        for i, (point, xyz) in enumerate(zip(path.bezier_points, pts)):
            point.co = xyz
            point.handle_left_type = point.handle_right_type = 'AUTO'
            point.radius = taper[i] if taper else 1
        obj = bpy.data.objects.new(name, data)
        coll.objects.link(obj)
        data.materials.append(mat[color])
        return obj

    bb = V((-.095,0,.285))
    seat = V((-.225,0,.766))
    lower = V((.396,0,.712))
    upper = V((.335,0,.897))
    rod('Bottom bracket',(-.095,-.036,.285),(-.095,.036,.285),.026,'pine')
    rod('Seat tube',bb,seat,.017,'pine')
    rod('Head tube',lower,upper,.022,'pine')
    tube('Cradle',[bb,(.066,0,.341),(.157,0,.464),lower.lerp(upper,.2)],.021)
    tube('Step through',[bb.lerp(seat,.32),(.043,0,.436),(.144,0,.565),
                         lower.lerp(upper,.78)],.014)
    rod('Cradle brace',(.061,0,.34),(.042,0,.436),.009,'pine')
    for a,b,r in [(bb,seat,.017),(lower,upper,.022)]:
        for t in (.06,.92):
            rod('Gold lining',a.lerp(b,t),a.lerp(b,t+.011),r+.00045,'brass')
        rod('Collar',a.lerp(b,.973),b,r+.003)
        rod('Ferrule',a.lerp(b,.956),a.lerp(b,.974),r+.002,'brass')
    for t in (.59,.742):
        rod('Seat panel trim',bb.lerp(seat,t),bb.lerp(seat,t+.012),.0176,'brass')
    rod('Seat panel',bb.lerp(seat,.602),bb.lerp(seat,.742),.0173,'cream')
    rod('Seatpost',seat,bb.lerp(seat,1.135),.013)
    fixed = set(coll.objects)
    rod('Fork crown',(.4,-.047,.703),(.4,.047,.703),.016,'pine')
    rod('Lower headset',lower.lerp(upper,-.044),lower.lerp(upper,.03),.024)
    rod('Quill',upper,lower.lerp(upper,1.52),.012)
    rod('Headset nut',upper,lower.lerp(upper,1.065),.018)
    rod('Stem',(.304,0,.985),(.37,0,1.01),.013)
    rod('Bar clamp',(.37,-.022,1.01),(.37,.022,1.01),.017)
    for s in (-1,1):
        def pt(x,y,z):
            return (x,s*y,z)
        rear = pt(-.54,.053,.335)
        before = set(coll.objects)
        tube('Chainstay',[bb,pt(-.193,.042,.297),rear],.011,'pine',[1,.94,.65])
        tube('Seatstay',[rear,pt(-.33,.043,.604),bb.lerp(seat,.94)],.009,'pine',[.8,1,.92])
        rod('Rear dropout',pt(-.54,.048,.335),pt(-.54,.058,.335),.016,'pine')
        fixed.update(set(coll.objects)-before)
        tube('Raked fork',[pt(.4,.039,.703),pt(.419,.048,.642),
                           pt(.5,.05,.404),pt(.54,.05,.335)],.014,'pine',[1.1,1,.7,.48])
        rod('Front dropout',pt(.54,.045,.335),pt(.54,.055,.335),.016,'pine')
        grip = V(pt(.292,.227,1.06))
        end = V(pt(.171,.262,1.05))
        tube('Swept bar',[(.37,0,1.01),pt(.37,.117,1.01),
                          pt(.361,.19,1.044),grip,end],.011,'steel')
        def sleeve(name,t,u,r,color):
            rod(name,grip.lerp(end,t),grip.lerp(end,u),r,color)
        sleeve('Leather grip',0,1,.016,'leather')
        sleeve('Grip collar',-.02,.034,.017,'brass')
        sleeve('Bar plug',.971,1.02,.017,'brass')
        for j in range(13):
            t = .1+j*.065
            sleeve('Raised wrap',t,t+.022,.0166,'leather')
        sleeve('Brake clamp',-.14,-.04,.014,'steel')
        pivot = pt(.302,.267,1.046)
        rod('Lever perch',grip.lerp(end,-.09),pivot,.008)
        tube('Brake lever',[pivot,pt(.26,.286,1.041),pt(.194,.297,1.037)],
             .005,'steel',[1.35,.8,1.1])
        cable = [pivot,pt(.382,.233,.994),pt(.415,.117,.871)]
        cable += ([pt(.418,.05,.74),pt(.414,.042,.672)] if s<0 else
                  [pt(.354,.039,.822),pt(.178,.022,.54),pt(.028,.021,.434),
                   pt(-.143,.022,.439),pt(-.29,.045,.655)])
        housing=tube('Bowden cable',cable,.0026,'rubber')
        if s>0:
            rear_cable=housing
            fixed.add(rear_cable)
        before = set(coll.objects)
        rod('Saddle rail',pt(-.315,.047,.838),pt(-.158,.017,.846),.004)
        rod('Spring mount',pt(-.315,.047,.837),pt(-.24,0,.823),.005)
        tube('Saddle spring',[pt(-.315+.015*cos(tau*i/12),.047+.015*sin(tau*i/12),
                                .837+i*.00075) for i in range(49)],.0027,'steel')
        fixed.update(set(coll.objects)-before)
    clamp=rod('Seat clamp',(-.24,-.031,.836),(-.24,.031,.836),.013)
    fixed.add(clamp)
    rod('Bell post',(.37,-.118,1.01),(.37,-.118,1.041),.006)
    rod('Bell rim',(.37,-.118,1.034),(.37,-.118,1.039),.027,'rubber')
    rod('Thumb striker',(.37,-.118,1.035),(.333,-.14,1.035),.004,'brass')

    def shell(name,rings,color):
        n = len(rings[0])
        mesh = bpy.data.meshes.new(name)
        faces = [(j+i,j+(i+1)%n,j+n+(i+1)%n,j+n+i)
                 for j in range(0,n*(len(rings)-1),n) for i in range(n)]
        faces += [tuple(reversed(range(n))),tuple(range(n*(len(rings)-1),n*len(rings)))]
        mesh.from_pydata(sum(rings,[]),[],faces)
        mesh.materials.append(mat[color])
        for p in mesh.polygons:
            p.use_smooth = True
        obj = bpy.data.objects.new(name,mesh)
        coll.objects.link(obj)
        obj.modifiers.new('Rounded shell','SUBSURF').levels = 2

    angles = [tau*i/32 for i in range(32)]
    shell('Brass bell',[[ (.37+r*cos(t),-.118+r*sin(t),z) for t in angles]
          for r,z in [(.026,1.038),(.027,1.041),(.025,1.052),(.014,1.061),(.002,1.062)]],'brass')
    moving = set(coll.objects)-fixed
    sections = [(-.374,.006,.883,.006),(-.366,.072,.881,.02),(-.318,.105,.88,.026),
                (-.253,.093,.873,.024),(-.196,.035,.866,.018),(-.12,.027,.868,.018),
                (-.106,.005,.868,.006)]
    shell('Touring saddle',[[(x,w*cos(t),z+h*sin(t)) for t in angles]
                            for x,w,z,h in sections],'leather')
    for s in (-1,1):
        tube('Saddle piping',[(x,s*w*.94,z-h*.37) for x,w,z,h in sections],.0016,'cream')
        for x,w,z in [(-.337,.092,.88),(-.31,.098,.879),(-.284,.096,.876)]:
            rod('Leather rivet',(x,s*(w-.01),z),(x,s*(w+.002),z),.004,'brass')
    return moving, rear_cable, lower, upper
