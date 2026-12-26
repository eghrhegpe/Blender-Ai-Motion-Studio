"""Offline bounded first-hit candidate selection on SHA-verified native GLB.

No name-based conditions or invented geometry. Supported case: opaque,
single-sided, root-node positive-TRS indexed triangles, exact visible source
prefix. Unsupported or ambiguous data fail closed. Native runtime hit tests
remain authoritative: this selects cameras, not native-render proof.
"""
import math
import struct
import numpy as np
from arachne_glb_bounds import _binary_payload,_position_rows,step_world_bounds,_vector
from arachne_visibility_candidates import close_candidates
from arachne_full import require
from itertools import product

def _indices(doc,payload,index,vertex_count):
    require(type(index) is int and 0<=index<len(doc['accessors']),'invalid index accessor')
    a=doc['accessors'][index];ctype=a.get('componentType')
    enc={5121:('B',1),5123:('H',2),5125:('I',4)}
    require(a.get('type')=='SCALAR' and ctype in enc and not a.get('normalized') and 'sparse' not in a,'unsupported index accessor')
    fmt,n=enc[ctype];vi=a.get('bufferView')
    require(type(vi) is int and 0<=vi<len(doc['bufferViews']),'missing index bufferView')
    v=doc['bufferViews'][vi];count=a.get('count');start=v.get('byteOffset',0);extent=v.get('byteLength');offset=a.get('byteOffset',0);stride=v.get('byteStride',n)
    require(v.get('buffer')==0 and all(type(x) is int for x in (count,start,extent,offset,stride)) and count>0 and count%3==0 and start>=0 and extent>0 and offset>=0 and stride==n and (start+offset)%n==0 and start+extent<=len(payload) and offset+count*n<=extent,'index accessor exceeds bound GLB buffer')
    indices=np.asarray(struct.unpack_from('<'+str(count)+fmt,payload,start+offset),dtype=np.int64)
    require(int(indices.max())<vertex_count,'index exceeds vertex count')
    return indices.reshape(-1,3)

def source_meshes(doc,binary,steps,end):
    payload=_binary_payload(doc,binary);triangles=[];vertices=[];bounds=[];seen=set()
    require(type(end) is int and 0<end<=len(steps),'invalid visible prefix')
    for step in steps[:end]:
        idx=step['node']
        require(idx not in seen,'repeated node in source prefix');seen.add(idx)
        expected=step_world_bounds(doc,binary,step)
        node=doc['nodes'][idx];mesh=doc['meshes'][node['mesh']]
        x,y,z,w=_vector(node.get('rotation',[0,0,0,1]),4)
        scale=_vector(node.get('scale',[1,1,1]),3);trans=_vector(node.get('translation',[0,0,0]),3)
        require(min(scale)>0,'negative native scale not supported by visibility proof')
        R=np.array([[1-2*y*y-2*z*z,2*x*y-2*z*w,2*x*z+2*y*w],[2*x*y+2*z*w,1-2*x*x-2*z*z,2*y*z-2*x*w],[2*x*z-2*y*w,2*y*z+2*x*w,1-2*x*x-2*y*y]],dtype=np.float64)
        vs=[];ts=[]
        for primitive in mesh['primitives']:
            m=primitive.get('material')
            require(type(m) is int and 0<=m<len(doc.get('materials',[])),'missing native material')
            material=doc['materials'][m]
            require(material.get('alphaMode','OPAQUE')=='OPAQUE' and not material.get('doubleSided')
                    and not material.get('extensions',{}).get('KHR_materials_transmission'),'unsupported occluder material')
            require(primitive.get('mode',4)==4 and not primitive.get('targets') and 'indices' in primitive,'indexed triangles required for visibility proof')
            local=np.asarray(_position_rows(doc,payload,primitive['attributes']['POSITION']),dtype=np.float64)
            world=(local*np.array(scale))@R.T+np.array(trans)
            ids=_indices(doc,payload,primitive['indices'],len(world))
            vs.append(world);ts.append(world[ids])
        vert=np.concatenate(vs);tri=np.concatenate(ts);box=np.array([vert.min(0),vert.max(0)])
        require(np.allclose(box,expected,atol=1e-10,rtol=1e-10),'visibility world positions differ from verified bounds')
        vertices.append(vert);triangles.append(tri);bounds.append(box)
    return PrefixRaycast(triangles,vertices,np.asarray(bounds))

class PrefixRaycast:
    """Front-face intersections with a slab broad phase; exact prefix n only."""
    def __init__(self,triangles,vertices,bounds):
        self.triangles=triangles;self.vertices=vertices;self.bounds=bounds

    def first_hit(self, eye, direction, n):
        eye=np.asarray(eye,dtype=np.float64);direction=np.asarray(direction,dtype=np.float64)
        length=np.linalg.norm(direction)
        require(type(n) is int and 0<n<=len(self.bounds) and np.all(np.isfinite(eye)) and np.isfinite(length) and length>1e-12,'invalid ray')
        ray=direction/length;bb=self.bounds[:n]
        # Exact parallel-axis broad-phase handling; not a substituted epsilon denominator.
        near=np.full(n,-np.inf);far=np.full(n,np.inf);valid=np.ones(n,dtype=bool)
        for ax in range(3):
            if abs(ray[ax])<1e-14:
                valid&=(eye[ax]>=bb[:,0,ax]-1e-10)&(eye[ax]<=bb[:,1,ax]+1e-10)
            else:
                a=(bb[:,0,ax]-eye[ax])/ray[ax];b=(bb[:,1,ax]-eye[ax])/ray[ax]
                near=np.maximum(near,np.minimum(a,b));far=np.minimum(far,np.maximum(a,b))
        indices=np.flatnonzero(valid&(far>=np.maximum(near,1e-7)-1e-10))
        best_t=math.inf;best_step=None
        for j in indices:
            if near[j]>best_t+1e-7:continue
            tri=self.triangles[j];v0=tri[:,0];e1=tri[:,1]-v0;e2=tri[:,2]-v0
            h=np.cross(ray,e2);det=np.einsum('ij,ij->i',e1,h);front=det>1e-10
            inv=np.divide(1.,det,out=np.zeros_like(det),where=front);sv=eye-v0
            u=inv*np.einsum('ij,ij->i',sv,h);q=np.cross(sv,e1);v=inv*(q@ray);t=inv*np.einsum('ij,ij->i',e2,q)
            valid=front&(u>=-1e-9)&(v>=-1e-9)&(u+v<=1+1e-9)&(t>1e-7)
            if not valid.any():continue
            hit=float(t[valid].min())
            if hit<best_t-1e-7:best_t=hit;best_step=int(j+1)
            elif abs(hit-best_t)<=1e-7:best_t=min(best_t,hit);best_step=None
        return best_step

    def center_hit(self,camera,n):
        eye=np.array(camera['eye']);center=self.bounds[n-1].mean(0)
        return self.first_hit(eye,center-eye,n)

    def target_proof(self,camera,n,margin=.84):
        eye=np.array(camera['eye']);target=np.array(camera['target']);bb=self.bounds
        if np.any(np.all((eye>=bb[:n,0]-.003)&(eye<=bb[:n,1]+.003),axis=1)):return None
        f=target-eye;f/=np.linalg.norm(f);r=np.cross(f,[0,1,0]);r/=np.linalg.norm(r);u=np.cross(r,f);tan=math.tan(math.radians(camera['fov']/2));aspect=16/9
        box=bb[n-1];center=box.mean(0);vertices=self.vertices[n-1]
        samples=np.vstack([center,vertices[np.round(np.linspace(0,len(vertices)-1,6)).astype(int)]])
        if self.center_hit(camera,n)!=n:return None
        hits=sum(self.first_hit(eye,p-eye,n)==n for p in samples)
        if hits<4:return None
        points=np.array(list(product(*zip(*box))))-eye;depth=points@f
        if depth.min()<=.05:return None
        screen=np.c_[(points@r)/(depth*tan*aspect),(points@u)/(depth*tan)]
        lo,hi=screen.min(0),screen.max(0)
        if abs(screen).max()>margin+1e-10:return None
        # Candidate target must remain below the V6 205px top HUD gradient
        # and above the existing 20px progress area at 1280x720.
        if hi[1]>1-2*205/720 or lo[1]<-1+2*20/720:return None
        grid=sum(self.first_hit(eye,f+x*tan*aspect*r+y*tan*u,n)==n
                 for x in np.linspace(lo[0],hi[0],5) for y in np.linspace(lo[1],hi[1],5))
        if grid<5:return None
        return {'step':n,'centerFirstHit':n,'vertexRaysHit':int(hits),'vertexRaysTotal':7,'gridRaysHit':int(grid),'gridRaysTotal':25,
                'projectedBoundsNDC':[lo.tolist(),hi.tolist()]}

def choose_terminal_close(plan,raycast):
    """Discover a terminal pair of representative states, occluded from all existing wide center rays.

    The optional experiment changes only that suffix if both exact historical
    prefixes support one shared close camera. No camera candidate is selected
    for a single hidden state elsewhere (e.g. an earlier connector).
    """
    frames=plan['frames'];end=plan['sourceStart']+plan['sourceStepCount']-1
    steps=[end-1,end];start=plan['sourceStart']
    if end-start<3:raise ValueError('terminal visibility group requires four chapter states')
    wide=[r for r in frames if r['sourceStep'] in steps]
    if not wide or sorted({r['sourceStep'] for r in wide})!=steps or not all(r['representative'] for r in wide):raise ValueError('terminal pair must already be representative')
    blockers=[]
    for r in wide:
        n=r['sourceStep'];blocker=raycast.center_hit(r['camera'],n)
        if blocker is None or blocker>=n:raise ValueError('terminal pair is not demonstrably blocked in every initial wide center ray')
        blockers.append({'frame':r['frame'],'step':n,'firstHitStep':blocker})
    group_steps=list(range(end-3,end+1))
    rows=close_candidates(raycast.bounds[np.array(group_steps)-1].tolist(),plan['sourceCamera'])
    for idx,row in enumerate(rows):
        proofs=[]
        for n in steps:
            evidence=raycast.target_proof(row['camera'],n)
            if evidence is None:break
            proofs.append(evidence)
        if len(proofs)==len(steps):
            return {**row,'steps':steps,'groupSteps':group_steps,'candidateCount':len(rows),'selectedIndex':idx,
                    'sampleProof':proofs,'wideCenterBlockers':blockers,
                    'basis':'original GLB opaque indexed triangle front-face hits in exact visible prefix; native first-hit verification required'}
    raise ValueError('no shared terminal camera passed bounded first-hit proof')


AUTO_VISIBILITY_POLICY = 'first-blocked-pair-v1'

def safe_anchor_samples(raycast,camera,n):
    """Require at least one sampled first-hit ray in the renderer's safe HUD band.

    The projected sample and its first-hit point share the same perspective
    pixel. Actual native position, clipping, pixel alpha and first-hit remain
    independently verified in the renderer/QA; this is only a planner gate.
    """
    eye=np.asarray(camera['eye'],dtype=np.float64)
    f=np.asarray(camera['target'],dtype=np.float64)-eye;f/=np.linalg.norm(f)
    r=np.cross(f,[0,1,0]);r/=np.linalg.norm(r);u=np.cross(r,f)
    tan=math.tan(math.radians(camera['fov']/2));aspect=16/9
    box=raycast.bounds[n-1];vertices=raycast.vertices[n-1]
    samples=np.vstack([box.mean(0),vertices[np.round(np.linspace(0,len(vertices)-1,6)).astype(int)]])
    safe=[]
    for p in samples:
        delta=p-eye;depth=float(delta@f)
        if depth<=.05:continue
        px=(float(delta@r)/(depth*tan*aspect)+1)*640
        py=(1-float(delta@u)/(depth*tan))*360
        if not (0<=px<1280 and 255<=py<=666):continue
        if raycast.first_hit(eye,delta,n)==n:safe.append([float(px),float(py)])
    return {'safeAnchorRaysHit':len(safe),'safeAnchorPixel':safe[0]} if safe else None

def choose_first_blocked_pair(plan,raycast):
    """Find the first consecutive representative pair genuinely center-blocked.

    Retain the original wide rows except this pair. The group uses the pair
    and up to two preceding chapter source states, retaining the exact
    earlier visible prefix. Refuse rather than silently choose a later pair
    when the first proven blocked pair has no shared camera.
    """
    start=plan['sourceStart'];end=start+plan['sourceStepCount']-1
    frames=plan['frames'];by_step={}
    for row in frames:by_step.setdefault(row['sourceStep'],[]).append(row)
    blocked={}
    for n in range(start,end+1):
        hold=by_step.get(n,[])
        if not hold or not all(r['representative'] for r in hold):continue
        hits=[raycast.center_hit(r['camera'],n) for r in hold]
        if all(type(hit) is int and hit<n for hit in hits):
            blocked[n]=[{'frame':r['frame'],'step':n,'firstHitStep':hit}
                        for r,hit in zip(hold,hits)]
    pair=next(([n,n+1] for n in range(start,end) if n in blocked and n+1 in blocked),None)
    if pair is None:raise ValueError('no consecutive representative pair is demonstrably blocked in all wide center rays')
    group_steps=list(range(max(start,pair[0]-2),pair[-1]+1))
    candidates=close_candidates(raycast.bounds[np.array(group_steps)-1].tolist(),plan['sourceCamera'])
    for idx,row in enumerate(candidates):
        # The established visibility-close presentation is a true low view.
        if row['elevationDegrees']>0:continue
        proofs=[]
        for n in pair:
            evidence=raycast.target_proof(row['camera'],n)
            if evidence is None:break
            anchors=safe_anchor_samples(raycast,row['camera'],n)
            if anchors is None:break
            proofs.append({**evidence,**anchors})
        if len(proofs)==len(pair):
            return {**row,'policy':AUTO_VISIBILITY_POLICY,'steps':pair,'groupSteps':group_steps,
                    'candidateCount':len(candidates),'selectedIndex':idx,'sampleProof':proofs,
                    'wideCenterBlockers':[r for n in pair for r in blocked[n]],
                    'basis':'original GLB opaque indexed triangle front-face hits in exact visible prefix; native first-hit verification required'}
    raise ValueError('first blocked representative pair has no shared low camera with safe target anchor')
