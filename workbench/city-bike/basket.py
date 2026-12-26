"""Flared rattan basket and fork-mounted carrier. Coordinates in metres."""
from math import cos, sin, pi
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modeling-knowledge"))
import mk_lib as mk


def _wall(u, t, offset=0):
    # Each quadrant covers half a long side, a quarter circle and half a short side.
    a, b = .068, .113
    radius = .037 + .026*t + offset
    quadrant, f = divmod(u % 64, 16)
    if quadrant % 2:
        f = 16 - f
    theta = max(0, min(1, (f-7)/5)) * pi/2
    x = a*min(1, (16-f)/4) + radius*cos(theta)
    y = b*min(1, f/7) + radius*sin(theta)
    return (.58 + (-x if quadrant in (1, 2) else x),
            -y if quadrant >= 2 else y, .746 + .216*t)


def build(coll, mat):
    honey = mk.make_material("Rattan • honey", (.55,.289,.104), roughness=.49)
    straw = mk.make_material("Rattan • straw", (.67,.392,.158), roughness=.52)
    toast = mk.make_material("Rattan • toasted", (.32,.126,.041), roughness=.47)

    def bundle(name, material, radius, paths, closed=False, resolution=1):
        data = bpy.data.curves.new("Basket / "+name, "CURVE")
        data.dimensions = '3D'
        data.bevel_depth = radius
        data.bevel_resolution = resolution
        data.use_fill_caps = True
        data.materials.append(material)
        obj = bpy.data.objects.new(data.name, data)
        coll.objects.link(obj)
        for path in paths:
            points = list(path)
            spline = data.splines.new('POLY')
            spline.points.add(len(points)-1)
            spline.points.foreach_set("co", [v for p in points for v in (*p, 1)])
            spline.use_cyclic_u = closed
            spline.use_smooth = True

    base = mk.prism_from_profile("Basket / ash floor",
        mk.rounded_rect_profile(.211,.301,.037,cx=.58), .008, coll, honey,
        z0=.742, smooth=False)
    mk.add_bevel(base, width=.002, segments=3, apply=False)
    bundle("Stakes", straw, .0026,
           [(_wall(i,0), _wall(i,1)) for i in range(64)])
    # Each double course passes alternately inside and outside successive stakes.
    courses = {honey: [], straw: [], toast: []}
    for row in range(20):
        color = toast if row in (1,17,18) else straw if row%3==0 else honey
        for dz in (-.0022,.0022):
            t = (.013+.010*row+dz)/.216
            courses[color].append([_wall(i/6,t,.005*cos(pi*(i/6+row)))
                                   for i in range(384)])
    for material, paths in courses.items():
        bundle(material.name, material, .0021, paths, True, 0)
    bundle("Wales", toast, .0067,
           [[_wall(i/2,t) for i in range(128)] for t in (0,1)], True, 3)
    wraps = []
    for i in range(64):
        for shift in (-.075,.075):
            loop = []
            for j in range(16):
                angle = j*pi/8
                x,y,z = _wall(i+shift+.13*sin(angle), 1, .007*cos(angle))
                loop.append((x,y,z+.007*sin(angle)))
            wraps.append(loop)
    bundle("Rim lashings", straw, .00115, wraps, True)

    bundle("Platform", mat["pine"], .005,
           [[(x,y,.738) for x,y in mk.rounded_rect_profile(.221,.162,.026,cx=.58)]],
           True, 3)
    for s in (-1,1):
        foot = (.54,.056*s,.335)
        bundle("Fork stays", mat["steel"], .0035,
               [[foot,(x,.081*s,.738)] for x in (.5,.66)], resolution=2)
        bundle("Crown brace", mat["pine"], .005,
               [[(.396,.012*s,.712),(.47,.057*s,.738)]], resolution=2)
        bundle("Upper brace", mat["steel"], .004,
               [[(.341,.011*s,.88),(.39,.063*s,.88),(.458,.063*s,.88)]],
               resolution=2)
        bundle("Mounting plate", mat["leather"], .009,
               [[(.466,.063*s,.844),(.457,.063*s,.917)]], resolution=3)
        bundle("Rivets", mat["brass"], .004,
               [[(x-.011,.063*s,z),(x+.011,.063*s,z)]
                for x,z in ((.465,.854),(.458,.907))], resolution=3)
