# test-suite: course
"""Actual Blender comparison of independent copies, linked copies and XY mirror."""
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
sys.path.insert(0,str(ROOT/"courses/chair/variants"))
from mirror_route import SOURCE, LEG, independent_route, mirror_route, edit_demo, step


def checked(cmd):
    res=subprocess.run([str(x) for x in cmd],cwd=ROOT,capture_output=True,text=True,
                       encoding="utf-8",errors="replace",timeout=120)
    assert res.returncode==0,res.stdout+res.stderr
    return res.stdout


def export(blender,path,course):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(course,ensure_ascii=False),encoding="utf-8")
    checked([blender,"-b","--factory-startup","-t","2","--python-exit-code","1",
             "--python",ROOT/"engine/export.py","--",path])
    checked([sys.executable,ROOT/"engine/check.py",path])
    return path.parent/"output"/path.stem


def read(out):
    _,snaps=json.loads((out/"mesh.json").read_text(encoding="utf-8"))
    wire=json.loads((out/"wire.json").read_text(encoding="utf-8"))
    return snaps,wire


def components(snapshot,wire,names):
    """Compare actual per-part vertices; object names and grouping may differ."""
    world=world_vertices(snapshot,wire)
    result=[]
    for key,*_,name in snapshot:
        if name not in names:continue
        pts=np.asarray(world[name])
        count,labels=vertex_components(len(pts),wire[key][1])
        for group in range(count):
            cloud=pts[np.asarray(labels)==group]
            result.append(sorted(map(tuple,cloud.round(5))))
    return sorted(result)


def bounds(cloud):
    a=np.asarray(cloud)
    return (a.min(0)+a.max(0))/2,a.max(0)-a.min(0)


def all_legs(result, width=.2, origin=(0,0,0)):
    assert len(result)==4,len(result)
    expected=sorted((round(origin[0]+x,5),round(origin[1]+y,5),round(origin[2]+.5,5))
                    for x in (-.8,.8) for y in (-.8,.8))
    actual=sorted(tuple(c.round(5)) for c,_ in map(bounds,result))
    np.testing.assert_allclose(actual,expected,atol=1e-5,rtol=0)
    for cloud in result:
        _,size=bounds(cloud)
        np.testing.assert_allclose(size,[width,width,1],atol=1e-5,rtol=0)


def native_edit(blender, model, scenario, script, result):
    # Real Blender edit operations in a separate process on exported models.
    checked([blender,"-b","-t","2",model,"--python-exit-code","1",
             "--python",script,"--",scenario,result])
    return json.loads(result.read_text(encoding="utf-8"))


def motion_probe(path,native_result):
    sys.argv[:]=[sys.argv[0],"--",str(path)]
    import film
    from lesson_ir import sample
    from web_track import compile_track
    wire=json.loads((film.out/"wire.json").read_text(encoding="utf-8"))
    measured=json.loads(native_result.read_text(encoding="utf-8"))["midpoints"]
    i=next(i for i,s in enumerate(film.S) if s["op"]=="S" and s["args"]==["XY","1.2"])
    a,b=film.snaps[i][-1][0],film.snaps[i+1][-1][0]
    assert wire[a][1:]==wire[b][1:],"ordered triangle topology changed"
    start=np.asarray(wire[a][0]);end=np.asarray(wire[b][0])
    ids=np.asarray(wire[a][2])[:,:3].reshape(-1)
    # Real partial Blender edit positions, not just endpoint interpolation.
    peak=0.
    for fraction,native in measured.items():
        u=float(fraction)
        lo,hi=.47,1.62
        for _ in range(48):
            q=(lo+hi)/2
            if film.ease((q-.47)/1.15)<u:lo=q
            else:hi=q
        t=film.starts[i]+(lo+hi)/2*film.duration("S")/2
        target=np.asarray(native)
        for actual in (film.positions(t)[2][-1],film.data(t)[2][-1][:,:3]):
            # Every actual corner must hit a native vertex and vice versa.
            d=np.linalg.norm(actual[:,None,:]-target[None,:,:],axis=-1)
            peak=max(peak,float(d.min(0).max()),float(d.min(1).max()))
    print(f"25/50/75% actual Blender vs Film peak {peak*1000:.6f} mm",flush=True)
    assert peak<1e-6,peak
    pieces={};frames=[]
    for snap in film.snaps[1:]:
        world=world_vertices(snap,wire)
        frames.append([[k,n] for k,*_,n in snap])
        for k,*_,n in snap:pieces.setdefault(k,[np.asarray(world[n]).round(7).tolist(),*wire[k][1:]])
    ir=json.loads(json.dumps(compile_track(pieces,frames)))
    times=[entry[0] for entry in ir["track"]]
    count=0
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
    print(f"{count} serialized web track samples OK",flush=True)
    # Force guard failures in the real fixture's state, not new claims about
    # native modifier interpolation. The old path must remain selected.
    certify=film._mirror_scale_surface
    assert certify(i,b) is not None
    mirror=next(s for s in film.S if s["op"]=="MIRROR")
    rec=film.overlay.topo[i]
    with patch.dict(mirror,{"args":["XY","0.001"]}):
        certify.cache_clear();assert certify(i,b) is None
    with patch.dict(rec,{"sel":[rec["sel"][0][:-1],*rec["sel"][1:]]}):
        certify.cache_clear();assert certify(i,b) is None
    before=film.snaps[i][-1]
    original=before[1]
    try:
        before[1]=[1.,0.,0.]
        certify.cache_clear();assert certify(i,b) is None
    finally:
        before[1]=original
        certify.cache_clear()
    assert certify(i,b) is not None
    print("Merged, partial-selection and nonidentity guard controls OK",flush=True)



def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--blender",default=blender_command())
    ap.add_argument("--motion-probe",type=Path)
    ap.add_argument("--native-result",type=Path)
    args=ap.parse_args()
    if args.motion_probe:
        motion_probe(args.motion_probe,args.native_result);return
    canonical=json.loads(SOURCE.read_text(encoding="utf-8"))
    source=independent_route(canonical)
    alt=mirror_route(canonical)
    with TemporaryDirectory(prefix="chair-mirror-") as td:
        root=Path(td);original=root/"old/chair.json";candidate=root/"new/chair-mirror.json"
        old=export(args.blender,original,source)
        new=export(args.blender,candidate,alt)
        a,aw=read(old);b,bw=read(new)
        old_names={n for _,*_,n in a[-1] if n.startswith("椅腿")}
        old_legs=components(a[-1],aw,old_names)
        new_legs=components(b[-1],bw,{LEG})
        all_legs(old_legs);all_legs(new_legs)
        assert old_legs==new_legs
        for n in ("坐面","靠背"):
            assert components(a[-1],aw,{n})==components(b[-1],bw,{n})
        actual=root/"actual/chair.json"
        actual_out=export(args.blender,actual,canonical)
        actual_snaps,actual_wire=read(actual_out)
        actual_names={n for _,*_,n in actual_snaps[-1] if n.startswith("椅腿")}
        assert actual_names=={"椅腿后排","椅腿前排"},actual_names
        actual_legs=components(actual_snaps[-1],actual_wire,actual_names)
        all_legs(actual_legs)
        assert actual_legs==old_legs
        for n in ("坐面","靠背"):
            assert components(actual_snaps[-1],actual_wire,{n})==components(a[-1],aw,{n})
        native_actual=root/"replay-actual.py"; native_actual_out=root/"native-actual"
        checked([sys.executable,ROOT/"engine/native_replay.py",actual,"--out",native_actual])
        checked([args.blender,"-b","--factory-startup","-t","2","--python-exit-code","1",
                 "--python",native_actual,"--","--output",native_actual_out])
        assert_complete(native_actual_out)
        assert_match(signature(actual_out),signature(native_actual_out),"chair linked mirror")
        assert reopen(args.blender,actual_out/"model.blend")==reopen(args.blender,native_actual_out/"model.blend")
        print("Canonical chair: four unique leg centers and standalone native replay OK",flush=True)
        # Shared-mesh edits now propagate: the active object's mesh edits re-key every
        # alias to ONE shared snapshot mesh; per-object APPLY/MODAPPLY stay unavailable.
        for op in ("TAB","SMOOTH","MAT 0","LINKMAT 0","S Y 0.5","APPLY","MODAPPLY"):
            steps=[step("ADD",object="source"),step("BEVMOD 0.01 2 30"),
                   step("D X 2",linked=True,object="copy"),step(op)]
            if op=="TAB":steps.append(step("EXIT"))
            fixture=dict(title="shared edit probe",materials=[dict(name="test",color=[.5,.5,.5])],
                         chapters=[dict(title="probe",steps=steps)])
            path=root/("linked-"+op.split()[0]+".json")
            path.write_text(json.dumps(fixture,ensure_ascii=False),encoding="utf-8")
            result=subprocess.run([args.blender,"-b","--factory-startup","-t","2","--python-exit-code","1",
                "--python",str(ROOT/"engine/export.py"),"--",str(path)],cwd=ROOT,capture_output=True,text=True,timeout=120)
            out=result.stdout+result.stderr
            if op in ("APPLY","MODAPPLY"):
                assert result.returncode and "not available on a shared mesh" in out,(op,out)
                continue
            assert result.returncode==0,(op,out)
            meshes,snaps=json.loads((path.parent/"output"/path.stem/"mesh.json").read_text(encoding="utf-8"))
            final={name:key for key,*_,name in snaps[-1]}
            assert set(final)=={"source","copy"},final
            assert final["source"]==final["copy"] and final["source"] in meshes,(op,final)
            before={name:key for key,*_,name in snaps[-2]}
            assert before["source"]==before["copy"] and before["source"] in meshes,(op,before,final)
            assert before["source"]!=final["source"],(op,before,final)

        tab_index=sum(len(c["steps"]) for c in alt["chapters"][:2])+1
        topo=json.loads((new/"topology.json").read_text(encoding="utf-8"))
        assert len(topo[tab_index]["sel"][0])==8, "new cube must enter edit mode fully selected"
        assert sum(len(c["steps"]) for c in source["chapters"])==sum(len(c["steps"]) for c in alt["chapters"])
        print("Full chair: all four leg vertex sets, seat and back equal; equal DSL steps",flush=True)

        # Geometry gate must reject a single-axis modifier or an origin that
        # moved with the seed (despite the same source shape).
        for fault in ("axis","origin"):
            bad=copy.deepcopy(alt)
            if fault=="axis":bad["chapters"][3]["steps"][0]["cmd"]="MIRROR X"
            else:
                steps=bad["chapters"][2]["steps"]
                steps.pop(-1);steps.insert(next(i for i,x in enumerate(steps) if x["cmd"]=="G X 0.8"),step("EXIT"))
            p=root/fault/"chair-mirror.json";p.parent.mkdir()
            p.write_text(json.dumps(bad,ensure_ascii=False),encoding="utf-8")
            checked([args.blender,"-b","--factory-startup","-t","2","--python-exit-code","1",
                     "--python",ROOT/"engine/export.py","--",p])
            r=subprocess.run([sys.executable,str(ROOT/"engine/check.py"),str(p)],cwd=ROOT,
                             capture_output=True,text=True,timeout=120)
            assert r.returncode and "Chapter " in r.stderr,r.stdout+r.stderr

        # Exercise explicit axes and legacy merge behavior against real geometry.
        for mode,axes,count in (("MIRROR","X",2),("MIRROR Y","Y",2),
                                 ("MIRROR XZ","XZ",4),("MIRROR XYZ","XYZ",8)):
            fixture=dict(title="axes",chapters=[dict(title="axes",steps=[
                step("ADD",object="Support"),step("TAB"),step("ALL"),step("S 0.1"),
                step("G X 0.4"),step("G Y 0.4"),step("G Z 0.4"),step("EXIT"),step(mode)])])
            out=export(args.blender,root/axes/"axis.json",fixture)
            s,w=read(out)
            assert len(components(s[-1],w,{"Support"}))==count,mode
        offset=dict(title="offset origin",cursor=[1.2,-.4,.2],chapters=[dict(title="offset",steps=[
            step("ADD",object="Support"),step("TAB"),step("ALL"),step("S 0.1"),step("S Z 5"),
            step("G X 0.8"),step("G Y 0.8"),step("G Z 0.5"),step("EXIT"),step("MIRROR XY")])])
        out=export(args.blender,root/"offset"/"offset.json",offset)
        s,w=read(out)
        all_legs(components(s[-1],w,{"Support"}),origin=(1.2,-.4,.2))
        for mode,count,vertices in (("MIRROR X",2,8),("MIRROR 0.001",1,6),
                                     ("MIRROR X 0.001",1,6)):
            fixture=dict(title="seam",chapters=[dict(title="seam",steps=[
                step("PLANE",object="Seam"),step("TAB"),step("ALL"),
                step("S X 0.5"),step("G X 0.5"),step("EXIT"),step(mode)])])
            out=export(args.blender,root/("seam-"+str(len(list(root.iterdir()))))/"seam.json",fixture)
            s,w=read(out)
            assert len(components(s[-1],w,{"Seam"}))==count
            assert len(w[s[-1][-1][0]][0])==vertices,mode
        for mode in ("MIRROR XX","MIRROR YX","MIRROR XY 0","MIRROR XY nan","MIRROR XY .001 extra"):
            p=root/"bad.json"
            p.write_text(json.dumps(dict(title="bad",chapters=[dict(title="bad",steps=[step("ADD"),step(mode)])])),encoding="utf-8")
            r=subprocess.run([sys.executable,str(ROOT/"engine/scene.py"),str(p)],cwd=ROOT,capture_output=True,text=True,timeout=30)
            assert r.returncode and "Invalid step 2" in r.stderr,mode

        replay=root/"replay.py"; replay_out=root/"native"
        checked([sys.executable,ROOT/"engine/native_replay.py",candidate,"--out",replay])
        checked([args.blender,"-b","--factory-startup","-t","2","--python-exit-code","1",
                 "--python",replay,"--","--output",replay_out])
        assert_complete(replay_out)
        assert_match(signature(new),signature(replay_out),"chair mirror")
        assert reopen(args.blender,new/"model.blend")==reopen(args.blender,replay_out/"model.blend")
        assert json.loads((replay_out/"replay.json").read_text())["inputs_sha256"][candidate.name]==hashlib.sha256(candidate.read_bytes()).hexdigest()

        # The actual Blender editing probe compares stored modifier/data state.
        script=ROOT/"courses/chair/variants/compare_edit.py"
        outcomes={}
        for scenario,out in (("duplicate",old),("linked",old),("mirror",replay_out),
                             ("paired-linked",native_actual_out)):
            outcomes[scenario]=native_edit(args.blender,out/"model.blend",scenario,script,root/(scenario+".json"))
        print(json.dumps({k:{a:b for a,b in v.items() if a!="midpoints"} for k,v in outcomes.items()},ensure_ascii=False),flush=True)
        for scenario,expected in (("duplicate",1),("linked",4),("mirror",4),("paired-linked",4)):
            assert outcomes[scenario]["changed"]==expected
            assert outcomes[scenario]["leg_parts"]==4
        assert outcomes["duplicate"]["mesh_data_blocks"]==4
        assert outcomes["linked"]["mesh_data_blocks"]==1
        assert outcomes["mirror"]["mesh_data_blocks"]==1
        assert outcomes["paired-linked"]["mesh_data_blocks"]==1
        assert outcomes["paired-linked"]["object_count"]==2
        assert outcomes["paired-linked"]["object_motion_independent"]
        demo=root/"demo/chair-mirror-demo.json"
        export(args.blender,demo,edit_demo(source))
        print(checked([sys.executable,__file__,"--motion-probe",demo,"--native-result",root/"mirror.json"]),end="")
        print("Native replay and four edit propagation controls OK")

if __name__=="__main__":
    main()
