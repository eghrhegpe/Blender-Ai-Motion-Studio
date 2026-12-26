"""Independent actual desk edit-S raw frame projection and optional HUD reference audit."""
from __future__ import annotations
import argparse,hashlib,json,math,re,xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
from PIL import Image
if __package__:from .audit_desk_edit_scale import EDIT_S,world,need,close
else:from audit_desk_edit_scale import EDIT_S,world,need,close
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def boxes(p):return [p[0],p[1],p[0]+p[2],p[1]+p[3]]
def inside(inner,outer,tol=1e-4):return inner[0]>=outer[0]-tol and inner[1]>=outer[1]-tol and inner[2]<=outer[2]+tol and inner[3]<=outer[3]+tol
def separate(a,b,pad=2):
    return a[2]+pad<=b[0] or b[2]+pad<=a[0] or a[3]+pad<=b[1] or b[3]+pad<=a[1]
def px_rect(r):
    return tuple([math.floor(r[0]),math.floor(r[1]),math.ceil(r[2]),math.ceil(r[3])])
def text_list(svg):
    root=ET.parse(svg).getroot();out=[]
    def visit(n,x=0.,y=0.):
        t=n.get('transform')
        if t:
            m=re.fullmatch(r'translate\(\s*([.\d+-]+)[\s,]+([.\d+-]+)\s*\)',t)
            if m:x+=float(m[1]);y+=float(m[2])
        if n.tag.endswith('text'):
            out.append((''.join(n.itertext()),x+float(n.get('x','0')),y+float(n.get('y','0'))))
        for ch in n:visit(ch,x,y)
    visit(root);return [r for r in out if r[0]],root
def focus(seq,keys,cue):
    ids=[];i=0
    for k in keys:
        n=seq.index(k,i);ids.append(n);i=n+1
    return ids.index(cue) if cue in ids else -1
def geometry_rect(pool,snaps,top,i,facts):
    old,new=snaps[i-1],snaps[i]
    t0,t1=top[i-2],top[i-1]
    p=np.asarray(t0['v']);target=np.asarray(t1['v'])
    q=facts['actualPhase'];t=0. if q<.48 else max(0.,min(1.,(q-.47)/1.15));u=t*t*(3-2*t)
    active=p+(target-p)*u
    independent=np.vstack([*(world(pool,row) for row in old[:-1]),active])
    c=facts['camera'];x=np.array(c['origin'])+c['zoom']*independent@np.array([c['right'], -np.asarray(c['up'])]).T
    r=[*x.min(0),*x.max(0)]
    xactive=np.array(c['origin'])+c['zoom']*active@np.array([c['right'],-np.asarray(c['up'])]).T
    return r,[*xactive.min(0),*xactive.max(0)],u
def audit(rawdir,export,compiler,shared=None):
    pool,snaps=json.loads((export/'mesh.json').read_bytes());top=json.loads((export/'topology.json').read_bytes())
    timeline={s['frame']:s for s in json.loads(compiler.read_bytes())['samples']}
    source=json.loads((rawdir/'manifest.json').read_bytes())['frames'];byFrame={f['sourceFrame']:f for f in json.loads((shared/'manifest.json').read_bytes())['frames']} if shared else {}
    out=[];geometry=[];total=changed=0;axis={'popup':0,'header':0,'rail':0,'unknown':0};headers=[];suppress=[]
    for row in source:
        n=row['frame'];fact_path=rawdir/row['evidence'];raw_path=rawdir/row['raw'];f=json.loads(fact_path.read_bytes());i=f['step']['index']
        need(sha(raw_path)==row['rawSha256'] and sha(fact_path)==row['evidenceSha256'],'raw manifest SHA '+str(n))
        q=timeline[n];need(q['stepIndex']==i and q['snapshotIndex']==f['snapshotIndex'] and abs(q['phase']-f['actualPhase'])<1e-8,'independent timing/step '+str(n))
        for k in ('frame','local','fps','sceneTime','cueIndex','cueText'):need(q[k]==f['timing'][k],'actual timing '+str(n)+' '+k)
        if i in EDIT_S:
            predicted,pred_active,u=geometry_rect(pool,snaps,top,i,f);actual=boxes(f['modelRect'])
            error=float(np.max(np.abs(np.array(predicted)-actual)));need(error<=2.,'combined source projection mismatch '+str(n))
            geometry.append({'frame':n,'step':i,'phase':f['actualPhase'],'ease':u,'globalRectErrorPx':error,'predictedActiveRect':pred_active,'combinedActualRect':actual})
        if not shared:continue
        a=byFrame[n];png=shared/('frame-%06d.png'%n);svg=shared/('frame-%06d.svg'%n)
        need(a['sourceFrame']==n and a['sourceStep']==i and a['snapshotIndex']==f['snapshotIndex'],'shared source timing')
        need(sha(png)==a['compositeSha256'] and sha(fact_path)==a['factsSha256'] and sha(raw_path)==a['rawSha256'],'shared source SHA')
        img=Image.open(raw_path);new=Image.open(png);need(img.mode=='RGB' and img.size==new.size,'raw RGB geometry extent')
        A=np.array(img);B=np.array(new.convert('RGB'));h,w=A.shape[:2];d=np.any(A!=B,2)
        hdu=a['hud'];headers.append(hdu['header']);need(hdu['level']=='equivalent-derived' and not hdu['hasHistoricalKeys'],'falsely verified GUI')
        texts,root=text_list(svg);head=[t[0] for t in texts if t[2]<100]
        need(head==[hdu['header'][key] for key in ('title','credit','theme')],'static header leaked operation')
        need(any(t[0]==f['step']['chapterTitle'] and t[2]>=h-60 for t in texts),'stage rail missing')
        need(not any('已实测' in t[0] and '未实测' not in t[0] for t in texts),'unearned GUI label')
        guards=a['geometry']['protectedRects'];needed=[boxes(v) for v in [f.get('modelRect'),f.get('axisGizmoRect'),(f.get('detail') or {}).get('panelRect')] if v and v[2]>0 and v[3]>0]
        need(all(any(inside(r,g) for g in guards) for r in needed),'actual source protection omitted')
        popups=[p for p in hdu['popups'] if p.get('rect')]
        for g in guards:
            need(all(separate(g,p['rect']) for p in popups),'popup overlaps geometry protection')
            x,y,u,v=px_rect(g);count=(u-x)*(v-y);err=int(d[y:v,x:u].sum());total+=count;changed+=err;need(err==0,'protected source RGB changed '+str(n))
        pm=np.zeros((h,w),dtype=bool)
        for pop in popups:
            x,y,u,v=px_rect(pop['rect']);pm[max(0,y-2):min(h,v+2),max(0,x-2):min(w,u+2)]=True
        if f['step']['op'] in ('G','S','D','R'):
            guide=(A[:,:,0].astype(np.uint32)<<16)|(A[:,:,1].astype(np.uint32)<<8)|A[:,:,2];mask=np.isin(guide,[0xf56178,0x96d661,0x5daaff])&d
            rail=np.zeros((h,w),dtype=bool);rail[h-44:]=True
            hdr=np.zeros((h,w),dtype=bool);backdrop=hdu['headerBackdrop'];pad=backdrop['margin']+backdrop['halo']
            for x,y,u,v in backdrop['boxes']:hdr[max(0,y-pad):min(h,v+pad+1),max(0,x-pad):min(w,u+pad+1)]=True
            axis['popup']+=int((mask&pm).sum());axis['header']+=int((mask&hdr).sum());axis['rail']+=int((mask&rail).sum());axis['unknown']+=int((mask&~(rail|hdr|pm)).sum())
        key=next(p for p in hdu['popups'] if p['kind']=='keys')
        expected=focus(f['step']['keys'],key['keys'],f['timing']['cueIndex']);need(expected==key['focusIndex'],'wrong source cue')
        colors=[x.get('fill') for x in root.iter() if x.tag.endswith('rect') and x.get('height')=='38' and x.get('rx')=='6']
        if key['mode']=='suppressed-no-safe-space':suppress.append([n,i]);need(not colors,'hidden popup rendered keycaps')
        else:need(colors==['#99f0dc' if k==expected else '#152731' for k in range(len(key['keys']))],'wrong source focus color')
        if i in EDIT_S:
            target=snaps[i][-1][4];need(hdu['objectName']==target,'wrong edit target')
            need(any(target in name and y>=100 for name,x,y in texts),'edit target not visible')
            dim=next(p for p in hdu['popups'] if p['kind']=='dimensions');k='XYZ'.index(f['step']['args'][0]);span=np.ptp(np.asarray(top[i-1]['v']),axis=0)[k]*1000
            need(f['step']['args'][0]+' '+str(round(float(span),4)).removesuffix('.0')+' mm' in dim['value'],'wrong edit endpoint size')
        out.append({'frame':n,'step':i,'keyVisible':key['mode']!='suppressed-no-safe-space'})
    if shared:
        need(all(h==headers[0] for h in headers),'static header drift')
        need(axis['popup']==0 and axis['unknown']==0,'guide line covered by popup or unexplained region')
    return {'captureFrames':len(source),'editScaleProjectionFrames':len(geometry),'maxCombinedProjectionErrorPx':max((x['globalRectErrorPx'] for x in geometry),default=None),'intermediateEditScaleFrames':sum(0<x['ease']<1 for x in geometry),'scope':'Combined source scene bounds and exact protected RGB; not independent target silhouette or GUI receipt','projection':geometry,'hudFrames':len(out),'protectedPixelSamples':total,'changedProtectedPixelSamples':changed,'axisGuideAffected':axis,'keysSuppressed':suppress,'staticHeader':headers[0] if headers else None}
def main():
    p=argparse.ArgumentParser();p.add_argument('raw',type=Path);p.add_argument('export',type=Path);p.add_argument('compiler',type=Path);p.add_argument('--shared',type=Path);a=p.parse_args()
    print(json.dumps(audit(a.raw,a.export,a.compiler,a.shared),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
