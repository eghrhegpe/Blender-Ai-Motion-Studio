# test-suite: course
"""Native shelf A/B: original copies, fixed local array, relative-offset counterexample."""
import argparse
import bisect
import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
from test_folding_stand import ROOT, blender_command, world_vertices
from test_native_replay import signature, assert_match, assert_complete, reopen
from geometry_structure import vertex_components

sys.path.insert(0,str(ROOT/"courses/shelf/variants"))
from array_route import SOURCE, BOARD, array_route, edit_demo, step


def checked(cmd):
    r=subprocess.run([str(x) for x in cmd],cwd=ROOT,capture_output=True,text=True,
                     encoding="utf-8",errors="replace",timeout=120)
    assert r.returncode==0,r.stdout+r.stderr
    return r.stdout


def export(blender,path,course,validate=True):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(course,ensure_ascii=False),encoding="utf-8")
    checked([blender,"-b","--factory-startup","-t","2","--python-exit-code","1",
             "--python",ROOT/"engine/export.py","--",path])
    if validate:checked([sys.executable,ROOT/"engine/check.py",path])
    return path.parent/"output"/path.stem


def read(out):
    _,snaps=json.loads((out/"mesh.json").read_text(encoding="utf-8"))
    wire=json.loads((out/"wire.json").read_text(encoding="utf-8"))
    return snaps,wire


def components(snapshot,wire,names):
    world=world_vertices(snapshot,wire);result=[]
    for key,*_,name in snapshot:
        if name not in names:continue
        p=np.asarray(world[name])
        count,labels=vertex_components(len(p),wire[key][1])
        for group in range(count):
            result.append(sorted(map(tuple,p[np.asarray(labels)==group].round(5))))
    return sorted(result)


def backplate_join(snapshot, wire):
    """Actual cabinet joinery: back panel fits between, not through, the sides."""
    world = world_vertices(snapshot, wire)
    bounds = {name: (np.asarray(v).min(0), np.asarray(v).max(0)) for name, v in world.items()}
    blo, bhi = bounds["背板"]
    for name, axis, wanted in (("左侧板", 0, blo[0]), ("右侧板", 0, bhi[0])):
        lo, hi = bounds[name]
        overlap = np.minimum(hi, bhi) - np.maximum(lo, blo)
        assert overlap[0] <= 1e-5, f"{name}: back panel overlap {overlap[0]:.5f} m"
        assert abs((hi[axis] if name == "左侧板" else lo[axis]) - wanted) <= 1e-5, name
        assert overlap[1] > .009 and overlap[2] > 1.19, name
    names = [n for n in bounds if n.endswith("层板")]
    assert names
    for n in names:
        assert abs(bounds[n][1][1] - blo[1]) <= 1e-5, f"{n}: back panel gap/overlap"


def native_probe(path,native_result):
    sys.argv[:]=[sys.argv[0],"--",str(path)]
    import film
    from lesson_ir import sample,snapshot
    from web_track import compile_track
    wire=json.loads((film.out/"wire.json").read_text(encoding="utf-8"))
    i=next(i for i,s in enumerate(film.S) if s["op"]=="S" and s["args"]==["Z","1.2"])
    k=next(i for i,s in enumerate(film.S) if s["op"]=="ARRAY")
    # New layers may appear only after the settings cue.
    for q,expected in ((1.14,k),(1.15,k+1),(1.8,k+1)):
        assert snapshot(k,q)==expected
        t=film.starts[k]+q*film.duration("ARRAY")/2
        assert len(film.positions(t)[2][-1])==len(film.meshes[film.snaps[expected][-1][0]])
    a,b=film.snaps[i][-1][0],film.snaps[i+1][-1][0]
    assert wire[a][1:]==wire[b][1:]
    measured=json.loads(native_result.read_text(encoding="utf-8"))["midpoints"]
    peak=0.
    for fraction,native in measured.items():
        u=float(fraction);lo,hi=.47,1.62
        for _ in range(48):
            q=(lo+hi)/2
            if film.ease((q-.47)/1.15)<u:lo=q
            else:hi=q
        t=film.starts[i]+(lo+hi)/2*film.duration("S")/2
        for actual in (film.positions(t)[2][-1],film.data(t)[2][-1][:,:3]):
            d=np.linalg.norm(actual[:,None,:]-np.asarray(native)[None,:,:],axis=-1)
            peak=max(peak,float(d.min(0).max()),float(d.min(1).max()))
    print(f"25/50/75% native thickness scale vs Film peak {peak*1000:.6f} mm",flush=True)
    assert peak<1e-6,peak
    pieces={};frames=[]
    for snap in film.snaps[1:]:
        world=world_vertices(snap,wire)
        frames.append([[key,n] for key,*_,n in snap])
        for key,*_,n in snap:pieces.setdefault(key,[np.asarray(world[n]).round(7).tolist(),*wire[key][1:]])
    ir=json.loads(json.dumps(compile_track(pieces,frames)))
    times=[entry[0] for entry in ir["track"]]
    start=np.asarray(pieces[a][0]);end=np.asarray(pieces[b][0]);count=0
    for f in range(ir["steps"][i]["start"],ir["steps"][i]["start"]+ir["steps"][i]["length"]):
        m=sample(f)
        if m is None or m.step!=i:continue
        _,_,u=film._state(m.scene_time)
        if not .05<u<.95:continue
        _,got,snap,vertices,_=ir["track"][bisect.bisect_right(times,f)-1]
        assert got==i
        key=frames[snap-1][-1][0]
        np.testing.assert_allclose(vertices if vertices is not None else pieces[key][0],
                                   start*(1-u)+end*u,atol=1e-6,rtol=0)
        count+=1
    assert count>0
    # Verify the actual web snapshot switches only when the final cue is set.
    numbers=[]
    for f in range(ir["steps"][k]["start"],ir["steps"][k]["start"]+ir["steps"][k]["length"]):
        m=sample(f)
        if m is None or m.step!=k:continue
        _,got,snap,_,_=ir["track"][bisect.bisect_right(times,f)-1]
        if got==k:numbers.append(snap)
    assert k in numbers and k+1 in numbers and numbers==sorted(numbers)
    print(f"{count} serialized interpolation samples; array reveal timing OK")
    certify=film._array_scale_surface
    assert certify(i,b) is not None
    rec=film.overlay.topo[i];array=film.S[k]
    with patch.dict(array,{"args":["Z","3","0.001"]}):
        certify.cache_clear();assert certify(i,b) is None
    with patch.dict(rec,{"sel":[rec["sel"][0][:-1],*rec["sel"][1:]]}):
        certify.cache_clear();assert certify(i,b) is None
    before=film.snaps[i][-1];original=before[3]
    try:
        before[3]=[1.,1.,2.]
        certify.cache_clear();assert certify(i,b) is None
    finally:
        before[3]=original;certify.cache_clear()
    assert certify(i,b) is not None
    print("Overlapping pitch, partial selection and changed transform guard controls OK")



def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--blender",default=blender_command())
    ap.add_argument("--motion-probe",type=Path);ap.add_argument("--native-result",type=Path)
    args=ap.parse_args()
    if args.motion_probe:native_probe(args.motion_probe,args.native_result);return
    source=json.loads(SOURCE.read_text(encoding="utf-8"));alt=array_route(source)
    with TemporaryDirectory(prefix="shelf-array-") as td:
        root=Path(td)
        old=export(args.blender,root/"original/shelf.json",source)
        candidate=root/"alternate/shelf-array.json"
        new=export(args.blender,candidate,alt)
        a,aw=read(old);b,bw=read(new)
        names={n for *_,n in a[-1] if n.endswith("层板")}
        assert components(a[-1],aw,names)==components(b[-1],bw,{BOARD})
        assert len(components(b[-1],bw,{BOARD}))==3
        for n in ("左侧板","右侧板","背板"):
            assert components(a[-1],aw,{n})==components(b[-1],bw,{n})
        backplate_join(a[-1],aw);backplate_join(b[-1],bw)
        overlap=copy.deepcopy(source)
        next(s for s in overlap['chapters'][-1]['steps'] if s['cmd']=='S X 0.38')['cmd']='S X 0.4'
        overlap['chapters'][-1]['expect']['背板']['size'][0]=.8  # historical weak, per-part contract
        bad_out=export(args.blender,root/'old-overlap/shelf.json',overlap)
        bad,bad_wire=read(bad_out)
        try:
            backplate_join(bad[-1],bad_wire)
        except AssertionError as exc:
            assert 'back panel overlap' in str(exc),exc
        else:
            raise AssertionError('per-part geometry passed with overlapping back panel')
        print('Back panel fits sides; historical 20 mm overlap caught independently',flush=True)
        print("Three beveled shelf vertex sets, side panels and back equal",flush=True)
        for fault,cmd in (("axis","ARRAY X 3 0.49"),("count","ARRAY Z 2 0.49"),("pitch","ARRAY Z 3 0.44")):
            bad=copy.deepcopy(alt);bad["chapters"][4]["steps"][0]["cmd"]=cmd
            path=root/fault/"bad.json";export(args.blender,path,bad,validate=False)
            r=subprocess.run([sys.executable,str(ROOT/"engine/check.py"),str(path)],cwd=ROOT,
                             capture_output=True,text=True,timeout=120)
            assert r.returncode and "Chapter " in r.stderr,r.stdout+r.stderr
        # Constant offset is local: non-applied scale changes the world pitch.
        local=dict(title="signed local array",chapters=[dict(title="local",steps=[
            step("ADD",object="Probe"),step("S Z 0.1"),step("ARRAY Z 2 -3")])])
        out=export(args.blender,root/"local/array.json",local)
        ss,ww=read(out);parts=components(ss[-1],ww,{"Probe"})
        centers=sorted((np.asarray(p).min(0)+np.asarray(p).max(0))[2]/2 for p in parts)
        np.testing.assert_allclose(centers,[-.3,0.],atol=1e-5,rtol=0)
        for cmd in ("ARRAY XY 3 0.49","ARRAY Z 1 0.49","ARRAY Z 129 0.49","ARRAY Z 3 0","ARRAY Z 3 nan","ARRAY Z 3 0.49 extra"):
            path=root/"invalid.json"
            path.write_text(json.dumps(dict(title="bad",chapters=[dict(title="bad",steps=[step("ADD"),step(cmd)])])),encoding="utf-8")
            r=subprocess.run([sys.executable,str(ROOT/"engine/scene.py"),str(path)],cwd=ROOT,capture_output=True,text=True,timeout=30)
            assert r.returncode and "Invalid step 2" in r.stderr,cmd

        # RNA stores offsets as float32; a finite decimal can silently round
        # to zero or clamp. Fail before publishing any evaluated geometry.
        for value in ("0."+"0"*89+"1","1"+"0"*39):
            path=root/("rna-"+str(len(list(root.iterdir()))))/"bad.json"
            path.parent.mkdir()
            path.write_text(json.dumps(dict(title="bad offset",chapters=[dict(title="bad",
                steps=[step("ADD"),step("ARRAY Z 2 "+value)])])),encoding="utf-8")
            r=subprocess.run([args.blender,"-b","--factory-startup","-t","2","--python-exit-code","1",
                "--python",str(ROOT/"engine/export.py"),"--",str(path)],cwd=ROOT,
                capture_output=True,text=True,timeout=60)
            assert r.returncode and "ARRAY offset not representable" in r.stderr,r.stdout+r.stderr

        replay=root/"replay.py";native=root/"native"
        checked([sys.executable,ROOT/"engine/native_replay.py",candidate,"--out",replay])
        checked([args.blender,"-b","--factory-startup","-t","2","--python-exit-code","1",
                 "--python",replay,"--","--output",native])
        assert_complete(native);assert_match(signature(new),signature(native),"shelf array")
        assert reopen(args.blender,new/"model.blend")==reopen(args.blender,native/"model.blend")
        assert json.loads((native/"replay.json").read_text())["inputs_sha256"][candidate.name]==hashlib.sha256(candidate.read_bytes()).hexdigest()
        for scenario,path in (("duplicate",old),("array",native),("relative",native)):
            result=root/(scenario+".json")
            checked([args.blender,"-b","-t","2",path/"model.blend","--python-exit-code","1",
                     "--python",ROOT/"courses/shelf/variants/compare_array.py","--",scenario,result])
            obj=json.loads(result.read_text(encoding="utf-8"))
            assert obj["object_count"]==(3 if scenario=="duplicate" else 1)
            assert obj["mesh_data_blocks"]==(3 if scenario=="duplicate" else 1)
            print(scenario,{k:v for k,v in obj.items() if k!="midpoints"},flush=True)
        demo=root/"demo/shelf-array-demo.json";export(args.blender,demo,edit_demo(source))
        print(checked([sys.executable,__file__,"--motion-probe",demo,"--native-result",root/"array.json"]),end="")


if __name__=="__main__":
    main()
