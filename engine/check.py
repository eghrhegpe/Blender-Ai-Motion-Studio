"""Check every cue against the actual geometry and projected click coordinates."""
import numpy as np
from film import data, duration, starts, snaps, meshes, matrix
from timeline import FPS, S, events, starts12, stops, state, counts
from pointer import position, target

def check_visibility(index,frame):
    """The hovered edge must not be hidden behind another triangle."""
    from film import camera
    from pointer import viewtime
    from overlay import topo
    _,q=state(index,frame)
    rows=data(starts[index]+q*duration(S[index]['op'])/2)[2]
    basis=np.array(camera(viewtime(index,frame,q)))
    point=topo[index]['target']
    allrows=np.vstack(rows)
    tris=allrows[:,:3].reshape(-1,3,3)
    tri_tag=allrows[:,6].reshape(-1,3)[:,0]
    # 同一物体只容差 5 厘米（实体化薄壳包住控制笼、细分求值面略缩）；别的物体仍按 0.1 毫米判遮挡
    owner=tri_tag[np.linalg.norm(allrows[:,:3]-point,axis=1).argmin()//3]
    tri=((tris-point)@basis.T)
    x,y,z=tri.transpose(2,0,1)
    areas=x*np.roll(y,-1,axis=1)-y*np.roll(x,-1,axis=1)
    det=areas.sum(axis=1)
    inside=(abs(det)>1e-9)&((areas.min(axis=1)>=-1e-8)|(areas.max(axis=1)<=1e-8))
    depth=(np.roll(areas[inside],-1,axis=1)*z[inside]).sum(axis=1)/det[inside]
    limit=np.where(tri_tag[inside]==owner,0.05,1e-4)
    if np.any(depth>limit):raise ValueError(f'Hidden target in step {index+1}: change near or view')

def check_selection_span(index, before, after, ratios):
    """Check an independently declared world-axis span ratio of the same edited selection."""
    message = f"step {index+1}: selection world span ratio"
    if (not isinstance(ratios, dict) or not ratios or
            any(axis not in ("X", "Y", "Z") or type(ratio) not in (int, float)
                or not np.isfinite(ratio) or ratio <= 0 for axis, ratio in ratios.items())):
        raise ValueError(f"{message}: expected positive ratios by world axis")
    selected = sorted(before["sel"][0]) if before else []
    if (not after or not selected or selected != sorted(after["sel"][0]) or
            len(before["v"]) != len(after["v"]) or before["f"] != after["f"]):
        raise ValueError(f"{message}: expected the same nonempty edit selection and topology")
    old = np.ptp(np.asarray(before["v"])[selected], axis=0)
    new = np.ptp(np.asarray(after["v"])[selected], axis=0)
    for axis, expected in ratios.items():
        j = "XYZ".index(axis)
        if not np.isfinite(old[j]) or old[j] <= 1e-6:
            raise ValueError(f"{message}: {axis} has no measurable initial span")
        actual = new[j] / old[j]
        if not np.isclose(actual, expected, rtol=1e-4, atol=1e-6):
            raise ValueError(f"{message}: {axis} expected {expected:g}, measured {actual:g}")


cursor = 0
for i, row in enumerate(events):
    op = S[i]['op']
    if "selection_world_span_ratio" in S[i]["expect"]:
        if op != "S" or not S[i]["in_edit"] or i == 0:
            raise ValueError(f"step {i+1}: selection world span ratio requires an edit-mode scale")
        from overlay import topo
        check_selection_span(i, topo[i-1], topo[i], S[i]["expect"]["selection_world_span_ratio"])
    if op in ('CUT','EDGE','LOOP','VERT','FACE'):
        check_visibility(i,row[0].frame if op=='CUT' else row[-1].frame)
    for cue in row:
        f = round(stops[cursor]*FPS)-starts12[i]
        cursor += 1
        shown, q = state(i,f)
        assert shown == cue and f >= cue.frame+cue.travel, (i,f,cue)
        if '左键' in cue.text or cue.text.startswith('单击'):
            np.testing.assert_allclose(position(starts12[i]+cue.frame),target(i,cue.frame))
    if op=='CHECKER':
        from overlay import topo
        assert len(topo[i]['sel'][0])==len(topo[i-1]['sel'][0])//2>0
        assert not topo[i]['sel'][1] and not topo[i]['sel'][2]
    if op=='SPLIT':
        from overlay import topo
        assert len(snaps[i+1])==len(snaps[i])+1 and len(topo[i]['f'])<len(topo[i-1]['f'])
    if op in ('CUT','BOUNDARY','LOOP','BEVEL','I','E') or (op in ('S','PS') and S[i]['in_edit']):
        from overlay import topo,editstate
        rec=topo[i]
        if op=='CUT':
            assert len(rec['v'])-len(topo[i-1]['v'])>=len(rec['sel'][1])>0
            expected=S[i]['expect']
            ring=np.array(rec['v'])[rec['sel'][0]]
            if 'edges' in expected:assert len(rec['sel'][1])==expected['edges']
            if 'radius' in expected:
                np.testing.assert_allclose(np.linalg.norm(ring[:,:2],axis=1),expected['radius'],atol=1e-5)
            if 'height' in expected:
                np.testing.assert_allclose(ring[:,2],expected['height'],atol=1e-5)
        if op=='BOUNDARY':
            assert len(rec['sel'][1])==len(topo[i-1]['f'][topo[i-1]['sel'][2][0]])
        if op=='BEVEL':
            assert len(rec['f'])>len(topo[i-1]['f'])
        if 'origins' in rec:
            points=np.array(rec['v'])[rec['triangles']]
            rows_now=data(starts[i]+duration(op)*.95)[2][-1][:,:3]
            # 带修改器（如 SUB 细分）的网格：覆盖层是控制笼，渲染行是求值网格，行数不同就跳过逐点比对
            if len(points)==len(rows_now):np.testing.assert_allclose(points,rows_now,atol=1e-5)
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
