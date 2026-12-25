#!/usr/bin/env python3
"""Native Arachne mesh-stack authoring helper reused from N23 evidence.
No imported mesh, part-add arrays, generated geometry buffers or Blender.
All geometry edit requests are sent to official CLI with live revision; the
actual native GLB after each mutation is independently captured for validation.
"""
import argparse, hashlib, json, math, os, socket, struct, subprocess, time, urllib.request, zipfile
from pathlib import Path

def sha(b): return hashlib.sha256(b).hexdigest()
def dump(p,v): p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def unpack(b):
    assert b[:4]==b'glTF'; n=struct.unpack_from('<I',b,12)[0]
    d=json.loads(b[20:20+n]); data=b[28+n:] if len(b)>28+n else b''
    return d,data

def rows(d,b,a):
    ac=d['accessors'][a]; bv=d['bufferViews'][ac['bufferView']]; fmt={5126:'f',5125:'I',5123:'H',5121:'B'}[ac['componentType']];size={'SCALAR':1,'VEC3':3}[ac['type']];off=bv.get('byteOffset',0)+ac.get('byteOffset',0)
    return [struct.unpack_from('<'+fmt*size,b,off+i*bv.get('byteStride',struct.calcsize('<'+fmt*size))) for i in range(ac['count'])]

def mesh_info(g,node,primitive=0):
    d,b=unpack(g); v=d['nodes'][node]; p=d['meshes'][v['mesh']]['primitives'][primitive]; pts=rows(d,b,p['attributes']['POSITION']); idx=[z[0] for z in rows(d,b,p['indices'])]
    faces=[idx[i:i+3] for i in range(0,len(idx),3)]; bounds=[(min(p[j] for p in pts),max(p[j] for p in pts)) for j in range(3)]
    return pts,faces,bounds,v

def plane_faces(g,node,side):
    pts,faces,bounds,_=mesh_info(g,node); y=bounds[1][1 if side=='top' else 0]; eps=1e-6
    out=[i for i,f in enumerate(faces) if all(abs(pts[v][1]-y)<eps for v in f)]
    if not out: raise ValueError(('no native cap faces',side,node,bounds))
    return out

class Studio:
    def __init__(self,out,runtime):
        self.out=out;out.mkdir(parents=True,exist_ok=False)
        self.auth=out/'authoring';self.auth.mkdir(); self.cp=out/'checkpoints';self.cp.mkdir()
        self.r=runtime;self.c=runtime/'workspace/workbench/console';self.cli=self.c/'arachne';self.node=runtime/'runtime/node/bin/node'
        self.env={**os.environ,'ARACHNE_DATA_DIR':str(out/'native-data'),'ARACHNE_USER_DATA_DIR':str(out/'user-data'),'ARACHNE_ALLOW_EXTERNAL_DATA':'1','ARACHNE_BROWSER':str(runtime/'runtime/browser/chrome-headless-shell'),'ARACHNE_LINUX_BROWSER_FALLBACK':'chromium','NO_PROXY':'127.0.0.1,localhost','no_proxy':'127.0.0.1,localhost'}
        with socket.socket() as s:s.bind(('127.0.0.1',0));p=s.getsockname()[1]
        self.base=f'http://127.0.0.1:{p}';self.log=(out/'server.log').open('w'); self.start=time.monotonic()
        self.server=subprocess.Popen([str(self.node),str(self.c/'server.mjs'),'--port',str(p)],env=self.env,stdout=self.log,stderr=self.log,cwd=out)
        for _ in range(300):
            try:self.health=self.api('GET','/api/health');break
            except Exception:
                if self.server.poll() is not None: raise RuntimeError('server exited')
                time.sleep(.10)
        else: raise RuntimeError('server timeout')
        self.startupSeconds=time.monotonic()-self.start
        self.steps=[];self.materials=set();self.parts={}
        doc=self.api('POST','/api/projects',{'workflowType':'pbr_paint','projectTemplate':'modeling','name':'N31 SEABREEZE high-waisted shorts'});self.pid=doc['id'];self.rev=doc['revision'];assert self.rev==0
        dump(self.auth/'creation.json',doc)
        src=Path(doc['source']['reviewSource']);self.current=src.read_bytes();assert not any('mesh' in n for n in unpack(self.current)[0].get('nodes',[]))
        self.checkpoint_initial=self.cp/'000.glb';self.checkpoint_initial.write_bytes(self.current)
        print('created empty',self.pid,sha(self.current),flush=True)
    def api(self,method,path,data=None):
        req=urllib.request.Request(self.base+path,method=method,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json','Origin':self.base})
        with urllib.request.urlopen(req,timeout=90) as r: return json.loads(r.read())
    def call(self,*args):
        s=time.monotonic();p=subprocess.run([str(self.cli),'--json',*map(str,args)],env=self.env,cwd=self.out,capture_output=True,text=True,timeout=150)
        if p.returncode:raise RuntimeError((args,p.returncode,p.stdout,p.stderr))
        return json.loads(p.stdout),time.monotonic()-s
    def op(self,label,request):
        index=len(self.steps)+1; f=self.auth/f'op-{index:03}.json';dump(f,{'revision':self.rev,'operation':request})
        print(index,label,request['type'],'...',flush=True)
        r,elapsed=self.call('mesh','--project',self.pid,'--request',f);dump(self.auth/f'receipt-{index:03}.json',r)
        next_rev=r['revision'];assert next_rev==self.rev+1,(self.rev,next_rev)
        self.rev=next_rev
        # Save native archive; only checkpoint GLB retained as independent truth.
        arc=self.cp/f'{index:03}.arcd';receipt,save_time=self.call('project','save','--project',self.pid,'--output',arc)
        with zipfile.ZipFile(arc) as z:
            assert z.testzip() is None; self.current=z.read('registration/model.glb' if 'registration/model.glb' in z.namelist() else 'model.glb')
        p=self.cp/f'{index:03}.glb';p.write_bytes(self.current)
        dump(self.auth/f'save-{index:03}.json',receipt)
        d,b=unpack(self.current); state={'index':index,'revision':self.rev,'label':label,'operation':request['type'],'node':request.get('node'),'file':str(p.relative_to(self.out)),'archive':str(arc.relative_to(self.out)),'archiveSha256':sha(arc.read_bytes()),'sha256':sha(self.current),'bytes':len(self.current),'nativeMeshCount':sum('mesh'in n for n in d['nodes']),'mutationSeconds':elapsed,'saveSeconds':save_time}
        self.steps.append(state);dump(self.out/'progress.json',{'status':'running','initialFile':'checkpoints/000.glb','initialSha256':sha(self.checkpoint_initial.read_bytes()),'steps':self.steps});print(index,self.rev,state['sha256'][:10],round(elapsed,2),round(save_time,2),flush=True)
        return r
    def add(self,label,shape,pos,scale=.15,segments=32):
        d,_=unpack(self.current);node=len(d.get('nodes',[]));self.op('新增 '+label,{'type':'addPrimitive','shape':shape,'position':[pos[0],-pos[2],pos[1]],'scale':scale,'segments':segments})
        pts,faces,bounds,v=mesh_info(self.current,node); assert 'mesh'in v; self.parts[label]=node; print('  raw',label,node,bounds,v.get('translation'),flush=True);return node
    def reshape(self,label,node,size,radial_bottom=None,torus=None):
        pts,faces,bounds,v=mesh_info(self.current,node);mid=[(a+b)/2 for a,b in bounds];span=[b-a for a,b in bounds];moves=[]
        native=json.loads(subprocess.check_output([str(self.node),str(Path(__file__).with_name("native_rows.mjs")),str(self.c),str(self.cp/f"{len(self.steps):03}.glb"),str(node)],env=self.env,text=True))
        for i,p in native["selected"]:
            new=[(p[j]-mid[j])/span[j]*size[j] for j in range(3)]
            if radial_bottom is not None:
                # Original bottom and top ring radius normalized from native GLB.
                t=(p[1]-bounds[1][0])/span[1]; k=1+t*(radial_bottom-1);new[0]*=k;new[2]*=k
            if torus is not None:
                major,tube=torus;rho=math.hypot(p[0]-mid[0],p[2]-mid[2]);old=[math.hypot(q[0]-mid[0],q[2]-mid[2]) for q in pts];r0=(min(old)+max(old))/2;rh=(max(old)-min(old))/2
                nr=major+(rho-r0)*tube/rh;new=[(p[0]-mid[0])*nr/rho,(p[1]-mid[1])/span[1]*(2*tube),(p[2]-mid[2])*nr/rho]
            moves.append([i,[round(float(x),9) for x in new]])
        dump(self.auth/f"native-logical-rows-{len(self.steps)+1:03}.json",native)
        self.op('调整 '+label+' 轮廓',{'type':'vertexPatch','node':node,'primitive':0,'moves':moves})
    def mat(self,label,node,name,color):
        mode='new' if name not in self.materials else 'existing';request={'type':'assignMaterial','node':node,'nodes':[node],'mode':mode,'name':name}
        if mode=='new':request['color']=color
        self.op('赋予 '+label+' '+name,request);self.materials.add(name)
    def cylinder(self,label,pos,d,h,mat,scale=.15):
        node=self.add(label,'cylinder',pos,scale);self.reshape(label,node,(d,h,d));self.mat(label,node,*mat);return node
    def duplicate(self,label,node,delta):
        d,_=unpack(self.current);new=len(d['nodes']);self.op('复制 '+label,{'type':'duplicateObjects','node':node,'nodes':[node],'offset':[delta[0],-delta[2],delta[1]]});self.parts[label]=new;return new
    def finish(self):
        arc=self.out/'final.arcd';save,elapsed=self.call('project','save','--project',self.pid,'--output',arc);dump(self.auth/'final-save.json',save)
        with zipfile.ZipFile(arc) as z: g=z.read('registration/model.glb' if 'registration/model.glb' in z.namelist() else 'model.glb');assert z.testzip() is None
        assert g==self.current; (self.out/'final.glb').write_bytes(g)
        # Native recorded stack, independent of the authoring requests.
        req=self.auth/'history.json';dump(req,{'revision':self.rev,'history':True});history,t=self.call('mesh','--project',self.pid,'--request',req);dump(self.out/'native-history.json',history)
        assert len(history)==len(self.steps),(len(history),len(self.steps))
        report={'status':'native-modeling-completed','project':self.pid,'runtime':self.health,'initialFile':'checkpoints/000.glb','initialSha256':sha(self.checkpoint_initial.read_bytes()),'nativeStackLength':len(history),'steps':self.steps,'parts':self.parts,'finalArchiveSha256':sha(arc.read_bytes()),'finalGlbSha256':sha(g),'finalArchive':'final.arcd','finalGlb':'final.glb','startupSeconds':self.startupSeconds,'modelingAndCheckpointSeconds':time.monotonic()-self.start,'mutationSeconds':sum(r['mutationSeconds'] for r in self.steps),'checkpointSaveSeconds':sum(r['saveSeconds'] for r in self.steps),'finalSaveSeconds':elapsed,'nativeHistorySeconds':t}
        dump(self.out/'report.json',report); print('FINAL ARCHIVE READY',arc,report['finalGlbSha256'],flush=True)
        view,t=self.call('view','--project',self.pid,'--views','hero,front,back','--compare-materials','--size','768','--output',self.out/'hero.png');dump(self.out/'hero-receipt.json',view);report['heroSeconds']=t;report['totalSeconds']=time.monotonic()-self.start;report['heroSha256']=sha((self.out/'hero.png').read_bytes());dump(self.out/'report.json',report)
    def stop(self):
        self.server.terminate()
        try:self.server.wait(timeout=10)
        except subprocess.TimeoutExpired:self.server.kill();self.server.wait()
        self.log.close()


