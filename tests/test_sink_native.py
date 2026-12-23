# test-suite: blender order=29
"""Native sink reference: real vertex bevel, open drain, signed thickness and replay."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
from native_replay import export_script
from toolchain import blender_command

with tempfile.TemporaryDirectory() as td:
    tmp=Path(td)
    script=tmp/'replay.py'
    export_script(ROOT/'courses/sink/sink.json',script)
    blender=blender_command()
    subprocess.run([blender,'-b','-t','2','--python-exit-code','1','-P',str(script),
                    '--','--output',str(tmp/'result')],check=True)
    topo=json.loads((tmp/'result/topology.json').read_text())
    # 4 corners x 13 samples -> 52; no polygon multiplication is necessary.
    assert len(topo[6]['v'])==16 and len(topo[6]['f'])==1
    assert len(topo[8]['v'])==52 and len(topo[8]['f'])==1
    assert len(topo[11]['f'])==52 and len(topo[11]['sel'][1])==52
    assert len(topo[34]['v'])==572 and len(topo[34]['f'])==520
    check=tmp/'probe.py'
    check.write_text("""import bpy,bmesh,math
from mathutils.bvhtree import BVHTree
o=next(o for o in bpy.context.scene.objects if o.type=='MESH')
assert [m.type for m in o.modifiers]==['SOLIDIFY']
assert abs(o.modifiers[0].thickness-.0012)<1e-7
base=[o.matrix_world@v.co for v in o.data.vertices];z=min(v.z for v in base)
ring=[v for v in base if abs(v.z-z)<1e-6]
assert len(ring)==52
assert max(abs(math.hypot(v.x,v.y)-.045) for v in ring)<.0001
angles=sorted(math.atan2(v.y,v.x)%(2*math.pi) for v in ring)
gaps=[b-a for a,b in zip(angles,angles[1:]+[angles[0]+2*math.pi])]
print('Largest drain angular gap (deg)',math.degrees(max(gaps)))
assert math.degrees(max(gaps))<15
g=bpy.context.evaluated_depsgraph_get()
e=o.evaluated_get(g);m=e.to_mesh();m.calc_loop_triangles()
bm=bmesh.new();bm.from_mesh(m)
assert all(e.is_manifold for e in bm.edges)
assert len(bm.verts)-len(bm.edges)+len(bm.faces)==0
bm.free()
v=[e.matrix_world@q.co for q in m.vertices];t=[tuple(f.vertices) for f in m.loop_triangles]
b=BVHTree.FromPolygons(v,t,all_triangles=True)
assert b.ray_cast((0,0,1),(0,0,-1))[0] is None
assert b.ray_cast((.14,0,1),(0,0,-1))[0] is not None
e.to_mesh_clear()
print('Sink native geometry PASS')
""",encoding='utf8')
    subprocess.run([blender,'-b',str(tmp/'result/model.blend'),'-t','1','--python-exit-code','1',
                    '-P',str(check)],check=True)
    # Reject malformed and empty selected-vertex invocations through the real compiler/executor.
    for name,ops,needle in [
        ('bad-mode',['PLANE','TAB','PRE','BEVEL 0.025 12 VERT','EXIT'],'Select vertex mode'),
        ('bad-selection',['PLANE','TAB','DESEL','BEVEL 0.025 12 VERT','EXIT'],'Select vertices before BEVEL VERT'),
        ('bad-token',['PLANE','TAB','BEVEL 0.025 12 BAD','EXIT'],'Invalid step'),
        ('bad-subdivide',['PLANE','TAB','PRE','SUBDIVIDE 9','EXIT'],'Select edges before SUBDIVIDE'),
    ]:
        src=tmp/(name+'.json')
        src.write_text(json.dumps(dict(title=name,chapters=[dict(title=name,steps=[dict(cmd=c,title=c) for c in ops])])))
        path=tmp/(name+'.py');export_script(src,path)
        trial=subprocess.run([blender,'-b','-t','1','--python-exit-code','1','-P',str(path),'--',
                              '--output',str(tmp/(name+'-out'))],capture_output=True,text=True)
        assert trial.returncode and needle in trial.stdout+trial.stderr,(name,trial.stdout,trial.stderr)
print('Sink native tests PASS')
