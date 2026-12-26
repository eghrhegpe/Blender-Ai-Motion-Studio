"""Linked 670 mm wheelsets. All profile coordinates below are millimetres."""
from math import cos, sin, pi, tau
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modeling-knowledge"))
import mk_lib as mk


def build(coll, mat):
    wheels = []
    for end, x in (("Rear", -.54), ("Front", .54)):
        root = bpy.data.objects.new(end + " wheel", None)
        coll.objects.link(root)
        root.location = (x, 0, .335)
        root.empty_display_size = .045
        wheels.append(root)

    def pair(obj):
        obj.parent = wheels[0]
        twin = obj.copy()
        twin.name = obj.name.replace("Rear", "Front")
        coll.objects.link(twin)
        twin.parent = wheels[1]

    def lathe(name, profile, material, count=256, cream=None):
        # Profile travels across the crown from -Y to +Y and back along the bore.
        n = len(profile)
        verts, faces = [], []
        for i in range(count):
            a = tau * i / count
            verts.extend((r*cos(a)/1000, y/1000, r*sin(a)/1000) for r, y in profile)
            for j in range(n):
                p, q = i*n, (i+1) % count*n
                k = (j+1) % n
                faces.append((p+j, p+k, q+k, q+j))
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(verts, [], faces)
        mesh.materials.append(mat[material])
        if cream:
            mesh.materials.append(mat["cream"])
        for f in mesh.polygons:
            f.use_smooth = True
            if cream and f.index % n in cream:
                f.material_index = 1
        mesh.update()
        obj = bpy.data.objects.new("Rear " + name, mesh)
        coll.objects.link(obj)
        pair(obj)

    # Recessed circumferential grooves, raised shoulder bead and thin black pinstripe.
    half = [(335,0), (334.94,1.5), (334.1,1.8), (334,2.4), (334.84,2.7),
            (334.4,5), (333.8,7), (332.8,7.1), (332.6,7.9), (333.3,8.3),
            (332,11), (330,14), (327,17), (324,19), (321,20.5),
            (319,21.2), (318,21.6), (317,21.6), (313,22), (309,21.6),
            (306,20.8), (305,20.5), (302,19), (299,16.8), (296,13),
            (294,11), (294,0)]
    profile = [(r,-y) for r,y in half[:0:-1]] + half[:-1]
    bands = set()
    for j in (*range(16,20), 21, 22, 23):
        bands.update((26+j, 25-j))
    lathe("Whitewall", profile, "rubber", cream=bands)

    def symmetric(name, half, material, count=256):
        lathe(name, [(r,-y) for r,y in reversed(half)] + half, material, count)

    symmetric("Rolled rim", [(297,11), (297,13), (296,13.7), (295,13.7),
              (294,13), (285,13), (284,12.8), (281,10), (279,5)], "steel")
    symmetric("Hub shell", [(11,19), (12,23), (14,25), (23,26), (24,27),
              (24,29), (23,30), (13,30), (13,34), (12,35), (5,35)], "steel", 96)

    def rod(name, start, end, radius, material, sides=12):
        a, b = Vector(start)/1000, Vector(end)/1000
        pair(mk.cylinder_between("Rear " + name, (a+b)/2, b-a, radius/1000,
                                 (b-a).length, coll, mat[material], n=sides))

    rod("Axle", (0,-67,0), (0,67,0), 5, "steel", 32)
    for s in (-1, 1):
        rod("Bearing", (0,34*s,0), (0,39*s,0), 10, "brass", 48)
        rod("Spacer", (0,39*s,0), (0,50*s,0), 8, "steel", 32)
        rod("Axle nut", (0,56*s,0), (0,65*s,0), 10, "steel", 6)

    # 36 spokes, three-cross lacing, staggered heads on each flange.
    for i in range(36):
        s = (-1)**i
        direction = (-1)**(i//2)
        a = (i+2.5)*tau/36
        b = a + direction*pi/3
        tip = Vector((281*cos(a), 0, 281*sin(a)))
        base = Vector((20*cos(b), s*(28+direction*2), 20*sin(b)))
        rod("Spoke", base, tip, 1.05, "steel")
        rod("Nipple", tip+(base-tip).normalized()*12, tip, 2, "brass")
        rod("Head", (base.x,29*s,base.z), (base.x,31*s,base.z), 2, "steel")
    rod("Valve stem", (255,0,0), (281,0,0), 3, "brass", 24)
    rod("Valve collar", (275,0,0), (280,0,0), 5, "steel", 12)
    rod("Valve cap", (250,0,0), (260,0,0), 4, "rubber", 24)
    return wheels
