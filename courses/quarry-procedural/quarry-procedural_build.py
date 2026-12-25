"""Terrain plus thousands of small parts - the shape of asset those videos build.

Every part is its own step and its own object, so this is also the test of whether
the recorder scales with the *number of parts*, not just the number of faces:
what used to be `[p for p in self.parts if p.dirty]` and a full totals recompute
per step becomes O(1) once the dirty queue and running totals are in place.

Run: PARTS=2674 SIDE=300 blender -b --factory-startup --python native/make_heavy_film.py
"""

import math
import os
import random

import bmesh
import bpy
from mathutils import Euler, Vector

PARTS = int(os.environ.get("PARTS", "2674"))
SIDE = int(os.environ.get("SIDE", "300"))
SPREAD = float(os.environ.get("SPREAD", "12.0"))


def height(x, y):
    return (0.34 * math.sin(x * 0.55) * math.cos(y * 0.47)
            + 0.15 * math.sin(x * 1.7 + 1.1)
            + 0.11 * math.cos(y * 2.1 + 0.4))


def terrain(nb, side, size):
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=side, y_segments=side, size=size / 2)
    bm.verts.ensure_lookup_table()
    for vertex in bm.verts:
        vertex.co.z = height(vertex.co.x, vertex.co.y)
    part = nb.part(bm, "Terrain", loc=(0, 0, 0))
    nb.created(part, bm.faces[:])
    nb.seal(part)               # never edited again
    return part


def rock(nb, rng, x, y, z):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    size = 0.10 + rng.random() * 0.18
    part = nb.part(bm, "Rock", loc=(x, y, z + size * 0.34),
                   rot=(rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2),
                        rng.random() * 1.6),
                   scale=(size, size * rng.uniform(0.7, 1.1), size * 0.72))
    nb.created(part, bm.faces[:])
    nb.seal(part)


def tower(nb, rng, x, y, z):
    bm = bmesh.new()
    radius = 0.035 + rng.random() * 0.055
    depth = 0.25 + rng.random() * 0.75
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False,
                          segments=8 + int(rng.random() * 6),
                          radius1=radius, radius2=radius * 0.72, depth=depth)
    part = nb.part(bm, "Tower", loc=(x, y, z + depth * 0.5),
                   rot=(0, 0, rng.random() * 3.0))
    nb.created(part, bm.faces[:])
    nb.seal(part)


def slab(nb, rng, x, y, z):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    part = nb.part(bm, "Slab", loc=(x, y, z + 0.012),
                   rot=(0, 0, rng.random() * 1.6),
                   scale=(rng.uniform(0.16, 0.42), rng.uniform(0.10, 0.26), 0.024))
    nb.created(part, bm.faces[:])
    nb.seal(part)


def build(nb):
    with nb.step("terrain"):
        terrain(nb, SIDE, SPREAD)
    rng = random.Random(11)
    for index in range(PARTS):
        with nb.step("part%04d" % index):
            angle = rng.random() * math.tau
            radius = math.sqrt(rng.random()) * SPREAD * 0.46
            x, y = radius * math.cos(angle), radius * math.sin(angle)
            z = height(x, y)
            kind = index % 3
            if kind == 0:
                rock(nb, rng, x, y, z)
            elif kind == 1:
                tower(nb, rng, x, y, z)
            else:
                slab(nb, rng, x, y, z)