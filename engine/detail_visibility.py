"""Select a real visible magnifier target, without changing the primary view.
The active object is the final entry in the same evaluated render rows used
by film/overlay. First-surface proof deliberately differs from 'not occluded':
a ray miss cannot certify an edge, and coincident bystanders are ambiguous.
"""
import numpy as np
from director import OrthographicDepthQuery

EDGE_FRACTIONS=(.25,.5,.75)
CANDIDATE_BUDGET=32
EPS_M=1e-6

def _matching_topology(rec, points, edges):
    return bool(rec and len(rec['v'])==len(points) and
                np.array_equal(np.asarray(rec['e']),edges))

def candidate_plan(info, current, previous, rows, op, legacy=None,
                   budget=CANDIDATE_BUDGET, eps=EPS_M):
    """Bounded, deterministic candidate search, no per-frame mutable state.

    Rank on the static reference topology so smoothly interpolated endpoints
    don't reorder edge choices mid-operation; validate actual interpolated
    sample points against all actual rendered triangles. Keep an existing
    legacy edge when it's truly in this selection and surface-visible.
    """
    no=lambda reason:dict(status='suppressed',reason=reason,testedEdges=0,candidateCount=0)
    if info is None or not rows:
        return no('no-current-edit-surface')
    _mode,points,edges,_faces,selection=info
    points=np.asarray(points,float);edges=np.asarray(edges,int)
    if not len(edges):
        return no('no-selected-edges')
    chosen=sorted(set(map(int,selection[1])))
    # BOUNDARY/LOOP may not yet be committed on the current cue, while CLEAR
    # intentionally clears selection. Only reuse the immediately preceding
    # actual selection for CLEAR, with identical topology AND positions.
    selection_source='current'
    if not chosen and op=='CLEAR' and _matching_topology(previous,points,edges) and np.allclose(previous['v'],points,rtol=0,atol=eps):
        chosen=sorted(set(map(int,previous['sel'][1])))
        selection_source='previous-clear'
    if not chosen or any(e<0 or e>=len(edges) for e in chosen):
        return no('no-selected-edges')
    ref=next((x for x in (current,previous) if _matching_topology(x,points,edges)),None)
    reference=np.asarray(ref['v'],float) if ref else points
    base=np.asarray(current['target'],float) if current and current.get('target') is not None else reference[edges[chosen]].mean(axis=(0,1))
    edge_ids=np.asarray(chosen,int)
    endpoints=reference[edges[edge_ids]]
    mid=endpoints.mean(axis=1)
    lengths=np.linalg.norm(endpoints[:,1]-endpoints[:,0],axis=1)
    distance=np.linalg.norm(mid-base,axis=1)
    # Exact prior legacy midpoint is preferred only if genuinely selected.
    old_distance=np.linalg.norm(mid-np.asarray(legacy,float),axis=1) if legacy is not None else np.full(len(edge_ids),np.inf)
    order=np.lexsort((edge_ids,-lengths,distance,old_distance>eps))
    candidates=[]
    for k in order[:max(0,int(budget))]:
        ei=int(edge_ids[k]);ends=points[edges[ei]]
        if np.linalg.norm(ends[1]-ends[0])<=eps:
            continue
        candidates.append((ei,ends))
    return dict(status='candidates',selectionSource=selection_source,candidateCount=len(chosen),
                activeOwner=len(rows)-1,candidates=candidates)


def select_visible_detail(info,current,previous,rows,eye,op,legacy=None,
                          budget=CANDIDATE_BUDGET,eps=EPS_M):
    plan=candidate_plan(info,current,previous,rows,op,legacy,budget,eps)
    if plan['status']!='candidates':return plan
    def no(reason,attempts=0):
        return dict(status='suppressed',reason=reason,testedEdges=attempts,candidateCount=plan['candidateCount'])
    all_tri=[];owners=[]
    for owner,row in enumerate(rows):
        xyz=np.asarray(row,float)[:,:3]
        if len(xyz)%3:
            return no('invalid-render-triangles')
        tri=xyz.reshape(-1,3,3);all_tri.append(tri);owners.append(np.full(len(tri),owner,int))
    if not any(len(x) for x in all_tri):
        return no('no-current-edit-surface')
    query=OrthographicDepthQuery(np.concatenate(all_tri),eye)
    owners=np.concatenate(owners);active=len(rows)-1
    attempts=0
    for ei,ends in plan['candidates']:
        attempts+=1;tests=[]
        for f in EDGE_FRACTIONS:
            p=ends[0]*(1-f)+ends[1]*f
            hit=query.first_surface(p,owners,active,eps)
            tests.append(dict(fraction=f,world=p.tolist(),**hit))
        if all(t['status']=='visible' for t in tests):
            return dict(status='visible',selectionSource=plan['selectionSource'],edgeIndex=ei,
                        candidateCount=plan['candidateCount'],
                        targetWorld=tests[1]['world'],testedEdges=attempts,activeOwner=active,
                        proofEpsM=eps,samples=tests)
    return no('no-verified-visible-selected-edge',attempts)
