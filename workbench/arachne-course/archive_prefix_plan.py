#!/usr/bin/env python3
"""Experimental archive-only teaching plan for simple flat, identity-node recipes.
No authoring receipts, event timestamps, human shortcut claims or original film.
Reuse existing transaction projection, visibility, and V8 compositing helpers.
"""
import hashlib,json,struct,sys,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
import arachne_transaction_visual as v

def build(archive,root,title):
    archive,root=Path(archive).resolve(),Path(root).resolve()
    with zipfile.ZipFile(archive) as z:
        v.require(len(set(z.namelist()))==len(z.namelist()) and z.testzip() is None,'invalid archive')
        raw=z.read('registration/model.glb')
    final=hashlib.sha256(raw).hexdigest()
    rp=root/'replay.json'; cp=root/'native/capture.json'
    replay,capture=v.load(rp),v.load(cp)
    v.require(replay['finalByteExact'] and capture['status']=='passed' and replay['sourceGLBSha256']==capture['sourceGLBSha256']==final and len(replay['rows'])==len(capture['rows'])>0,'archive replay/capture mismatch')
    v.require(v.sha(root/'states'/replay['rows'][-1]['file'])==final,'final state not identical to archive')
    W,H=capture['width'],capture['height'];rows=[];cursor=0
    for i,(s,c) in enumerate(zip(replay['rows'],capture['rows']),1):
        glb=v.safe_file(root/'states',s['file']);png=v.safe_file(root/'native',c['file'])
        v.require(i==s['index']==c['index'] and v.sha(glb)==s['sha256']==c['inputSha256'] and v.sha(png)==c['nativeCaptureSha256'],'prefix/capture hash mismatch')
        if i>1:v.require(s['before']==replay['rows'][i-2]['sha256'],'broken prefix sequence')
        b=glb.read_bytes();d=json.loads(b[20:20+struct.unpack_from('<I',b,12)[0]])
        nodes=[];count=0
        v.require(set(d['scenes'][d.get('scene',0)]['nodes'])==set(range(len(d['nodes']))),'flat roots required')
        for n,nd in enumerate(d['nodes']):
            v.require(not any(k in nd for k in ('matrix','translation','scale','rotation','children')),'identity transforms required by pilot')
            ps=[]
            for p in d['meshes'][nd['mesh']]['primitives']:
                t=d['accessors'][p['indices']]['count']//3;count+=t;ps.append({'triangleCount':t})
            nodes.append({'node':n,'mesh':nd['mesh'],'worldMatrix':np.eye(4).ravel(order='F').tolist(),'primitives':ps})
        v.require(count==c['triangleCount'] and len(nodes)==c['meshCount']==s['nodes'],'actual viewport triangle inventory mismatch')
        faces,owners,opaque,double=v.geometry(b,{'axis':'glTF right-handed Y up','nodes':nodes,'triangleCount':count})
        project,right,up=v.projection(c['camera'],W,H)
        with Image.open(png) as im:
            v.require(im.mode=='RGBA' and im.size==(W,H),'capture extent mismatch');alpha=np.asarray(im.getchannel('A'));bbox=im.getchannel('A').getbbox()
        v.require(bbox is not None and bbox[0]>1 and bbox[1]>1 and bbox[2]<W-1 and bbox[3]<H-1,'clipped native capture')
        op=s['operation'];typ=op['type'];active=set(op.get('nodes') or [op['node']]);v.require(active<=set(range(len(nodes))),'invalid target');part=faces[np.isin(owners,list(active))];span=np.ptp(part.reshape(-1,3),axis=0)*1000
        projected=project(faces);anchor=v.visible_anchor(projected,owners,opaque,double,active,alpha)
        q=projected[np.isin(owners,list(active))].reshape(-1,3);targetRect=[float(q[:,0].min()),float(q[:,1].min()),float(q[:,0].max()),float(q[:,1].max())]
        if typ=='retopology':
            title_op='构造网格 · '+op['nodeName'];cue=f"{len(op['points'])} 顶点 · {len(op['quads'])} 四边面";detail='尺寸 '+ ' × '.join(f'{span[k]:.1f}' for k in [0,2,1])+' mm';hold=30
        elif typ=='assignMaterial':
            title_op='设置材质 · '+op['name'];cue=f"{len(active)} 个部件 · {op['color']}";detail='';hold=18
        else:raise ValueError('unverified operation in pilot '+typ)
        axes={a:[float(right@x),-float(up@x)] for a,x in zip('XYZ',np.asarray([[1,0,0],[0,0,-1],[0,1,0]]))}
        rows.append({'state':i,'eventIndex':i-1,'phase':1 if i<=4 else 2 if i<=9 else 3,'sourceLine':None,'nativeType':typ,'nativeAlphaBounds':bbox,'png':str(png),'nativeCaptureSha256':c['nativeCaptureSha256'],'checkpointSha256':s['sha256'],'sourceFrame':cursor,'hold':hold,'anchors':{'active':anchor,'source':None},'activeNodes':sorted(active),'sourceNodes':[],'targetRect':targetRect,'sourceObjectName':op['nodeName'],'measuredSizeM':[float(span[k]/1000) for k in [0,2,1]] if typ=='retopology' else None,'axisDirections':axes,'grid':[],'op':{'title':title_op,'status':'工程配方复现 · 非录屏','keys':[],'cue':cue,'detail':detail,'annotation':detail}});cursor+=hold
    chapters=[]
    for r in rows:
        if not chapters or chapters[-1]['phase']!=r['phase']:chapters.append({'phase':r['phase'],'sourceFrame':r['sourceFrame'],'label':f'{r["phase"]:02}'})
    return {'schema':'bams-native-archive-prefix-v1','status':'passed','scope':'exact archive-only recipe prefix; newly derived teaching duration, no historical GUI or authoring receipts','title':title,'width':W,'height':H,'fps':24,'sourceFrames':cursor,'sourceArchiveSha256':v.sha(archive),'sourceGLBSha256':final,'replayReportSha256':v.sha(rp),'nativeReportSha256':v.sha(cp),'v8GitBlob':v.V8_BLOB,'chapters':chapters,'rows':rows}

if __name__=='__main__':
    archive,root,title,out=sys.argv[1:];p=build(archive,root,title);Path(out).write_text(json.dumps(p,ensure_ascii=False,indent=2));print('steps',len(p['rows']),'anchors',sum(r['anchors']['active'] is not None for r in p['rows']),'seconds',p['sourceFrames']/24)
