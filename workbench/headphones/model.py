"""NAGI portable stereo headphones. Design dimensions in mm, Blender units in m."""
from pathlib import Path
import sys
from math import pi, sin, cos, tan, copysign
import bpy
from mathutils import Vector

wb = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(wb / d) for d in ("", "modeling-knowledge", "curve-knowledge")]
import mk_lib as mk
import curve_lib as cv
import materials


def metres(xyz):
    return tuple(v * .001 for v in xyz)


def build():
    parts = bpy.data.collections.new("NAGI Headphones")
    bpy.context.scene.collection.children.link(parts)
    profiles = bpy.data.collections.new("NAGI Sections")
    parts.children.link(profiles)
    profiles.hide_render = profiles.hide_viewport = True
    pine = mk.make_material("Nagi | Pine enamel", (.024,.155,.121), .24,.25,.38)
    gold = mk.make_material("Nagi | Satin brass", (.83,.50,.19), .86,.28)
    ink = mk.make_material("Nagi | Bakelite", (.012,.024,.022), .16,.33)
    cream = mk.make_material("Nagi | Vanilla leather", (.84,.68,.47), roughness=.49,
                             bump_scale=145, bump_strength=.16, bump_distance=.00007)
    red = mk.make_material("Nagi | Persimmon", (.76,.145,.048), .21,.29,.3)
    felt = materials.fabric("Nagi | Speaker cloth", (.036,.045,.038))
    sections = {}

    def sweep(name, mat, path, width, depth, rotation, origin=(0,0,0),
              parent=None, radius=None, soft=False, taper=None):
        key = width, depth, soft
        if key not in sections:
            section = cv.make_profile_object(name+" section", profiles, "ribbon",
                width*.001, depth*.001, n=48, location=(0,0,0))
            if soft:
                for i, p in enumerate(section.data.splines[0].points):
                    a = i*pi/24
                    p.co = (*(copysign(abs(t)**.79,t)*d*.0005
                              for t,d in [(cos(a),width),(sin(a),depth)]),0,1)
            sections[key] = section
        obj = cv.build_curve_sweep(name, parts, mat, points=list(map(metres,path)),
            width_mm=width, thickness_mm=depth, profile_object=sections[key],
            profiles_coll=profiles, cyclic=radius is not None, radius_keys=taper)
        if radius:
            # Exact circular arc tangents also across the cyclic closing segment.
            for p in obj.data.splines[0].bezier_points:
                delta = Vector((-p.co.y,p.co.x,0))*(4/3*tan(pi/(2*len(path))))
                p.handle_left, p.handle_right = p.co-delta, p.co+delta
        obj.parent = parent
        obj.location = metres(origin)
        obj.rotation_euler = rotation
        return obj

    def finish(obj, bevel, parent):
        obj.parent = parent
        if bevel:
            mk.add_bevel(obj, bevel*.001, 5, apply=False)
            obj.modifiers.new("Polished flats","WEIGHTED_NORMAL")
        return obj

    def block(name, mat, pos, size, bevel, parent=None):
        w,d,h = metres(size)
        shape = mk.rounded_rect_profile(w,d,min(w*.48,d*.48,.003))
        obj = mk.prism_from_profile(name,shape,h,parts,mat,z0=-h/2)
        obj.location = metres(pos)
        return finish(obj,bevel,parent)

    for r, y, w, d, mat, name in [
        (94,0,4,25,pine,"Spring bow"), (88,0,10,28,cream,"Crown pad"),
        (94,-12.4,1.3,1.3,gold,"Front welt"), (94,12.4,1.3,1.3,gold,"Rear welt")]:
        path = [(r*sin(k*pi/24),141+r*cos(k*pi/24),0) for k in range(-12,13)]
        sweep(name,mat,path,w,d,(pi/2,0,0),(0,y,0),
              taper=[.68,.74,.86,.95]+[1]*17+[.95,.86,.74,.68])

    for s, side in [(1,"L"),(-1,"R")]:
        slide = bpy.data.objects.new("Slide."+side,None)
        parts.objects.link(slide)
        slide.empty_display_size = .008
        slide.location = (s*.094,0,0)
        slide.lock_location = (True,True,False)
        limit = slide.constraints.new("LIMIT_LOCATION")
        limit.owner_space = "LOCAL"
        limit.use_min_z = limit.use_max_z = limit.use_transform_limit = True
        limit.min_z, limit.max_z = -.025,0
        for f,z in [(1,0),(49,-.025),(97,0)]:
            slide.location.z = z
            slide.keyframe_insert(data_path="location",index=2,frame=f)

        def disc(name,mat,x,r,h,b=.3,y=0,z=55,parent=slide):
            obj = mk.cylinder_between(name+"."+side,metres((s*x,y,z)),(s,0,0),
                r*.001,h*.001,parts,mat,n=128 if r>10 else 40)
            return finish(obj,b,parent)

        # Leave a through slot for the 4 x 15 mm tongue. The guide starts
        # below the bow so the tongue can retract without entering the spring.
        slot = mk.rounded_rect_profile(.0048, .0158, .002)
        for name, mat, w, d, low, high in [
                ("Guide", pine, .012, .023, .114, .1475),
                ("Ferrule", gold, .0122, .0232, .111, .114)]:
            outer = mk.rounded_rect_profile(w, d, .003)
            sleeve = mk.ring_prism_from_profiles(name+"."+side, outer, slot,
                high-low, parts, mat, z0=low)
            sleeve.location.x = s*.094
            finish(sleeve, .45, None)
        disc("Locator",gold,100,5,1,.35,z=133,parent=None)
        disc("Inlay",red if s<0 else ink,100.5,3.6,.6,.22,z=133,parent=None)
        block("Tongue."+side,gold,(0,0,122.5),(4,15,35),1,slide)
        block("Fork heel."+side,ink,(0,0,105),(10,20,9),1.8,slide)
        path = [(48*sin(i*pi/24),48*cos(i*pi/24),0) for i in range(-12,13)]
        sweep("Stirrup."+side,gold,path,4.2,8,(pi/2,0,pi/2),(0,0,55),slide)
        for t in [-1,1]:
            for y,r,h,mat in [(45,5,7,ink),(49,6,3,pine),(51,3.3,1.6,gold)]:
                pivot = mk.cylinder_between("Pivot."+side,metres((0,t*y,55)),
                    (0,1,0),r*.001,h*.001,parts,mat,n=48)
                finish(pivot,.45,slide)

        circle = [(32*cos(i*pi/4),32*sin(i*pi/4),0) for i in range(8)]
        sweep("Cushion."+side,cream,circle,23,23,(0,pi/2,0),
              (-21*s,0,55),slide,radius=32,soft=True)
        disc("Diaphragm",felt,-10.5,25,2)
        disc("Baffle",ink,-9,43,5,1.4)
        disc("Binding",gold,-6,43.3,1.5,.5)
        disc("Cup",pine,2,43,16,5)
        disc("Dial rim",gold,10,35,2.5,1)
        disc("Dial",pine,11,33.7,2,.8)
        disc("Inner rim",gold,12,26,1.4,.6)
        disc("Screen",ink,12.6,24.9,1,.4)
        disc("Setting sun",red,13.2,10,1,.4,z=62)
        # Raised brass slats form the sea below the sun.
        for i in range(6):
            z = 54-i*3.5
            width = 2*(24.8**2-(55-z)**2)**.5
            block("Wave."+side,gold if i==0 else pine,(s*13.9,0,z),
                  (1.8,width,2.15),.55,slide)
        for i in range(12):
            a = i*pi/6
            disc("Index",gold,12,1 if i%3==0 else .54,.65,.2,
                 y=29.8*cos(a),z=55+29.8*sin(a))
    bpy.context.view_layer.update()
    return parts
