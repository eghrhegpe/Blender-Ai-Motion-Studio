# test-suite: course
"""Actual Blender mirrored sleeves and fixed-axis clearance counterexamples."""
import argparse
import bisect
import copy
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np

from test_folding_stand import ROOT, blender_command, world_vertices
from geometry_clearance import straight_clearance

COURSE=ROOT/'courses/paired-support/paired-support.json'
START=(-.04,0,0)
END=(.04,0,0)
GAUGE=.0075


def step(cmd,**kw):
    return dict(cmd=cmd,title=cmd,**kw)


def measure(snapshot,wire,partition=None):
    world=world_vertices(snapshot,wire)
    meshes=[]
    for key,*_,name in snapshot:
        vertices=np.asarray(world[name])
        faces=np.asarray(wire[key][2])[:,:3]
        if partition:
            faces=faces[partition(vertices[faces,0]).all(axis=1)]
        meshes.append((name,vertices,faces))
    return straight_clearance(meshes,START,END)


def variant(source,fault):
    result=copy.deepcopy(source)
    if fault=='narrow':
        result['chapters'][-1]['steps'][2]['cmd']='S YZ 0.85'
    elif fault=='missing':
        result['chapters'][2]['steps'].pop(0)
    elif fault in ('independent','offset'):
        # Separate actual object control: two independently copied sleeves.
        # Individual center rays still pass, including the offset sleeve.
        result['chapters']=result['chapters'][:2]
        spec=copy.deepcopy(result['chapters'][1]['expect']['Support'])
        spec.pop('center')
        steps=[step('D X -0.048',object='OtherSupport')]
        if fault=='offset': steps.append(step('G Y 0.0035'))
        result['chapters'].append(dict(title='独立装配对照',steps=steps,
            expect={'Support':spec,'OtherSupport':copy.deepcopy(spec)}))
    elif fault in ('inside','outside'):
        y=.007 if fault=='inside' else .012
        result['chapters'].append(dict(title='间隙障碍对照',steps=[
            step('ADD',object='Obstacle'),step('S X 0.001'),
            step('S Y 0.001'),step('S Z 0.001'),step('G X 0.005'),
            step(f'G Y {y}')],expect=copy.deepcopy(result['chapters'][-1]['expect'])))
    return result


def run(blender,course,folder):
    folder.mkdir()
    path=folder/COURSE.name
    path.write_text(json.dumps(course,ensure_ascii=False),encoding='utf-8')
    exported=subprocess.run([blender,'-b','--factory-startup','-t','2','--python-exit-code','1',
        '--python',str(ROOT/'engine/export.py'),'--',str(path)],
        cwd=ROOT,capture_output=True,text=True,timeout=120)
    assert exported.returncode==0,exported.stdout+exported.stderr
    out=folder/'output'/path.stem
    _,snaps=json.loads((out/'mesh.json').read_text(encoding="utf-8"))
    wire=json.loads((out/'wire.json').read_text(encoding="utf-8"))
    check=subprocess.run([sys.executable,str(ROOT/'engine/check.py'),str(path)],
        cwd=ROOT,capture_output=True,text=True,timeout=120)
    return snaps,wire,check


def motion_probe(path):
    """Compare film and lightweight camera-fit positions to native endpoint rows."""
    sys.argv[:]=[sys.argv[0],'--',str(path)]
    import film
    out=path.parent/'output'/path.stem
    wire=json.loads((out/'wire.json').read_text(encoding="utf-8"))
    i=next(i for i,s in enumerate(film.S) if s['op']=='S' and s['in_edit'])
    a,b=film.snaps[i][-1][0],film.snaps[i+1][-1][0]
    assert wire[a][1:]==wire[b][1:], "evaluated ordered topology changed"
    ids=np.asarray(wire[a][2])[:,:3].reshape(-1)
    start=np.asarray(wire[a][0])[ids]
    end=np.asarray(wire[b][0])[ids]
    peak=0.
    for q in (.45,.48,.70,1.045,1.4,1.62):
        t=film.starts[i]+q*film.duration('S')/2
        _,_,u=film._state(t)
        expected=start*(1-u)+end*u
        for actual in (film.positions(t)[2][-1],film.data(t)[2][-1][:,:3]):
            peak=max(peak,float(np.max(np.linalg.norm(actual-expected,axis=1))))
    print(f'Mirrored edit playback peak corner error: {peak*1000:.6f} mm')
    assert peak<1e-6, peak

    # Incorrect correspondence must retain the old path, not mix two
    # different evaluated surfaces merely because their row count agrees.
    with patch.object(film,'cage_motion',return_value=np.zeros_like(end)):
        _,rows,_,_=film._evaluate(i,1.045,.5)
        np.testing.assert_allclose(rows[-1][:,:3],end,atol=1e-9,rtol=0)

    from lesson_ir import sample
    from web_track import compile_track
    pieces={}
    frames=[]
    for snap in film.snaps[1:]:
        world=world_vertices(snap,wire)
        frames.append([[key,name] for key,*_,name in snap])
        for key,*_,name in snap:
            pieces.setdefault(key,[np.asarray(world[name]).round(7).tolist(),*wire[key][1:]])
    ir=json.loads(json.dumps(compile_track(pieces,frames)))
    times=[entry[0] for entry in ir['track']]
    count=0
    for number in range(ir['steps'][i]['start'],ir['steps'][i]['start']+ir['steps'][i]['length']):
        m=sample(number)
        if m is None or m.step!=i:continue
        _,_,u=film._state(m.scene_time)
        if not .05<u<.95:continue
        _,got,snap,vertices,_=ir['track'][bisect.bisect_right(times,number)-1]
        assert got==i
        expected=np.asarray(wire[a][0])*(1-u)+np.asarray(wire[b][0])*u
        key=frames[snap-1][-1][0]
        np.testing.assert_allclose(vertices if vertices is not None else pieces[key][0],
                                   expected,atol=1e-6,rtol=0)
        count+=1
    assert count>0
    print(f'{count} serialized web-track intermediate samples OK')



def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--blender',default=blender_command())
    ap.add_argument('--motion-probe',type=Path)
    args=ap.parse_args()
    if args.motion_probe:
        motion_probe(args.motion_probe)
        return
    source=json.loads(COURSE.read_text(encoding="utf-8"))
    with TemporaryDirectory(prefix='paired-support-') as td:
        for fault in ('normal','narrow','missing','independent','offset','inside','outside'):
            snaps,wire,check=run(args.blender,variant(source,fault),Path(td)/fault)
            radius,owner,index=measure(snaps[-1],wire)
            print(f'{fault}: radius={radius*1000:.5f} mm, witness={owner}/{index}; gate={check.returncode}',flush=True)
            if fault in ('narrow','missing'):
                assert check.returncode!=0 and 'Chapter ' in check.stderr,check.stdout+check.stderr
            else:
                assert check.returncode==0 and 'geometry OK' in check.stdout,check.stdout+check.stderr
            if fault in ('normal','independent','outside','missing'):
                assert radius>GAUGE,(fault,radius)
            else:
                assert radius<GAUGE,(fault,radius)
            if fault=='normal':
                mirror_step=sum(len(c['steps']) for c in source['chapters'][:2])+1
                for half in (lambda a:a>0,lambda a:a<0):
                    before=measure(snaps[mirror_step],wire,half)[0]
                    after=measure(snaps[-1],wire,half)[0]
                    print(f'  mirrored bore {before*1000:.5f} -> {after*1000:.5f} mm')
                    assert .0079<before<.00805 and .0088<after<.00895
                assert radius<.009 # oversized gauge fails even with centerline clear
                subprocess.run([sys.executable,__file__,'--motion-probe',
                    str(Path(td)/fault/COURSE.name)],check=True,timeout=60,cwd=ROOT)
        print('7 actual Blender controls: shared clearance and mirrored source edit OK')


if __name__=='__main__':
    main()
