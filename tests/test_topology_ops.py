# test-suite: blender order=2
"""TDD controls for FILL / DELETE_FACE and the geometry-intent expect fields."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from toolchain import blender_command


def step(cmd, **kw):
    return dict(cmd=cmd, title=cmd, **kw)


def run_preview(root, rows, error=None, **chapter):
    source = root / 'courses/probe/probe.json'
    course = dict(title='验证', chapters=[dict(title='拓扑', steps=rows, **chapter)])
    source.write_text(json.dumps(course), encoding='utf8')
    res = subprocess.run([sys.executable, 'studio.py', 'preview', 'probe'], cwd=root,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if error:
        needle = error.encode() if isinstance(error, str) else error
        assert res.returncode and needle in res.stdout, res.stdout
        return None
    if res.returncode:
        raise RuntimeError(res.stdout.decode(errors='replace'))
    out = root / 'build/probe/preview/output/probe'
    return (json.loads((out / 'topology.json').read_bytes()),
            json.loads((out / 'wire.json').read_bytes()),
            json.loads((out / 'mesh.json').read_bytes()))


def model_probe(root, expression):
    blender = blender_command()
    subprocess.run([blender, '-b', '--factory-startup',
                    root / 'build/probe/preview/output/probe/model.blend',
                    '--python-exit-code', '1', '--python-expr', expression], check=True)


with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    source = root / 'courses/probe/probe.json'
    source.parent.mkdir(parents=True)
    shutil.copy2(Path(__file__).resolve().parents[1] / 'studio.py', root)
    shutil.copytree(Path(__file__).resolve().parents[1] / 'engine', root / 'engine',
                    ignore=shutil.ignore_patterns('__pycache__'))

    # DELETE_FACE removes only the selected face: vertices and edges stay, the rim becomes the selection.
    topo, _, _ = run_preview(root, [
        step('CYL', object='Body'), step('TAB'), step('FACE', normal='+Z'),
        step('DELETE_FACE'), step('EXIT')])
    before, after = topo[2], topo[3]
    assert len(before['sel'][2]) == 1 and before['f'][before['sel'][2][0]]
    assert len(after['f']) == len(before['f']) - 1
    assert len(after['v']) == len(before['v']) and len(after['e']) == len(before['e'])
    assert after['mode'] == 'EDGE' and len(after['sel'][1]) == 32
    model_probe(root,
                "import bpy,bmesh; o=bpy.context.object; bm=bmesh.new(); bm.from_mesh(o.data); "
                "assert (len(bm.verts),len(bm.edges),len(bm.faces))==(64,96,33); "
                "assert sum(e.is_boundary for e in bm.edges)==32; bm.free()")

    # FILL closes a selected boundary loop with one n-gon; the result is a closed manifold.
    topo, _, _ = run_preview(root, [
        step('CYL', object='Body'), step('TAB'), step('FACE', normal='+Z'),
        step('DELETE_FACE'), step('LOOP', boundary=True, near=[1, 0, 1], expect={'edges': 32}),
        step('FILL'), step('EXIT')])
    before, after = topo[4], topo[5]
    assert len(after['f']) == len(before['f']) + 1
    assert len(after['v']) == len(before['v']) and len(after['e']) == len(before['e'])
    assert len(after['f'][-1]) == 32, 'FILL should create a single 32-gon, not a triangle fan'
    model_probe(root,
                "import bpy,bmesh; o=bpy.context.object; bm=bmesh.new(); bm.from_mesh(o.data); "
                "assert (len(bm.verts),len(bm.edges),len(bm.faces))==(64,96,34); "
                "assert sum(not (e.is_manifold or e.is_boundary) for e in bm.edges)==0; "
                "assert sum(e.is_boundary for e in bm.edges)==0; "
                "top=[f for f in bm.faces if len(f.verts)==32 and f.calc_center_median().z>0]; "
                "assert len(top)==1 and top[0].normal.z > 0.99; bm.free()")

    # Invalid uses fail loudly before Blender can guess a face or close an open chain.
    run_preview(root, [step('CIRC'), step('FILL')], b'Check edit mode before FILL')
    run_preview(root, [step('CYL'), step('DELETE_FACE')], b'Check edit mode before DELETE_FACE')
    run_preview(root, [step('CIRC'), step('TAB'), step('PRE'), step('EDGE', near=[1, 0, 0]),
                       step('FILL'), step('EXIT')], b'Select a closed boundary loop before FILL')
    run_preview(root, [step('CYL'), step('TAB'), step('PRE'), step('DELETE_FACE'), step('EXIT')],
                b'Select faces before DELETE_FACE')
    run_preview(root, [step('CIRC'), step('TAB'), step('CLEAR'), step('FILL'), step('EXIT')],
                b'Select a closed boundary loop before FILL')

    # Chapter expect.modifiers compares the exact modifier stack type order at the chapter end.
    run_preview(root, [step('CYL', object='Body'), step('SOLID 0.02 -1'), step('SUB 1')],
                expect={'Body': {'modifiers': ['SOLIDIFY', 'SUBSURF']}})
    topo, _, _ = run_preview(root, [step('CYL', object='Body'), step('SOLID 0.02 -1'),
                                    step('SUB 1'), step('MODUP')],
                             expect={'Body': {'modifiers': ['SUBSURF', 'SOLIDIFY']}})
    run_preview(root, [step('CYL', object='Body'), step('SOLID 0.02 -1'), step('SUB 1'),
                       step('MODUP')], b'Chapter 1 Body modifiers',
                expect={'Body': {'modifiers': ['SOLIDIFY', 'SUBSURF']}})
    run_preview(root, [step('CYL', object='Body')], expect={'Body': {'modifiers': []}})
    # Chapter expect.rays casts against the evaluated world-space triangles.
    run_preview(root, [step('ADD', object='Box')],
                expect={'Box': {'rays': [
                    {'name': '顶部', 'from': [0.2, 0.1, 5], 'dir': [0, 0, -1], 'hits': [4, 6]},
                    {'name': '侧面', 'from': [0, 0, 0], 'dir': [1, 0, 0], 'hits': [1]},
                    {'name': '悬空', 'from': [5, 5, 5], 'dir': [0, 0, -1], 'hits': []}]}})
    run_preview(root, [step('ADD', object='Box')], 'Chapter 1 Box ray 顶部 hits [4.0, 6.0] != expected [3.5]',
                expect={'Box': {'rays': [{'name': '顶部', 'from': [0.2, 0.1, 5], 'dir': [0, 0, -1],
                                           'hits': [3.5]}]}})
    run_preview(root, [step('ADD', object='Box')], 'Chapter 1 Box ray 顶部 hits [] != expected [1.0]',
                expect={'Box': {'rays': [{'name': '顶部', 'from': [5, 5, 5], 'dir': [0, 0, -1],
                                           'hits': [1]}]}})
    run_preview(root, [step('ADD', object='Box')], b'Invalid chapter 1 expect',
                expect={'Box': {'rays': [{'from': [0, 0, 5], 'dir': [0, 0, 0], 'hits': [4]}]}})
    run_preview(root, [step('ADD', object='Box')], b'Invalid chapter 1 expect',
                expect={'Box': {'rays': [{'from': [0, 0, 5], 'dir': [0, 0, -1], 'hits': [-1]}]}})
    run_preview(root, [step('ADD', object='Box')], b'Invalid chapter 1 expect',
                expect={'Box': {'rays': [{'from': [0, 0, 5], 'dir': [0, 0, -1], 'hits': [4],
                                           'extra': 1}]}})
    run_preview(root, [step('ADD', object='Box')], b'Invalid chapter 1 expect',
                expect={'Box': {'modifiers': 'SUBSURF'}})
    print('FILL, DELETE_FACE, modifiers stack and ray probes OK')