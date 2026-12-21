"""Independent courses exercise repeated operations, other edge counts and invalid inputs."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

def step(cmd, **kw):
    return dict(cmd=cmd,title=cmd,**kw)

def preview(rows, error=None):
    course=dict(title='验证',chapters=[dict(title='拓扑',steps=rows)])
    source.write_text(json.dumps(course),encoding='utf8')
    res=subprocess.run([sys.executable,'studio.py','preview','probe'],cwd=root,
                       stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if error:
        assert res.returncode and error in res.stdout, res.stdout
        return
    if res.returncode:
        raise RuntimeError(res.stdout.decode(errors='replace'))
    return json.loads((root/'build/probe/preview/output/probe/topology.json').read_bytes())

with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    source=root/'courses/probe/probe.json'
    source.parent.mkdir(parents=True)
    shutil.copy2(Path(__file__).with_name('studio.py'),root)
    shutil.copytree(Path(__file__).with_name('engine'),root/'engine',ignore=shutil.ignore_patterns('__pycache__'))
    # EXIT must dispatch outside the BMesh edit handler and persist Object Mode.
    topo = preview([step('ADD'), step('TAB'), step('FACE', normal='+Z'), step('EXIT')])
    assert list(map(len, topo[2]['sel'])) == [4, 4, 1] and topo[3] is None
    blender = shutil.which('blender') or 'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe'
    subprocess.run([blender, '-b', '--factory-startup', root/'build/probe/preview/output/probe/model.blend',
                    '--python-exit-code', '1', '--python-expr',
                    "import bpy; o=bpy.context.object; m=o.data; "
                    "assert o.mode=='OBJECT' and not m.is_editmode and not m.validate(); "
                    "assert (len(m.vertices),len(m.edges),len(m.polygons))==(8,12,6)"], check=True)
    # A translated sixteen-sided body, with the cut before the inset.
    rows=[step('CYL',vertices=16),step('G Z 2'),step('TAB'),step('PRE'),
          step('CUT',axis='Z',near=[0,-1,0]),step('FACE',normal='+Z'),
          step('I 0.2'),step('PRE'),step('LOOP',near=[.195,-.981,1]),
          step('BEVEL 0.08 2'),step('EXIT'),
          step('ADD'),step('TAB'),step('EDGE',near=[0,-1,1]),
          step('BEVEL 0.15 5'),step('EXIT')]
    t=preview(rows)
    for idx,z in [(4,2),(8,3)]:
        assert len(t[idx]['sel'][1])==16
        assert all(abs(t[idx]['v'][j][2]-z)<1e-5 for j in t[idx]['sel'][0])
    assert len(t[9]['f'])-len(t[8]['f'])==32
    assert len(t[13]['sel'][1])==1 and len(t[14]['f'])==11
    assert t[13]['target']==[0,-1,1]
    # Repeat a cut on one mesh. The second seed belongs to the upper half.
    t=preview([step('ADD'),step('TAB'),step('PRE'),step('CUT',axis='Z',near=[1,-1,0]),
               step('CUT',axis='Z',near=[1,-1,.5]),step('EXIT')])
    for idx,z in [(3,0),(4,.5)]:
        assert len(t[idx]['sel'][1])==4
        assert all(abs(t[idx]['v'][j][2]-z)<1e-5 for j in t[idx]['sel'][0])
    preview([step('ADD'),step('TAB'),step('PRE'),step('BEVEL 0.1 2'),step('EXIT')],b'Select edges before BEVEL')
    preview([step('ADD'),step('CUT',axis='X')],b'Check edit mode')
    preview([step('ADD'),step('TAB'),step('PRE'),step('CUT',axis='Z',near=[-1,1,0]),step('EXIT')],b'Hidden target')
    print('16-edge loop, single edge, repeated cuts and failure controls OK')
