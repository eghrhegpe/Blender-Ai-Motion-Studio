"""Compile framing hints from Blender selections without changing mesh playback."""
import numpy as np
from scene import S, L


def bounds(points):
    lo, hi = np.min(points, axis=0), np.max(points, axis=0)
    return (lo+hi)/2, max(float(np.linalg.norm(hi-lo))/2, 1e-5)


def guide_steps(steps, topo, pieces, frames):
    view = L['view']
    previous = None
    for i, (step, cue, rec) in enumerate(zip(S, steps, topo)):
        op = step['op']
        key, name = frames[i][-1]
        points = pieces[key][0]
        cue['operation'] = dict(op=op, object=name, args=step.get('args', []))
        labels = {'BEVEL':'倒角', 'I':'内插', 'E':'挤出', 'CUT':'环切'}
        if i and op in labels and frames[i-1][-1][1] == name:
            before = pieces[frames[i-1][-1][0]]
            dv, de = [len(pieces[key][k])-len(before[k]) for k in (0,1)]
            confirm = next((f for f, text in reversed(cue['cues']) if text == 'Enter'), None)
            if confirm is not None and (dv or de):
                cue['result'] = dict(frame=cue['start']+confirm, label=labels[op],
                                     vertices=dv, edges=de, before=i, after=i+1)
        view = step.get('view') or view
        focus = dict(view=view, label='当前物体', name=name)
        area = list(points)
        if i and op in ('S','R','D','G','RAD','CRAD','SUB'):
            area += pieces[frames[i-1][-1][0]][0]
        if rec and rec['sel'][0] and op in ('FACE','EDGE','BOUNDARY','LOOP','VERT','I','E','SPIN','CUT'):
            selected = [rec['v'][j] for j in rec['sel'][0]]
            if op in ('I','E','SPIN') and previous:
                selected += [previous['v'][j] for j in previous['sel'][0]]
            center, radius = bounds(selected)
            radius = max(radius, bounds(area)[1]*.09)
            focus.update(label='操作区域')
            if op in ('FACE','EDGE','BOUNDARY','LOOP') and len(points)==len(rec['v']) and len(pieces[key][1])==len(rec['e']):
                focus.update(edges=rec['sel'][1], label='目标轮廓')
        elif op=='BEVEL' and rec and previous and previous['sel'][0] and rec.get('target') is not None:
            target = np.array(rec['target'])
            candidates = np.array([previous['v'][j] for j in previous['sel'][0]])
            distance = np.linalg.norm(candidates-target,axis=1)
            near = candidates[distance <= distance.min()+1e-5]
            corner = near[np.argmax(near[:,0])]
            radius = max(float(step['args'][0])*6, bounds(area)[1]*.105)
            center = corner + (target-corner)*min(.35, radius*.42/max(distance.min(),1e-6))
            focus.update(label='倒角细节',view=[32 if corner[0]>=target[0] else -32,28])
        elif op=='CLEAR' and i and S[i-1]['op']=='BEVEL':
            cue['focus'] = dict(steps[i-1]['focus'], label='检查圆角')
            previous = rec
            continue
        else:
            center, radius = bounds(area)
            # Fit both endpoints in the 16:9 stage, leaving headroom for labels.
            if op in ('G','D','S','APPLY','TAB','EXIT'):
                az, el = np.radians(view)
                right = [np.cos(az), np.sin(az), 0]
                up = [-np.sin(az)*np.sin(el), np.cos(az)*np.sin(el), np.cos(el)]
                x, y = np.abs((np.asarray(area)-center) @ np.array([right, up]).T).max(axis=0)
                focus['fit'] = max(radius*.58, float(x)*9/16, float(y)*1.12)
        focus.update(center=center.tolist(), radius=radius)
        cue['focus'] = focus
        previous = rec


def plan_camera(ir, pieces, frames):
    """Frame-relative moves, including delayed creation and returns to context."""
    appearances = {}
    for frame, step, snap, *_ in ir['track']:
        if snap and frames[snap-1][-1][1] == frames[step][-1][1]:
            appearances.setdefault(step, frame)
    for i, cue in enumerate(ir['steps']):
        goal = cue['focus']
        if S[i]['op'] == 'EXIT':
            center, radius = bounds([v for key, _ in frames[i] for v in pieces[key][0]])
            goal.update(center=center.tolist(), radius=radius, fit=radius if i==len(frames)-1 else radius*.87,
                        view=[32,26], label='整体观察', overview=True)
        start = appearances.get(i, cue['start'])
        duration = 36 if goal.get('overview') else 30 if S[i]['op']=='BEVEL' else 22
        if S[i]['op']=='BOUNDARY' and goal.get('edges') and cue['length']>24:
            cue['exercise'] = dict(frame=min(start+26, cue['start']+cue['length']-2),
                                   edges=goal['edges'])
        cue['camera'] = dict(start=start, duration=min(duration, cue['start']+cue['length']-start-1))
