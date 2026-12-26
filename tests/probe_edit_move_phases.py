"""Opt-in actual renderer/cage phase verification against an existing Blender export.

Usage: PYTHONPATH=<moderngl dependencies> python tests/probe_edit_move_phases.py /path/to/course.json
This uses the real film evaluator and overlay; the expected endpoint blend is
independently calculated in world space from the Blender exporter cage arrays.
"""
import json
import sys
from pathlib import Path
import numpy as np


def run(course):
    engine = Path(__file__).resolve().parents[1] / "engine"
    sys.argv = [__file__, str(Path(course).resolve())]
    sys.path.insert(0, str(engine))
    import scene
    import film
    import overlay
    import lesson_ir
    rows = []
    for i, step in enumerate(scene.S):
        if step["op"] != "G" or not step["in_edit"]:
            continue
        a, b = overlay.topo[i], overlay.topo[i-1]
        start, end = np.array(b["v"], dtype=float), np.array(a["v"], dtype=float)
        triangles = np.array(a["triangles"], dtype=int)
        selected = np.array(b["sel"][0], dtype=int)
        unselected = np.setdiff1d(np.arange(len(start)), selected)
        prior, current = film.snaps[i], film.snaps[i+1]
        assert [o[4] for o in prior] == [o[4] for o in current]
        phases = []
        for q in (0., .25, .47, .48, .8, 1.045, 1.5, 1.8, 2.):
            u0 = min(1., max(0., (q-.47)/1.15))
            u = u0*u0*(3-2*u0) if q >= .48 else 0.
            # The real renderer uses its regular easing before the commit;
            # the source snapshot must still be the original endpoint.
            expected = start + (end-start)*u
            assert lesson_ir.snapshot(i,q) == i+int(q>=.48)
            mode, pts, edges, faces, sel = overlay.editstate(i,q)
            assert mode == a["mode"] and list(map(list,sel[:2])) == b["sel"][:2]
            assert np.array_equal(edges, a["e"]) and faces == a["f"]
            err_cage = float(np.max(np.abs(pts-expected)))
            assert err_cage <= 3e-6, (i,q,"edit cage",err_cage)
            arrays, _, _, _ = film._evaluate(i,q,scene.ease((q-.47)/1.15),surface=False)
            err_surface = float(np.max(np.abs(arrays[-1]-expected[triangles])))
            assert err_surface <= 3e-6, (i,q,"edit surface",err_surface)
            err_other = 0.
            for j,o in enumerate(prior[:-1]):
                key,loc,rot,scale,_=o
                old=film.meshes[key][:,:3]*scale@film.matrix(rot).T+loc
                err_other=max(err_other,float(np.max(np.abs(arrays[j]-old))))
            assert err_other<=3e-6, (i,q,"bystander",err_other)
            err_unselected=float(np.max(np.abs(pts[unselected]-start[unselected]))) if len(unselected) else 0.
            assert err_unselected<=3e-6, (i,q,"unselected",err_unselected)
            phases.append(dict(q=q,snapshot=lesson_ir.snapshot(i,q),cageErrorM=err_cage,
                               surfaceErrorM=err_surface,bystanderErrorM=err_other,unselectedErrorM=err_unselected))
        rows.append(dict(step=i+1,mode=a["mode"],selected=len(selected),vertices=len(start),phases=phases))
    if not rows:
        raise ValueError("actual export must include edit G steps")
    return dict(course=Path(course).name,steps=rows,phaseCount=sum(len(row["phases"]) for row in rows))


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1]),ensure_ascii=False,sort_keys=True))
