"""Real Blender cable-tray probes, including a short obstruction between rays.

The clearance oracle certifies a fixed straight circular route, not arbitrary
cable routing, bending, physical fit tolerances or manufacturing safety.
"""
import argparse
import copy
import json
import math
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from test_folding_stand import ROOT, blender_command, world_vertices
sys.path.insert(0,str(ROOT/'engine'))
from topology_math import self_intersections

COURSE=ROOT/'courses/cable-tray/cable-tray.json'
CENTER=(0.,.0055)
MIN_RADIUS=.004
CABLE_RADIUS=.003


def cross2(a,b):
    return a[0]*b[1]-a[1]*b[0]


def radial_distance(triangle):
    """Distance from origin to a filled projected triangle, including line/point."""
    a,b,c=triangle
    edges=[(a,b),(b,c),(c,a)]
    signs=[cross2(q-p,-p) for p,q in edges]
    if abs(cross2(b-a,c-a))>1e-14 and (min(signs)>=-1e-14 or max(signs)<=1e-14):
        return 0.
    d=math.inf
    for p,q in edges:
        v=q-p
        vv=float(v@v)
        t=min(1.,max(0.,float(-p@v)/vv)) if vv else 0.
        d=min(d,float(np.linalg.norm(p+t*v)))
    return d


def linear_clearance(snapshot,wire,center=CENTER):
    """Y-travel −.12..+.12 m outside the scene: projected XZ gives exact radial min."""
    geometry=world_vertices(snapshot,wire)
    distances=[]
    for key,*_,name in snapshot:
        xyz=np.asarray(geometry[name])
        ts=np.array(wire[key][2],dtype=int)[:,:3]
        assert len(ts),name
        assert (np.abs(xyz[:,1])<.12).all(),f'{name}: path endpoints must be exterior'
        projected=xyz[:,[0,2]]-center
        distances.extend((radial_distance(t),name) for t in projected[ts])
    assert distances
    return min(distances)


def step(cmd,**kw):
    return dict(cmd=cmd,title=cmd,**kw)


def variant(source,fault):
    course=copy.deepcopy(source)
    if fault in ('thick','inward','folded'):
        solid=next(st for ch in course['chapters'] for st in ch['steps'] if st['cmd'].startswith('SOLID '))
        solid['cmd']={'thick':'SOLID 0.0028 0','inward':'SOLID 0.0015 1','folded':'SOLID 0.012 0'}[fault]
    elif fault=='crimp':
        steps=course['chapters'][1]['steps']
        cut=next(i for i,s in enumerate(steps) if s['cmd']=='CLEAR')
        steps[cut:cut]=[
            step('CUT 5',near=[1,0,1],axis='Y',expect={'edges':15}),
            step('VERT',near=[[1,1/3,-1],[1,1/3,1]],expect={'verts':2}),
            step('G X -0.0018')]
    elif fault in ('on_axis','off_axis','outside'):
        # Note absence of intersection with original rays for off_axis:
        # all transverse rays are at Y=−.06,0,.06, center ray at X=0.
        x={'on_axis':0.,'off_axis':.0032,'outside':.008}[fault]
        steps=[step('ADD',object='Obstacle'),step('S X 0.0004'),step('S Y 0.0008'),
               step('S Z 0.001'),step('G Y 0.037'),step('G Z 0.0055')]
        if x:steps.append(step(f'G X {x}'))
        course['chapters'].append(dict(title='障碍对照',steps=steps,
                                        expect=copy.deepcopy(course['chapters'][-1]['expect'])))
    return course


def run(args,fault,course,base):
    folder=base/fault
    folder.mkdir()
    path=folder/COURSE.name
    path.write_text(json.dumps(course,ensure_ascii=False),encoding='utf-8')
    exported=subprocess.run([args.blender,'-b','--factory-startup','-t','2','--python-exit-code','1',
                              '--python',str(ROOT/'engine/export.py'),'--',str(path)],
                             cwd=ROOT,capture_output=True,text=True,timeout=120)
    assert exported.returncode==0,exported.stdout+exported.stderr
    out=folder/'output'/path.stem
    _,snaps=json.loads((out/'mesh.json').read_text(encoding='utf-8'))
    wire=json.loads((out/'wire.json').read_text(encoding='utf-8'))
    checked=subprocess.run([sys.executable,str(ROOT/'engine/check.py'),str(path)],
                           cwd=ROOT,capture_output=True,text=True,timeout=120)
    radius,owner=linear_clearance(snaps[-1],wire)
    key,*_,name=next(row for row in snaps[-1] if row[-1]=='CableTray')
    xyz=np.asarray(world_vertices(snaps[-1],wire)[name])
    tri=np.asarray(wire[key][2])[:,:3]
    intersections=[self_intersections(xyz*scale,tri) for scale in (.1,1,10,1000)]
    print(f'{fault}: radius={radius*1000:.5f} mm ({owner}); gate={checked.returncode}; SAT={intersections}',flush=True)
    if checked.returncode:print(' ',checked.stderr.strip().splitlines()[-1],flush=True)
    return radius,checked,intersections


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--blender',default=blender_command())
    args=ap.parse_args()
    source=json.loads(COURSE.read_text(encoding='utf-8'))
    with TemporaryDirectory(prefix='cable-tray-') as td:
        # Zero planar span is legal, while negative and all-zero spans remain invalid.
        for name,size in (('negative_size',[.01,.18,-.001]),('zero_extent',[0,0,0])):
            bad=copy.deepcopy(source);bad['chapters'][0]['expect']['CableTray']['size']=size
            folder=Path(td)/name;folder.mkdir();path=folder/COURSE.name
            path.write_text(json.dumps(bad),encoding='utf-8')
            parsed=subprocess.run([sys.executable,str(ROOT/'engine/scene.py'),str(path)],
                                  cwd=ROOT,capture_output=True,text=True,timeout=30)
            assert parsed.returncode!=0 and 'non-negative numbers' in parsed.stderr,parsed.stdout+parsed.stderr
        for fault in ('normal','thick','inward','folded','crimp','on_axis','off_axis','outside'):
            radius,check,intersections=run(args,fault,variant(source,fault),Path(td))
            if fault in ('normal','outside'):
                assert check.returncode==0 and 'geometry OK' in check.stdout,check.stdout+check.stderr
                assert radius>=MIN_RADIUS
                assert intersections==[0]*4,intersections
            elif fault in ('thick','inward','folded'):
                assert check.returncode!=0 and 'Chapter ' in check.stderr,check.stdout+check.stderr
                if fault=='folded':assert len(set(intersections))==1 and intersections[0]>0
                assert radius<MIN_RADIUS
            else:
                # The present finite-ray contracts miss the connected crimp;
                # object-scoped rays also miss scene obstacles.
                assert check.returncode==0 and 'geometry OK' in check.stdout,check.stdout+check.stderr
                assert radius<CABLE_RADIUS
        print('Real tray, 3 modifier negative controls, 3 clearance blockers and 1 outside control OK')


if __name__=='__main__':
    main()
