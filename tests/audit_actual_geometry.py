"""Independent source geometry audit for this actual 15-step reference, not a generic engine."""
import json,sys,hashlib,math
from pathlib import Path
import numpy as np
def need(b,msg):
    if not b:raise AssertionError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def close(a,b,tol=1e-6,msg='geometry differs'):need(np.allclose(a,b,rtol=0,atol=tol),msg)
def normal(row):
    face=np.array(row['f'][row['sel'][2][0]])
    p=np.array(row['v'])[face]
    n=np.cross(p,np.roll(p,-1,axis=0)).sum(axis=0)
    return n/np.linalg.norm(n)
def selected(row):
    return np.array(row['v'])[row['sel'][0]]
def inset_dist(row):
    p=selected(row)[:,:2];center=p.mean(0);p=p[np.argsort(np.arctan2(*(p-center)[:,::-1].T))]
    return np.linalg.norm((p+np.roll(p,-1,axis=0))/2-center,axis=1).mean()
def audit(root):
    m=json.load(open(root/'mesh.json'));top=json.load(open(root/'topology.json'))
    need(len(m[1])==16 and len(top)==15 and not m[1][0],'source snapshot count')
    world=[];scales=[];locations=[]
    for r in m[1][1:]:
        need(len(r)==1,'expected one object during actual lesson')
        k,loc,rot,scale,name=r[0];need(name=='笔筒' and not any(rot),'unexpected source object/rotation')
        world.append(np.asarray(m[0][k])[:,:3]*scale+loc)
        scales.append(scale);locations.append(loc)
    def bbox(i):p=world[i-1];return p.min(0),p.max(0)
    need(len(np.unique(world[0],axis=0))==16,'CYL 8-sided cylinder vertices')
    close(np.ptp(world[0],axis=0),[2,2,2])
    close(np.ptp(world[1],axis=0),[.1,.1,.1]);close(scales[1],[.05,.05,.05])
    close(scales[2],[1,1,1]);close(world[1],world[2],msg='APPLY did not preserve world mesh')
    close(np.array(locations[3])-locations[2],[0,0,.05]);close(bbox(4)[0][2],0)
    need(top[:4]==[None]*4 and top[14] is None,'object/edit modes not represented honestly')
    close(world[3],world[4],msg='TAB altered mesh')
    counts=[(len(q['v']),len(q['e']),len(q['f'])) for q in top[4:14]]
    need(counts==[(16,24,10),(16,24,10),(24,40,18),(24,40,18),(32,56,26),(32,56,26),(40,72,34),(48,88,42),(48,88,42),(400,792,394)],'edit topology counts')
    need(top[5]['mode']=='FACE' and top[9]['mode']=='FACE' and len(top[5]['sel'][2])==len(top[9]['sel'][2])==1,'FACE single selected face')
    close(normal(top[5]),[0,0,1]);close(normal(top[9]),[0,0,-1])
    close(inset_dist(top[5])-inset_dist(top[6]),.003,msg='first true in-plane side inward offset')
    close(inset_dist(top[9])-inset_dist(top[10]),.008,msg='second true in-plane side inward offset')
    close(normal(top[7]),[0,-math.sin(math.radians(10)),math.cos(math.radians(10))],msg='R actual 10deg normal')
    e1=selected(top[8]).mean(0)-selected(top[7]).mean(0)
    e2=selected(top[11]).mean(0)-selected(top[10]).mean(0)
    close(e1,[0,0,-.082],msg='E requires world Z, not face normal')
    close(e2,[0,0,.004],msg='E requires world Z, not face normal')
    need(top[12]['mode']=='VERT' and [len(s) for s in top[12]['sel']]==list(counts[-2]),'ALL selected topology')
    close(world[13],world[14],msg='EXIT changed world geometry')
    close(scales[14],[1,1,1])
    lo,hi=bbox(15);need(np.max(np.abs(hi-lo-np.array([.0993,.0993,.1072])))<.002,'course final bounds')
    return {'snapshots':16,'steps':15,'sourceMeshSha256':sha(root/'mesh.json'),'sourceTopologySha256':sha(root/'topology.json'),'editCounts':counts,'inset1m':inset_dist(top[5])-inset_dist(top[6]),'inset2m':inset_dist(top[9])-inset_dist(top[10]),'extrude1m':e1.tolist(),'extrude2m':e2.tolist(),'rotatedNormal':normal(top[7]).tolist(),'finalExtentM':(hi-lo).tolist(),'scope':'actual reference export; not evidence of GUI inputs'}
if __name__=='__main__': print(json.dumps(audit(Path(sys.argv[1])),ensure_ascii=False,indent=2))
