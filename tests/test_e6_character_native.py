# test-suite: blender order=28
"""Real Blender synthetic test: LBS body, DQS garments, editable save/reopen.

No Anny dependency or rendering; this tests native mode semantics, not clearance.
"""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import find_blender


def main():
    blender = find_blender()
    with TemporaryDirectory(prefix="e6-native-") as tmp:
        tmp = Path(tmp)
        v = np.array([[1., 0., 0.], [1., .2, 0.], [1., 0., .2]])
        faces = np.array([[0, 1, 2]])
        ids = np.tile([0, 1], (len(v), 1))
        w = np.full((len(v), 2), .5)
        rest = np.repeat(np.eye(4)[None], 2, axis=0)
        pose = rest.copy()
        pose[1, :3, :3] = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]
        lbs = (v + v @ pose[1, :3, :3].T) / 2
        a = np.sqrt(.5)
        dqs = v @ np.array([[a, a, 0], [-a, a, 0], [0, 0, 1]])
        data = dict(names=np.array(["fixed", "rotated"]), parents=np.array([-1, -1]),
                    rest=rest, pose=pose, body_v=v, body_tris=faces,
                    body_w_idx=ids, body_w_val=w, body_S=lbs)
        for k in ("sockR", "sockL", "bootR", "bootL", "skirt"):
            data.update({k+"_V": v, k+"_F": faces, k+"_w_idx": ids,
                         k+"_w_val": w, k+"_S": dqs, k+"_fmat": np.array([0])})
        npz = tmp / "fixture.npz"
        np.savez(npz, **data)
        blend = tmp / "character.blend"
        cmd = [str(blender), "-b", "-t", "2", "--factory-startup", "--python-exit-code", "1"]
        subprocess.run(cmd + ["-P", str(ROOT / "workbench/body-gt/e6_blender_character.py"),
                             "--", "--npz", str(npz), "--out", str(tmp),
                             "--no-render", "--save-blend", str(blend)], check=True, timeout=120)
        report = json.loads((tmp / "e6_character_blender.json").read_text())
        assert report["body_skin"] == "LBS", report
        assert report["body_eval_vs_stored_mm"] < .01, report
        assert all(v < .01 for v in report["eval_vs_stored_mm"].values()), report
        assert not report["shots"] and blend.is_file(), report
        code = """import bpy
import numpy as np
from mathutils import Quaternion
from pathlib import Path
z=np.load({npz!r})
def evaluated(name):
    obj=bpy.data.objects[name]
    e=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m=e.to_mesh()
    try: return np.array([tuple(e.matrix_world @ v.co) for v in m.vertices])
    finally: e.to_mesh_clear()
assert not bpy.data.objects['Body'].modifiers['Armature'].use_deform_preserve_volume
assert bpy.data.objects['sockR'].modifiers['Armature'].use_deform_preserve_volume
np.testing.assert_allclose(evaluated('Body'), z['body_S'], atol=1e-6)
np.testing.assert_allclose(evaluated('sockR'), z['sockR_S'], atol=1e-6)
assert np.max(np.linalg.norm(evaluated('Body')-evaluated('sockR'),axis=1))>.1
rig=bpy.data.objects['Rig']
rig.pose.bones['rotated'].rotation_mode='QUATERNION'
rig.pose.bones['rotated'].rotation_quaternion=Quaternion()
bpy.context.view_layer.update()
np.testing.assert_allclose(evaluated('Body'), z['body_v'], atol=1e-6)
np.testing.assert_allclose(evaluated('sockR'), z['sockR_V'], atol=1e-6)
print('E6 native scene save/reopen and editing PASS')
""".format(npz=str(npz))
        subprocess.run([str(blender), "-b", str(blend), "-t", "2", "--python-exit-code", "1", "--python-expr", code], check=True, timeout=120)


if __name__ == "__main__":
    main()
