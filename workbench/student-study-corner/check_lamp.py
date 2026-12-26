"""Run on the saved study corner with Blender --python-exit-code 1."""
import sys
from pathlib import Path
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modeling-knowledge"))
from mk_lib import exact_intersections

scene = bpy.context.scene
objects = scene.objects
base, elbow, head = [objects["Lamp · hinge " + key] for key in ("base", "elbow", "head")]
bulb = objects["Lamp · opal bulb"]
light = objects["Desk lamp · warm practical"]
shade = objects["Lamp · bell"]


def position(obj):
    return obj.matrix_world.translation.copy()


scene.frame_set(214)
parts = (base, elbow, head, bulb, light)
rest = [position(obj) for obj in parts]
for frame in range(214, 263):
    scene.frame_set(frame)
    points = [position(obj) for obj in parts]
    assert (points[0] - rest[0]).length < 1e-6
    for i in range(1, len(parts)):
        assert abs((points[i] - points[i-1]).length - (rest[i] - rest[i-1]).length) < 1e-6
    assert (position(shade) - position(head)).length < 1e-6
    assert (shade.matrix_world.inverted() @ position(light)).xy.length < 1e-6
    assert not exact_intersections(shade, objects["Desk · top"], limit=1)["pairs_exact"]
    if frame == 238:
        reach = (points[2] - rest[2]).length
        assert reach > .05
error = max((a-b).length for a,b in zip(points, rest))
assert error < 1e-6
print(f"49 samples, head displacement {reach*1000:.1f} mm, return error {error:.3g} m")
