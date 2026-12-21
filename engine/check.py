"""Check every cue against the actual geometry and projected click coordinates."""
import numpy as np
from film import data, duration, starts, snaps, meshes, matrix
from timeline import FPS, S, events, starts12, stops, state, counts
from pointer import position, target

cursor = 0
for i, row in enumerate(events):
    op = S[i]['op']
    for cue in row:
        f = round(stops[cursor]*FPS)-starts12[i]
        cursor += 1
        shown, q = state(i,f)
        assert shown == cue and f >= cue.frame+cue.travel, (i,f,cue)
        if '左键' in cue.text or cue.text.startswith('单击'):
            np.testing.assert_allclose(position(starts12[i]+cue.frame),target(i,cue.frame))
        if op=='E' and cue.text in ('-1','-1.','-1.8'):
            from overlay import editstate
            _,pts,_,_,sel = editstate(op,q)
            np.testing.assert_allclose(pts[sel[0],2],2+float(cue.text),atol=1e-5)
    # Compare the last numerical pause (before Enter) to the Blender snapshot.
    f = (row[-1].frame if row[-1].text=='Enter' else counts[i])-6
    _,q = state(i,f)
    actual = data(starts[i]+q*duration(op)/2)[2]
    assert len(actual)==len(snaps[i+1])
    for obj,(key,loc,rot,scale,name) in zip(actual,snaps[i+1]):
        expected = (meshes[key][:,:3]*scale) @ matrix(rot).T + loc
        np.testing.assert_allclose(obj[:,:3],expected,atol=1e-6,err_msg=str(i))
assert cursor==len(stops) and stops==sorted(set(stops))
print(len(events),'steps;',cursor,'pause points; geometry OK')
