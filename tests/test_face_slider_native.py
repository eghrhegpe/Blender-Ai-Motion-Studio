# test-suite: blender order=26
"""Exercise the real Blender shape-key setter, depsgraph and save/reopen.

No avatar, rendering, Pillow or VRM plug-in required.
"""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import find_blender

CODE = r"""
import bpy, numpy as np, sys
sys.path.insert(0, PROBE_DIR)
import probe_face_sliders as s
mesh=bpy.data.meshes.new("face-slider-fixture")
mesh.from_pydata([(0,0,0), (1,0,0), (0,1,0)], [], [(0,1,2)])
face=bpy.data.objects.new("Face",mesh)
bpy.context.collection.objects.link(face)
face.shape_key_add(name="Basis")
base=s.world_verts(face)
deltas={}
for i,name in enumerate((*s.FACE_KEY_UNITS, *s.EYE_KEY_UNITS)):
    d=np.zeros_like(base)
    d[i%3,i%3]=.001*(i+1)
    s.add_key(face,name,base+d)
    deltas[name]=d

def check(face, values):
    expected=base+sum((deltas[k]*v for k,v in values.items()), np.zeros_like(base))
    return s.check_native_preset(face,values,expected)[1]

for p in (*s.FACE_PRESETS.values(), *s.EYE_PRESETS.values()):
    assert check(face,p)<0.005
assert check(face,{**s.FACE_PRESETS["SharpV"],**s.EYE_PRESETS["BigRound"]})<0.005
# Destroy the range to reproduce the original defect; do not silently clamp.
key=face.data.shape_keys.key_blocks["FaceJawWidth"]
key.slider_min=0
try: check(face,{"FaceJawWidth":-1.6})
except ValueError as e: assert "Blender retained" in str(e)
else: raise AssertionError("clamped negative value went unnoticed")
key.slider_min=s.slider_bounds("FaceJawWidth")[0]
try: s.check_native_preset(face,{"FaceJawWidth":-1.6},base)
except ValueError as e: assert "Native preset differs" in str(e)
else: raise AssertionError("wrong mesh prediction went unnoticed")
s.set_key_values(face,{})
bpy.ops.wm.save_as_mainfile(filepath=BLEND)
bpy.ops.wm.open_mainfile(filepath=BLEND)
face=bpy.data.objects["Face"]
for p in (*s.EYE_PRESETS.values(), *s.FACE_PRESETS.values(), {}):
    assert check(face,p)<0.005
print("FACE_SLIDER_NATIVE_OK")
"""


def main():
    with TemporaryDirectory(prefix="face-slider-native-") as tmp:
        script = f"PROBE_DIR={str(ROOT / 'workbench/r-experiments')!r}\nBLEND={str(Path(tmp)/'fixture.blend')!r}\n" + CODE
        subprocess.run([str(find_blender()), "-b", "-t", "2", "--factory-startup",
                        "--python-exit-code", "1", "--python-expr", script],
                       check=True, timeout=120)


if __name__ == "__main__":
    main()
