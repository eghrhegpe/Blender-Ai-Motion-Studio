# test-suite: blender order=1
"""Independent courses exercise repeated operations, other edge counts and invalid inputs."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from toolchain import blender_command
from topology_math import self_intersections as tri_self_intersections
import numpy as np

# Synthetic triangle pairs: a well-formed cube has no overlaps, crossing triangles have one.
cube_pts=np.array([[x,y,z] for x in (0,1) for y in (0,1) for z in (0,1)],float)
cube_tris=np.array([[0,1,3],[0,3,2],[4,6,7],[4,7,5],[0,4,5],[0,5,1],[2,3,7],[2,7,6],[0,2,6],[0,6,4],[1,5,7],[1,7,3]])
assert tri_self_intersections(cube_pts,cube_tris)==0
cross_pts=np.array([[0,0,0],[2,0,0],[0,2,0],[0.5,0.5,-1],[0.5,0.5,1],[1,0.5,0]],float)
cross_tris=np.array([[0,1,2],[3,4,5]])
assert tri_self_intersections(cross_pts,cross_tris)==1
# Coplanar but disjoint triangles must not be reported as intersecting.
flat_pts=np.array([[0,0,0],[1,0,0],[0,1,0],[2,0,0],[3,0,0],[2,1,0]],float)
assert tri_self_intersections(flat_pts,np.array([[0,1,2],[3,4,5]]))==0
# Winding conflicts: the cube is consistently oriented; flipping one triangle breaks three shared edges.
from topology_math import orientation_conflicts
assert orientation_conflicts(cube_tris)==0
flipped_cube=cube_tris.copy();flipped_cube[0]=flipped_cube[0][[0,2,1]]
assert orientation_conflicts(flipped_cube)==3

def step(cmd, **kw):
    return dict(cmd=cmd,title=cmd,**kw)

def preview(rows, error=None, **chapter):
    course=dict(title='验证',chapters=[dict(title='拓扑',steps=rows,**chapter)])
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
    shutil.copy2(Path(__file__).resolve().parents[1] / 'studio.py',root)
    shutil.copytree(Path(__file__).resolve().parents[1] / 'engine',root/'engine',ignore=shutil.ignore_patterns('__pycache__'))
    # EXIT must dispatch outside the BMesh edit handler and persist Object Mode.
    topo = preview([step('ADD'), step('TAB'), step('FACE', normal='+Z'), step('EXIT')])
    assert list(map(len, topo[2]['sel'])) == [4, 4, 1] and topo[3] is None
    topo = preview([step('ADD'), step('TAB'), step('FACE', normal='+Z', near=[0.5, 0.5, 1]), step('EXIT')])
    assert all(abs(a-b) < 1e-5 for a, b in zip(topo[2]['target'], [.5, .5, 1])), topo[2]['target']
    blender = blender_command()
    subprocess.run([blender, '-b', '--factory-startup', root/'build/probe/preview/output/probe/model.blend',
                    '--python-exit-code', '1', '--python-expr',
                    "import bpy; o=bpy.context.object; m=o.data; "
                    "assert o.mode=='OBJECT' and not m.is_editmode and not m.validate(); "
                    "assert (len(m.vertices),len(m.edges),len(m.polygons))==(8,12,6)"], check=True)
    # Multi-face patch selection, face deletion (open a boundary), and merge-enabled mirror.
    t=preview([step('ADD'),step('TAB'),step('PRE'),step('CUT',axis='X',near=[0,-1,1]),
               step('FACE',near=[[-0.5,0,1],[0.5,0,1]],normal='+Z'),step('DEL'),step('EXIT')])
    assert [len(x) for x in t[4]['sel']]==[6,7,2]
    assert len(t[3]['f'])==10 and len(t[5]['f'])==8 and len(t[5]['v'])==12
    assert t[5]['sel']==[[],[],[]]
    t=preview([step('PLANE'),step('TAB'),step('ALL'),step('S X 0.5'),step('G X 0.5'),step('EXIT'),step('MIRROR 0.002')])
    subprocess.run([blender,'-b','--factory-startup',root/'build/probe/preview/output/probe/model.blend',
                    '--python-exit-code','1','--python-expr',
                    "import bpy; o=bpy.context.object; ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get()); m=ev.to_mesh(); "
                    "assert (len(m.vertices),len(m.edges),len(m.polygons))==(6,7,2); "
                    "assert all(abs(v.co.x)<1e-5 for v in m.vertices if abs(v.co.x)<1e-3)"], check=True)
    preview([step('ADD'),step('MIRROR 0')],b'Invalid step 2')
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
    # Step-level expect: selection-count mismatches stop the build with the step number.
    preview([step('ADD'),step('TAB'),step('PRE'),step('CUT',axis='Z',near=[1,-1,0]),
             step('LOOP',near=[0,-1,0],expect={'edges':8}),step('EXIT')],b'Step 5 LOOP expected a ring of 8 edges, got 4')
    preview([step('ADD'),step('TAB'),step('PRE'),step('CUT',axis='Z',near=[1,-1,0]),step('EXIT',expect={'edges':4})],
            b'expect requires CUT, LOOP, RING, FLOOP, FADD, VERT, EDGE or edit-mode S')
    preview([step('ADD'),step('TAB'),step('PRE'),step('VERT',near=[[1,1,1]],expect={'verts':2}),step('EXIT')],
            b'Step 4 VERT expected 2 selected vertices, got 1')
    preview([step('ADD'),step('TAB'),step('PRE'),step('EDGE',near=[[1,-1,1]],expect={'edges':2}),step('EXIT')],
            b'Step 4 EDGE expected 2 selected edges, got 1')
    preview([step('ADD'),step('TAB'),step('PRE'),step('CUT',axis='Z',near=[1,-1,0],expect={'verts':2}),step('EXIT')],
            b'Unsupported expect field verts for CUT')
    # Chapter-level expect: evaluated bounding box, symmetry and schema checks report which chapter failed.
    preview([step('ADD',object='Box')],b'Chapter 1 Box size',expect={'Box':{'size':[4,2,2]}})
    preview([step('ADD',object='Box'),step('G X 1')],b'Chapter 1 Box not symmetric about X=0',
            expect={'Box':{'symmetric':['X']}})
    preview([step('ADD')],b'Invalid chapter 1 expect',expect={'Cube':{'waist':{'across':'X','along':'X','ratio':.5}}})
    preview([step('ADD')],b'Chapter 1 expect: missing object Ghost',expect={'Ghost':{'size':[2,2,2]}})
    preview([step('ADD',object='Box'),step('TAB'),step('PRE'),step('CUT',axis='X',near=[0,-1,1]),step('EXIT')],
            b'Chapter 1 Box waist ratio',expect={'Box':{'waist':{'across':'X','along':'Z','ratio':.5,'tol':.02}}})
    # Topology contract: connected components, boundary loops, Euler number, non-manifold edges,
    # degenerate triangles and non-adjacent self intersections.
    preview([step('ADD',object='Box')],expect={'Box':{'topology':{
        'components':1,'boundaries':0,'euler':2,'nonmanifold_edges':0,
        'degenerate_faces':0,'self_intersections':0}}})
    preview([step('PLANE',object='Sheet')],expect={'Sheet':{'topology':{
        'components':1,'boundaries':1,'euler':1,'nonmanifold_edges':0,
        'degenerate_faces':0,'self_intersections':0}}})
    preview([step('ADD',object='Box'),step('TAB'),step('FACE',normal='+Z'),step('DEL'),step('EXIT')],
            expect={'Box':{'topology':{'components':1,'boundaries':1,'euler':1,'nonmanifold_edges':0}}})
    preview([step('ADD',object='Box'),step('TAB'),step('FACE',normal='+Z'),step('DEL'),step('EXIT')],
            b'Chapter 1 Box topology.boundaries 1 != expected 0',
            expect={'Box':{'topology':{'boundaries':0}}})
    preview([step('ADD',object='Box')],b'unsupported topology field area',
            expect={'Box':{'topology':{'area':1}}})
    preview([step('ADD',object='Box')],b'topology.euler must be an integer',
            expect={'Box':{'topology':{'euler':True}}})
    # Generic pivot and modifier primitives: scale about world 3D cursor; bend flat strip and apply.
    preview([step('ADD',object='Box'),step('TAB'),step('VERT',near=[[1,1,1]],expect={'verts':1}),
             step('PIVOT CURSOR'),step('S 2'),step('PIVOT MEDIAN'),step('EXIT')],
            expect={'Box':{'size':[3,3,3],'center':[.5,.5,.5],'tol':1e-4}})
    preview([step('PLANE',object='Arc'),step('TAB'),step('ALL'),step('R X 90'),step('S X 0.5'),
             step('S Z 0.34'),step('G X 0.5'),step('G Z 0.34'),
             step('CUT 5',near=[0,0,1],axis='X'),step('EXIT'),step('BEND Z 180'),step('MODAPPLY')],
            expect={'Arc':{'size':[0.3183,0.6366,0.68],'center':[0.15915,0.31831,0.34],'tol':0.01,
                           'topology':{'components':1,'boundaries':1,'euler':1,'nonmanifold_edges':0}}})
    preview([step('ADD'),step('TAB'),step('BEND Z 180')],b'BEND needs Object Mode')
    preview([step('ADD'),step('TAB'),step('MODAPPLY')],b'MODAPPLY needs Object Mode')
    preview([step('ADD'),step('PIVOT WORLD')],b'Invalid step 2')
    preview([step('ADD'),step('BEND Q 180')],b'Invalid step 2')
    preview([step('ADD',object='Box')],b'topology.degenerate_faces must be non-negative',
            expect={'Box':{'topology':{'degenerate_faces':-1}}})
    preview([step('ADD',object='Box')],b'topology.self_intersections must be non-negative',
            expect={'Box':{'topology':{'self_intersections':-1}}})
    preview([step('ADD',object='Box')],expect={'Box':{'topology':{'orientation_conflicts':0}}})
    preview([step('ADD',object='Box')],b'topology.orientation_conflicts must be non-negative',
            expect={'Box':{'topology':{'orientation_conflicts':-1}}})
    # Shared bounding-box lookup: multiple targets and a shifted asymmetric mesh.
    t=preview([step('ADD'),step('TAB'),step('PRE'),step('VERT',near=[[-1,-1,-1],[1,-1,-1]]),step('EXIT')])
    assert [len(a) for a in t[3]['sel']]==[2,0,0]
    t=preview([step('ADD'),step('TAB'),step('ALL'),step('S X 0.5'),step('G X 0.5'),step('PRE'),
               step('VERT',near=[1,-1,1]),step('EXIT')])
    picked=[t[6]['v'][j] for j in t[6]['sel'][0]]
    assert len(picked)==1 and all(abs(a-b)<1e-5 for a,b in zip(picked[0],[1,-1,1])), picked
    print('16-edge loop, single edge, repeated cuts and failure controls OK')
