"""Independent endpoint geometry oracle for actual 31-step shelf source export.
This compares each object by its stable lesson name, never the concatenated
scene's size or vertex count. Not a GUI input receipt.
"""
import json,hashlib,math,sys,copy
from pathlib import Path
import numpy as np
def need(cond,msg):
    if not cond:raise AssertionError(msg)
def close(a,b,msg,tol=4e-6):
    need(np.shape(a)==np.shape(b) and np.allclose(a,b,atol=tol,rtol=0),msg)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def rotation(e):
    x,y,z=e
    X=np.array([[1,0,0],[0,math.cos(x),-math.sin(x)],[0,math.sin(x),math.cos(x)]])
    Y=np.array([[math.cos(y),0,math.sin(y)],[0,1,0],[-math.sin(y),0,math.cos(y)]])
    Z=np.array([[math.cos(z),-math.sin(z),0],[math.sin(z),math.cos(z),0],[0,0,1]])
    return Z@Y@X
def state(mesh,snapshot):
    result={}
    for row in snapshot:
        key,loc,rot,scale,name=row;need(name not in result,'duplicate actual stable identity')
        data=np.asarray(mesh[key],dtype=float)
        need(data.ndim==2 and data.shape[1]>=7 and len(data)%3==0 and np.isfinite(data).all(),'invalid persisted triangles')
        mat=rotation(rot)
        v=(data[:,:3]*scale)@mat.T+loc
        # Current real shelf triangles have original index order. Retain all
        # duplicated face-corner vertices, do not compare only bounding box.
        result[name]={'key':key,'local':data,'world':v,'loc':np.asarray(loc),'rot':np.asarray(rot),'scale':np.asarray(scale)}
    return result
def rec(shape):
    v=np.asarray(shape['v']);e=np.asarray(shape['e']);f=shape['f'];sel=shape['sel']
    need(shape['mode'] in ('VERT','EDGE','FACE') and len(v)>0,'invalid edit topology')
    need(e.ndim==2 and e.shape[1]==2 and np.all((e>=0)&(e<len(v))),'edge indices')
    need(all(len(q)>=3 and all(0<=i<len(v) for i in q) for q in f),'face indices')
    need(all(len(set(q))==len(q) and all(0<=i<lim for i in q) for q,lim in zip(sel,[len(v),len(e),len(f)])),'selection indices')
    return v,e,f,sel
def world_equal(a,b,msg):
    close(a['world'],b['world'],msg)
def bystander_equal(a,b,msg):
    # No bystander transforms, normals, UV-related corner channel or
    # geometry may change during an operation on a different object.
    for k in ['loc','rot','scale','local','world']:close(a[k],b[k],msg+' '+k,tol=1e-7)
def topology_same(a,b,msg):
    va,ea,fa,sa=rec(a);vb,eb,fb,sb=rec(b)
    close(va,vb,msg+' vertices');need(np.array_equal(ea,eb) and fa==fb,msg+' topology')
def selected_face_normal(row):
    v,e,f,sel=rec(row);need(len(sel[2])==1,'not one selected face')
    p=v[f[sel[2][0]]];N=np.cross(p,np.roll(p,-1,axis=0)).sum(0)
    return N/np.linalg.norm(N)
def edge_pair_set(row,indices):
    e=np.asarray(row['e']);return {tuple(sorted(e[i])) for i in indices}
def extent(q):return np.ptp(q['world'],axis=0)
def center(q):return (q['world'].max(0)+q['world'].min(0))/2
def audit_data(course,meshdata,topology):
    pool,snaps=meshdata;steps=[s for c in course['chapters'] for s in c['steps']]
    need(len(steps)==31 and len(snaps)==32 and len(topology)==31 and snaps[0]==[],'shelf cardinality')
    active=None;states=[state(pool,s) for s in snaps];rows=[];n_bystander=0
    for i,step in enumerate(steps):
        cmd,*args=step['cmd'].split();B,A=states[i],states[i+1];old=active
        if cmd in ('ADD','D'):
            active=step['object'];need(active not in B and set(A)==set(B)|{active},f'step {i+1} wrong object creation')
        else:need(active in B and set(B)==set(A),f'step {i+1} wrong active identity')
        unchanged=set(B)&set(A)-({active} if cmd!='D' else set())
        for name in unchanged:bystander_equal(B[name],A[name],f'step {i+1} bystander {name}')
        n_bystander+=len(unchanged);a=A[active];b=B.get(active)
        t0=topology[i-1] if i else None;t1=topology[i]
        if cmd=='ADD':
            need(len(np.unique(a['world'],axis=0))==8,'ADD real cube vertices')
            close(a['world'].min(0),[-1,-1,-1],'ADD cube min');close(a['world'].max(0),[1,1,1],'ADD cube max')
        elif cmd=='D':
            src=B[old];need(A[old]['key']!=a['key'],'independent D became shared mesh alias');axis='XYZ'.index(args[0]);delta=np.eye(3)[axis]*float(args[1])
            close(a['world'],src['world']+delta,'duplicate actual translated clone')
            close(a['local'],src['local'],'duplicate local geometry/corner channels retained')
            close(a['loc'],src['loc']+delta,'duplicate transform')
            close(a['scale'],src['scale'],'duplicate scale');close(a['rot'],src['rot'],'duplicate rotation')
        elif cmd=='S':
            axis='XYZ'.index(args[0]);factor=float(args[1]);vec=np.ones(3);vec[axis]=factor
            close(a['scale'],b['scale']*vec,'S axis actual scale factor')
            close(a['loc'],b['loc'],'S location');close(a['rot'],b['rot'],'S rotation')
            target=b['world'].copy();target[:,axis]=(target[:,axis]-b['loc'][axis])*factor+b['loc'][axis]
            close(a['world'],target,'S actual world geometry')
        elif cmd=='G':
            vec=np.eye(3)['XYZ'.index(args[0])]*float(args[1])
            close(a['world'],b['world']+vec,'G actual translation');close(a['loc'],b['loc']+vec,'G location')
            close(a['scale'],b['scale'],'G scale')
        elif cmd=='APPLY':
            world_equal(a,b,'APPLY world geometry');close(a['scale'],[1,1,1],'APPLY scale')
        elif cmd=='TAB':
            world_equal(a,b,'TAB geometry');need(t0 is None and t1 is not None,'TAB mode transition')
        elif cmd=='FACE':
            world_equal(a,b,'FACE geometry');topology_same(t0,t1,'FACE')
            close(selected_face_normal(t1),[0,-1,0],'FACE actual -Y normal')
        elif cmd=='BOUNDARY':
            world_equal(a,b,'BOUNDARY geometry');topology_same(t0,t1,'BOUNDARY')
            v,e,f,s=rec(t0);face=f[s[2][0]]
            expected={tuple(sorted((x,y))) for x,y in zip(face,face[1:]+face[:1])}
            vv,ee,ff,ss=rec(t1)
            need(t1['mode']=='EDGE' and edge_pair_set(t1,ss[1])==expected and len(expected)==4,'BOUNDARY actual four selected face outline edges')
        elif cmd=='BEVEL':
            vb,eb,fb,sb=rec(t0);va,ea,fa,sa=rec(t1)
            need(len(sb[1])==4 and len(va)>len(vb) and len(fa)>len(fb),'BEVEL selected real edges/topology growth')
            close(extent(a),extent(b),'BEVEL outer dimensions preserved',tol=2e-5)
            # Mesh edge incidence on result must have closed manifold.
            incidence={}
            for face in fa:
                for x,y in zip(face,face[1:]+face[:1]):
                    k=tuple(sorted((x,y)));incidence[k]=incidence.get(k,0)+1
            need(all(x==2 for x in incidence.values()),'BEVEL manifold shell')
        elif cmd=='CLEAR':
            world_equal(a,b,'CLEAR geometry');topology_same(t0,t1,'CLEAR')
            need(t1['mode']=='EDGE' and all(len(q)==0 for q in t1['sel']),'CLEAR actual deselection and retained edge mode')
        elif cmd=='EXIT':
            world_equal(a,b,'EXIT geometry');need(t0 is not None and t1 is None,'EXIT mode transition')
        else:raise AssertionError('unsupported '+cmd)
        rows.append({'step':i+1,'op':cmd,'active':active,'bystanders':sorted(unchanged),'objectCount':len(A),'extentM':extent(a).tolist(),'centerM':center(a).tolist(),'editTopology':None if t1 is None else [len(t1[k]) for k in ('v','e','f')],'selected':None if t1 is None else [len(q) for q in t1['sel']]})
    # Independent actual terminal bounds derived from course chapter assertions.
    expectation={name:ex for ch in course['chapters'] for name,ex in ch.get('expect',{}).items()}
    need(set(states[-1])==set(expectation),'actual final object names mismatch')
    for name,ex in expectation.items():
        close(extent(states[-1][name]),ex['size'],name+' final size',tol=2e-5)
        close(center(states[-1][name]),ex['center'],name+' final center',tol=2e-5)
    return {'steps':len(rows),'snapshots':len(states),'distinctObjects':len(states[-1]),'unchangedBystanderComparisons':n_bystander,'rows':rows,'scope':'actual Blender export, not GUI execution'}
def audit(coursefile,root):
    report=audit_data(json.load(open(coursefile)),json.load(open(root/'mesh.json')),json.load(open(root/'topology.json')))
    report['courseSha256']=sha(coursefile);report['meshSha256']=sha(root/'mesh.json');report['topologySha256']=sha(root/'topology.json')
    return report
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1]),Path(sys.argv[2])),ensure_ascii=False,indent=2))
