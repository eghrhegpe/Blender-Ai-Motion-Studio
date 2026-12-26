"""MORI desk clock. Local profiles in millimetres, dial facing -Y."""
from math import radians, sin, cos
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modeling-knowledge"))
import mk_lib as mk


def build():
    parts = mk.ensure_collection("MORI")
    pine = mk.make_material("Mori Pine", (.021, .123, .092), roughness=.29, coat=.32)
    gold = mk.make_material("Mori Brass", (.75, .445, .158), .82, .29)
    ivory = mk.make_material("Mori Milk", (.94, .818, .613), roughness=.56)
    ink = mk.make_material("Mori Ink", (.012, .032, .026), roughness=.39)
    red = mk.make_material("Mori Vermilion", (.81, .043, .012), roughness=.29)

    def finish(obj, radius):
        if radius:
            mk.add_bevel(obj, radius / 1000, 5, apply=False)
            obj.modifiers.new("Face normals", "WEIGHTED_NORMAL").keep_sharp = True
        return obj

    def plate(name, profile, depth, front, mat, bevel=0, hole=None):
        args = (depth / 1000, parts, mat)
        if hole:
            obj = mk.ring_prism_from_profiles(name, profile, hole, *args)
        else:
            obj = mk.prism_from_profile(name, profile, *args)
        obj.rotation_euler.x = radians(90)
        obj.location = (0, (depth - front) / 1000, .078)
        return finish(obj, bevel)

    def square(size, radius):
        return mk.rounded_rect_profile(size / 1000, size / 1000, radius / 1000, 24)

    plate("Enamel case", square(123, 25.5), 38, 17, pine, .4)
    plate("Rolled lip", square(140, 34), 52, 26, pine, 3.5, square(123, 25.5))
    plate("Brass bezel", square(123, 25.5), 8, 24, gold, .85, square(118, 23))
    plate("Rehaut", square(118, 23), 5, 22, ink, .45, square(116, 22))
    plate("Dial", square(116, 22), 2, 19, ivory, .3)
    for x in (-.044, .044):
        for name, z, width, height, mat in [
                ("Foot", 5.5, 20, 8, gold), ("Felt", .8, 18, 1.6, ink)]:
            profile = mk.rounded_rect_profile(width / 1000, .036, .006)
            foot = mk.prism_from_profile(name, profile, height / 1000, parts, mat)
            foot.location = (x, 0, (z-height/2)/1000)
            finish(foot, .35 if name == "Felt" else 1)

    def label(body, x, z, size, mat, spacing=1):
        font = bpy.data.curves.new(body, 'FONT')
        font.body = body
        font.align_x = font.align_y = 'CENTER'
        font.space_character = spacing
        font.size = size / 1000
        font.extrude = .000045
        font.materials.append(mat)
        obj = bpy.data.objects.new("Dial " + body, font)
        parts.objects.link(obj)
        obj.location = (x / 1000, -.01905, .078 + z / 1000)
        obj.rotation_euler.x = radians(90)

    for i in range(60):
        angle = radians(i * 6)
        major = i % 5 == 0
        length = .005 if major else .0023
        mark = mk.rounded_rect_profile(.00195 if major else .00063, length,
                                       .00025, 3, cy=.054-length/2)
        tick = plate(f"Index {i:02}", mark, .32 if major else .12,
                     19.32 if major else 19.12, gold if major else ink, .05)
        tick.rotation_euler.y = angle
        if major:
            label(str(i//5 or 12), 42*sin(angle), 42*cos(angle), 13, ink)
    label("MORI", 0, 20, 5.6, pine, 1.32)
    label("QUARTZ", 0, -23, 3.2, ink, 1.25)

    scene = bpy.context.scene
    scene.render.fps = 24
    scene.render.fps_base = 1
    scene.frame_start, scene.frame_end = 1, 241

    def animate(hand, period):
        for frame in (1, 241):
            seconds = 10*3600 + 10*60 + 35 + (frame-1)/24
            hand.rotation_euler.y = radians(360 * (seconds % period) / period)
            hand.keyframe_insert(data_path="rotation_euler", index=1, frame=frame)
        for key in hand.animation_data.action.fcurves[0].keyframe_points:
            key.interpolation = 'LINEAR'

    for name, width, length, front, period in [
            ("Hour", 5.4, 29, 20.7, 43200), ("Minute", 3.6, 39, 22, 3600),
            ("Second", .95, 51, 23, 60)]:
        sweep = name == "Second"
        shape = mk.rounded_rect_profile(width/1000, length/1000, width*.00042,
                                        cy=length*.0005)
        hand = plate(name, shape, .43 if sweep else .86, front,
                     red if sweep else ink, .11)
        if sweep:
            tail = mk.rounded_rect_profile(.0016, .016, .0007, cy=-.008)
            detail = plate("Counterweight", tail, .42, front, red, .12)
        else:
            stripe = mk.rounded_rect_profile(.0011, (length-10)/1000, .0005,
                                             cy=(length/2+2)/1000)
            detail = plate(name+" inlay", stripe, .08, front+.08, gold, .025)
        detail.parent = hand
        detail.rotation_euler = (0, 0, 0)
        detail.location = (0, 0, .00001 if sweep else .00086)
        animate(hand, period)

    for name, radius, depth, front, mat in [
            ("Arbor", 2, 4, 23, gold), ("Hub", 3.75, 1.45, 24.45, gold),
            ("Jewel", 1.85, .65, 25.1, red)]:
        finish(mk.cylinder_between(name, (0, (depth/2-front)/1000, .078),
                                   (0, 1, 0), radius/1000, depth/1000,
                                   parts, mat, n=64), .24)
    scene.frame_set(1)
    return parts
