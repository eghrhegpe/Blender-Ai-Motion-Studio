"""Fixed-camera native Blender evidence for the baseline and adapted skirt.

Uses the same Workbench approach as tools/render_evidence.py, but retains
original face material colors and uses common skirt-specific camera framing.
"""
import argparse
import math
import sys
from pathlib import Path
import bpy
from mathutils import Vector


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--fit", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ortho-scale", type=float, default=.68)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    if not math.isfinite(args.ortho_scale) or args.ortho_scale <= 0:
        parser.error("ortho-scale must be positive and finite")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    for label, path in (("baseline", args.baseline), ("fit", args.fit)):
        bpy.ops.wm.open_mainfile(filepath=str(path.resolve(strict=True)))
        sc = bpy.context.scene
        sc.render.engine = "BLENDER_WORKBENCH"
        sh = sc.display.shading
        sh.light = "STUDIO"
        sh.color_type = "MATERIAL"
        sh.show_shadows = True
        sh.show_cavity = True
        sh.cavity_type = "BOTH"
        sh.show_object_outline = True
        sc.display.render_aa = "8"
        sc.render.resolution_x = 540
        sc.render.resolution_y = 540
        sc.render.resolution_percentage = 100
        sc.render.image_settings.file_format = "PNG"
        sc.display.shading.background_type = "WORLD"
        sc.render.film_transparent = False
        if not sc.world:
            sc.world = bpy.data.worlds.new("Evidence world")
        sc.world.color = (0.09, 0.09, 0.09)
        data = bpy.data.cameras.new("Fit evidence camera")
        cam = bpy.data.objects.new("Fit evidence camera", data)
        sc.collection.objects.link(cam)
        sc.camera = cam
        data.type = "ORTHO"
        data.ortho_scale = args.ortho_scale
        target = Vector((0, 0, -.19))
        for view, offset in (
            ("front", (0, -1.7, 0)), ("side", (1.7, 0, 0)),
            ("threequarter", (1.35, -1.35, .60)),
        ):
            cam.location = target + Vector(offset)
            cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
            sc.render.filepath = str(out / f"{label}-{view}.png")
            bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
