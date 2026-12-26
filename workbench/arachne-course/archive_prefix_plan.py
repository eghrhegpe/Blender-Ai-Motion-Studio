#!/usr/bin/env python3
"""Experimental flat-root archive-only teaching plan with rigid matrix frames.
Reuse existing transaction projection, visibility and V8 compositing helpers.
No author receipts, historic timestamps or human shortcut claims.
"""
import copy,hashlib,json,math,struct,sys,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
import arachne_transaction_visual as v


def glb_document(b):
    v.require(b[:4]==b'glTF' and struct.unpack_from('<I',b,8)[0]==len(b),'invalid GLB')
    size,kind=struct.unpack_from('<II',b,12)
    v.require(kind==0x4e4f534a,'missing GLB JSON')
    return json.loads(b[20:20+size]),b[20+size:]


def matrix(nd):
    v.require(not any(k in nd for k in ('translation','scale','rotation','children')),'flat matrix-only root required')
    m=np.array(nd.get('matrix',np.eye(4).ravel(order='F')),dtype=float).reshape(4,4,order='F')
    v.require(np.isfinite(m).all() and np.allclose(m[3],[0,0,0,1],atol=1e-9,rtol=0) and np.allclose(m[:3,:3].T@m[:3,:3],np.eye(3),atol=1e-8,rtol=0) and abs(np.linalg.det(m[:3,:3])-1)<1e-8,'non-rigid matrix')
    return m


def geometry_matrix(nd):
    # Native addPrimitive stores its placement as translation, not a matrix.
    # This is only a projection adapter; the stored-frame verifier stays strict.
    if 'translation' not in nd:
        return matrix(nd)
    v.require(not any(k in nd for k in ('matrix','scale','rotation','children')),'mixed or non-rigid primitive placement')
    t=np.asarray(nd['translation'],dtype=float)
    v.require(t.shape==(3,) and np.isfinite(t).all(),'invalid primitive translation')
    m=np.eye(4);m[:3,3]=t
    return m


def verify_matrix_frame(previous,current,changes):
    """Independent JSON/BIN comparison, no topology or material reauthoring."""
    before,bin1=glb_document(previous);after,bin2=glb_document(current)
    v.require(bin1==bin2,'stored frame changed geometry bytes')
    expect=copy.deepcopy(before);seen=set();angles=[];translations=[]
    for change in changes:
        v.require(set(change)=={'node','matrix'},'unsupported stored frame')
        i=change['node'];v.require(type(i) is int and 0<=i<len(expect['nodes']) and i not in seen,'invalid or duplicate transform node');seen.add(i)
        nd=expect['nodes'][i];old=matrix(nd);nd['matrix']=change['matrix'];new=matrix(nd)
        delta=new@np.linalg.inv(old);a=math.degrees(math.acos(float(np.clip((np.trace(delta[:3,:3])-1)/2,-1,1))))
        if a>1e-5:angles.append(round(a,6))
        else:translations.append(round(float(np.linalg.norm(delta[:3,3])*1000),6))
    v.require(expect==after,'stored frame changed nonmatrix data')
    return sorted(seen),sorted(set(angles)),sorted(set(translations))


def build(archive,root,title):
    archive,root=Path(archive).resolve(),Path(root).resolve()
    with zipfile.ZipFile(archive) as z:
        v.require(len(set(z.namelist()))==len(z.namelist()) and z.testzip() is None,'invalid archive')
        raw=z.read('registration/model.glb')
    final=hashlib.sha256(raw).hexdigest();doc,_=glb_document(raw)
    recipe=doc['asset']['extras']['arachneHardSurface'];steps=recipe['steps'];frames=recipe.get('frames',[])
    rp=root/'replay.json';cp=root/'native/capture.json';replay,capture=v.load(rp),v.load(cp)
    v.require(replay['finalByteExact'] and capture['status']=='passed' and replay['sourceGLBSha256']==capture['sourceGLBSha256']==final and len(replay['rows'])==len(capture['rows'])==len(steps)+len(frames)>0,'archive replay/capture mismatch')
    v.require(v.sha(root/'states'/replay['rows'][-1]['file'])==final,'final state not identical to archive')
    W,H=capture['width'],capture['height'];rows=[];cursor=0;recipe_cursor=0;frame_cursor=0;prev_bytes=None;phase=0;previous_category=None
    for i,(s,c) in enumerate(zip(replay['rows'],capture['rows']),1):
        glb=v.safe_file(root/'states',s['file']);png=v.safe_file(root/'native',c['file']);b=glb.read_bytes()
        v.require(i==s['index']==c['index'] and v.sha(glb)==s['sha256']==c['inputSha256'] and v.sha(png)==c['nativeCaptureSha256'],'prefix/capture hash mismatch')
        if i>1:v.require(s['before']==replay['rows'][i-2]['sha256'],'broken prefix sequence')
        d,_=glb_document(b);nodes=[];count=0
        v.require(set(d['scenes'][d.get('scene',0)]['nodes'])==set(range(len(d['nodes']))),'flat roots required')
        for n,nd in enumerate(d['nodes']):
            m=geometry_matrix(nd);ps=[]
            for p in d['meshes'][nd['mesh']]['primitives']:
                t=d['accessors'][p['indices']]['count']//3;count+=t;ps.append({'triangleCount':t})
            nodes.append({'node':n,'mesh':nd['mesh'],'worldMatrix':m.ravel(order='F').tolist(),'primitives':ps})
        v.require(count==c['triangleCount'] and len(nodes)==c['meshCount']==s['nodes'],'actual viewport triangle inventory mismatch')
        faces,owners,opaque,double=v.geometry(b,{'axis':'glTF right-handed Y up','nodes':nodes,'triangleCount':count});project,right,up=v.projection(c['camera'],W,H)
        with Image.open(png) as im:
            v.require(im.mode=='RGBA' and im.size==(W,H),'capture extent mismatch');alpha=np.asarray(im.getchannel('A'));bbox=im.getchannel('A').getbbox()
        v.require(bbox is not None and bbox[0]>1 and bbox[1]>1 and bbox[2]<W-1 and bbox[3]<H-1,'clipped native capture')
        op=s['operation'];typ=op['type'];angles=[];translations=[]
        if typ=='matrixFrame':
            v.require(frame_cursor<len(frames) and frames[frame_cursor]['at']==recipe_cursor==s['recipeAnchor'] and frames[frame_cursor]['changes']==op['changes'] and s['committedMeshOperation'] is False and prev_bytes is not None,'stored frame not bound to embedded recipe')
            active,angles,translations=verify_matrix_frame(prev_bytes,b,op['changes']);active=set(active);frame_cursor+=1
        else:
            v.require(recipe_cursor<len(steps) and op==steps[recipe_cursor] and s.get('recipeStep',recipe_cursor+1)==recipe_cursor+1,'operation not bound to embedded recipe');recipe_cursor+=1
            active=set(op.get('nodes') or [op['node']])
        v.require(active<=set(range(len(nodes))),'invalid target');part=faces[np.isin(owners,list(active))];span=np.ptp(part.reshape(-1,3),axis=0)*1000
        projected=project(faces);anchor=v.visible_anchor(projected,owners,opaque,double,active,alpha)
        q=projected[np.isin(owners,list(active))].reshape(-1,3);targetRect=[float(q[:,0].min()),float(q[:,1].min()),float(q[:,0].max()),float(q[:,1].max())]
        measured=None;detail=''
        if typ=='retopology':
            title_op='构造网格 · '+op['nodeName'];cue=f"{len(op['points'])} 顶点 · {len(op['quads'])} 四边面";measured=[float(span[k]/1000) for k in [0,2,1]];hold=30;category='form'
        elif typ=='loft':
            title_op='截面放样 · '+op['nodeName'];cue=f"{len(op['sections'])} 截面 · {op['segments']} 分段";measured=[float(span[k]/1000) for k in [0,2,1]];hold=30;category='form'
        elif typ=='addPrimitive':
            shape=op['shape'];title_op='添加基础形体 · '+op['nodeName'];cue='原生形体 '+shape;measured=[float(span[k]/1000) for k in [0,2,1]];hold=24;category='form'
        elif typ=='vertexPatch':
            title_op='调整顶点 · '+op['nodeName'];cue=f"{len(op['moves'])} 个顶点位置";measured=[float(span[k]/1000) for k in [0,2,1]];hold=36;category='shape'
        elif typ=='vertexBevel':
            title_op='顶点倒角 · '+op['nodeName'];cue=f"{op['mm']:g} mm · {op.get('segments',1) if op.get('roundCorners') else 1} 段";hold=36;category='corner'
        elif typ in ('extrude','inset'):
            title_op=('挤出' if typ=='extrude' else '内插')+' · '+op['nodeName'];cue=f"{op['mm']:+g} mm";hold=42;category='surface'
        elif typ=='assignMaterial':
            title_op='设置材质 · '+op['name'];cue=f"{len(active)} 个部件 · {op['color']}";hold=18;category='material'
        elif typ=='matrixFrame':
            title_op='存档刚体变换';parts=[f'{len(active)} 个部件'];
            if angles:parts.append('转角 '+ '/'.join(f'{a:g}°' for a in angles))
            if translations:parts.append('平移 '+ '/'.join(f'{a:g}mm' for a in translations))
            cue=' · '.join(parts);hold=48;category='matrix'
        else:raise ValueError('unverified operation in pilot '+typ)
        if measured:detail='尺寸 '+' × '.join(f'{span[k]:.1f}' for k in [0,2,1])+' mm'
        if capture.get('profile','cardcase')=='cardcase':phase=1 if i<=4 else 2 if i<=9 else 3
        elif category!=previous_category:phase+=1
        previous_category=category
        axes={a:[float(right@x),-float(up@x)] for a,x in zip('XYZ',np.asarray([[1,0,0],[0,0,-1],[0,1,0]]))}
        rows.append({'state':i,'eventIndex':i-1,'phase':phase,'sourceLine':None,'nativeType':typ,'nativeAlphaBounds':bbox,'png':str(png),'nativeCaptureSha256':c['nativeCaptureSha256'],'checkpointSha256':s['sha256'],'sourceFrame':cursor,'hold':hold,'anchors':{'active':anchor,'source':None},'activeNodes':sorted(active),'sourceNodes':[],'targetRect':targetRect,'sourceObjectName':op['nodeName'],'measuredSizeM':measured,'axisDirections':axes,'grid':[],'recipeStep':recipe_cursor if typ!='matrixFrame' else None,'matrixFrameAt':recipe_cursor if typ=='matrixFrame' else None,'committedMeshOperation':typ!='matrixFrame','matrixAnglesDegrees':angles,'matrixTranslationsMm':translations,'op':{'title':title_op,'status':'工程配方复现 · 非录屏','keys':[],'cue':cue,'detail':detail,'annotation':detail}});cursor+=hold;prev_bytes=b
    v.require(recipe_cursor==len(steps) and frame_cursor==len(frames),'incomplete embedded recipe')
    chapters=[]
    for r in rows:
        if not chapters or chapters[-1]['phase']!=r['phase']:chapters.append({'phase':r['phase'],'sourceFrame':r['sourceFrame'],'label':f'{r["phase"]:02}'})
    return {'schema':'bams-native-archive-prefix-v1','status':'passed','scope':'exact archive-only recipe prefix and stored rigid frame; newly derived teaching duration, no historical GUI or authoring receipts','title':title,'width':W,'height':H,'fps':24,'sourceFrames':cursor,'sourceArchiveSha256':v.sha(archive),'sourceGLBSha256':final,'replayReportSha256':v.sha(rp),'nativeReportSha256':v.sha(cp),'v8GitBlob':v.V8_BLOB,'recipeOperations':len(steps),'storedMatrixFrames':len(frames),'chapters':chapters,'rows':rows}

if __name__=='__main__':
    archive,root,title,out=sys.argv[1:];p=build(archive,root,title)
    with Path(out).open('x',encoding='utf-8') as f:json.dump(p,f,ensure_ascii=False,indent=2)
    print('steps',len(p['rows']),'anchors',sum(r['anchors']['active'] is not None for r in p['rows']),'seconds',p['sourceFrames']/24)
