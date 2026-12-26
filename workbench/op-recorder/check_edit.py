"""Run in a fresh background Blender. Keep the original cup session untouched."""
import json
from pathlib import Path
import sys
import bmesh
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edit_audit
import recorder


def cup(top_only):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=.5, depth=.8)
    obj = bpy.context.object
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    if top_only:
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(obj.data)
        top, = [f for f in bm.faces if f.normal.z > .999]
        top.select_set(True)
        bmesh.update_edit_mesh(obj.data)
    log = recorder.install(audit=edit_audit)
    try:
        bpy.ops.mesh.inset(thickness=.04, depth=0)
        bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={'value':(0,0,-.68)})
    finally:
        recorder.uninstall()
    bpy.ops.object.mode_set(mode='OBJECT')
    assert all(s['ret']==['FINISHED'] for s in log)
    bpy.context.view_layer.update()
    def height(x):
        hit, position, _, _ = obj.ray_cast((x,0,1),(0,0,-1))
        assert hit
        return round(position.z,5)
    result = dict(inset=log[0]['geometry'],extrude=log[1]['geometry'],
                  center=height(0),rim=height(.48))
    assert result['inset']['changed']==top_only
    if top_only:
        assert result['rim']==.4 and result['center']==-.28
    else:
        assert result['rim']==result['center']
    return result


def controls():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_cube_add()
    bpy.ops.object.mode_set(mode='EDIT')
    recorder.CATEGORIES += ('transform',)
    log = recorder.install(audit=edit_audit)
    try:
        bpy.ops.mesh.select_all(action='DESELECT')
        bpy.ops.mesh.bevel(offset=.01,segments=2)
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.transform.translate(value=(0,0,.01))
        bpy.ops.mesh.bevel(offset=.01,segments=2)
    finally:
        recorder.uninstall()
        recorder.CATEGORIES = recorder.CATEGORIES[:-1]
    empty, move, bevel = [s['geometry'] for s in log if 'geometry' in s]
    assert not any(empty['selected']) and not empty['changed']
    assert move['before']==move['after'] and move['changed']
    assert bevel['changed'] and bevel['after'][0]>bevel['before'][0]


if __name__ == "__main__":
    print(json.dumps(dict(original=cup(False),top_only=cup(True))))
    controls()
    print('Edit checks passed')
