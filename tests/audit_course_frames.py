"""Actual 15-step shared HUD visual and evidence audit.
Capture legacy controls when possible; compare actual source bytes rather than simulated geometry.
Usage: python ... RAW COMPOSE [--legacy-required]
"""
import argparse,hashlib,math,json,re,xml.etree.ElementTree as ET
from pathlib import Path
from collections import defaultdict
import numpy as np
from PIL import Image

def need(ok,msg):
    if not ok: raise AssertionError(msg)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def texts(svg):
    root=ET.parse(svg).getroot();result=[]
    def walk(node,x=0.,y=0.):
        trans=node.get('transform')
        if trans:
            m=re.fullmatch(r'translate\(\s*([.\d+-]+)[\s,]+([.\d+-]+)\s*\)',trans)
            if m:x+=float(m[1]);y+=float(m[2])
        if node.tag.endswith('text'):
            result.append((''.join(node.itertext()),x+float(node.get('x','0')),y+float(node.get('y','0')),float(node.get('font-size','0'))))
        for child in node:walk(child,x,y)
    walk(root);return [r for r in result if r[0]]
def keycap_colors(svg):
    root=ET.parse(svg).getroot();return [n.get('fill') for n in root.iter() if n.tag.endswith('rect') and n.get('height')=='38' and n.get('rx')=='6']
def expected_focus(sequence,keys,cue):
    mapping=[];i=0
    for key in keys:
        at=sequence.index(key,i);mapping.append(at);i=at+1
    return mapping.index(cue) if cue in mapping else -1
def rect(r):
    return [r[0],r[1],r[0]+r[2],r[1]+r[3]]
def check_rect(r,w,h):
    return len(r)==4 and all(math.isfinite(x) for x in r) and 0<=r[0]<r[2]<=w and 0<=r[1]<r[3]<=h
def cover(a,b,tol=0.01):
    return b[0]<=a[0]+tol and b[1]<=a[1]+tol and b[2]>=a[2]-tol and b[3]>=a[3]-tol
def separated(a,b,pad=0):
    return a[2]+pad<=b[0] or b[2]+pad<=a[0] or a[3]+pad<=b[1] or b[3]+pad<=a[1]
def compare(A,B,r):
    x,y,u,v=[math.floor(r[0]),math.floor(r[1]),math.ceil(r[2]),math.ceil(r[3])]
    return int(np.any(A[y:v,x:u]!=B[y:v,x:u],axis=2).sum()),(u-x)*(v-y)
def audit(rawdir,outdir,legacy_required=False,legacy_dir=None):
    rawm=json.loads((rawdir/'manifest.json').read_bytes())
    m=json.loads((outdir/'manifest.json').read_bytes())
    source={q['frame']:q for q in rawm['frames']}
    oldrefs={q['frame']:q for q in json.loads((legacy_dir/'manifest.json').read_bytes())} if legacy_dir else {}
    records=[];headers=[];steps=set();changed=total=0;old_checks=0;axisGuideAffected=defaultdict(int);axisGuideSamples=0
    for f in m['frames']:
        n=f['sourceFrame'];stem='frame-%06d'%n;entry=source[n]
        raw=rawdir/(stem+'.raw.png');factsfile=rawdir/(stem+'.json');facts=json.loads(factsfile.read_bytes())
        out=outdir/(stem+'.png');svg=outdir/(stem+'.svg')
        step=facts['step']['index'];steps.add(step);prefix='step %d frame %d: '%(step,n)
        need(sha(raw)==f['rawSha256']==entry['rawSha256'],prefix+'raw source mutated')
        need(sha(factsfile)==f['factsSha256']==entry['evidenceSha256'],prefix+'facts binding mutated')
        need(sha(out)==f['compositeSha256'],prefix+'composite digest')
        need(f['sourceStep']==step and f['snapshotIndex']==facts['snapshotIndex'] and f['sourceFps']==facts['timing']['fps'],prefix+'timing/source alignment changed')
        A0=Image.open(raw);B0=Image.open(out);need(A0.mode=='RGB' and B0.size==A0.size,prefix+'RGB/canvas changed')
        A=np.array(A0);B=np.array(B0.convert('RGB'));h,w=A.shape[:2]
        hdu=f['hud'];header=hdu['header'];headers.append(header)
        need(hdu['level'] in ('equivalent-derived','procedural') and not hdu['hasHistoricalKeys'],prefix+'unearned GUI label')
        need(not any(header.get(k) for k in ['operation','status','keys','cue','detail','value']),prefix+'dynamic information in fixed header')
        t=texts(svg);top=[q for q in t if q[2]<100]
        need([q[0] for q in top]==[header['title'],header['credit'],header['theme']],prefix+'top actual text not static')
        need(any(q[0]==facts['step']['chapterTitle'] and q[2]>=h-60 for q in t),prefix+'chapter not displayed in real stage rail')
        need(not any(q[0]=='已实测' or ('已实测' in q[0] and '未实测' not in q[0]) for q in t),prefix+'unearned GUI text')
        if facts['step']['op'] in ('G','R'):
            # Independently detect actual full-bright native axis line RGB outside the model/axis gizmo.
            # Existing bottom fade is purely presentation; track and distinguish it.
            changed_rgb=np.any(A!=B,axis=2)
            for rgb in ([245,97,120],[150,214,97],[93,170,255]):
                mask=np.all(A==rgb,axis=2);affected=mask&changed_rgb;axisGuideSamples+=int(mask.sum())
                axisGuideAffected['rail']+=int(affected[h-44:].sum());axisGuideAffected['aboveRail']+=int(affected[:h-44].sum())
            need(axisGuideAffected['aboveRail']==0,prefix+'actual axis guide changed above rail')
        guards=f['geometry']['protectedRects']
        need(all(check_rect(r,w,h) for r in guards),prefix+'invalid protection rectangle')
        # Match independent source authority: actual reported model, axis, embedded detail.
        required={}
        for name,r in [('model',facts.get('modelRect')),('axes',facts.get('axisGizmoRect')),('detail',(facts.get('detail') or {}).get('panelRect'))]:
            if r and r[2]>0 and r[3]>0:required[name]=rect(r)
        need('axes' in required,prefix+'lost source coordinate axes')
        need(all(any(cover(r,g) for g in guards) for r in required.values()),prefix+'geometry protection excludes actual source bounds')
        popup_rects=[p['rect'] for p in hdu['popups'] if p.get('rect')]
        need(all(check_rect(r,w,h) for r in popup_rects),prefix+'bad popup extent')
        for g in guards:
            need(all(separated(g,r,2) for r in popup_rects),prefix+'popup overlaps capture protection')
            diff,npx=compare(A,B,g);total+=npx;changed+=diff;need(diff==0,prefix+'protected source pixels modified')
        for i,r in enumerate(popup_rects):need(all(separated(r,s,2) for s in popup_rects[:i]),prefix+'overlapping popups')
        for pop in hdu['popups']:
            if pop['kind']=='keys':
                seq=facts['step']['keys'];keys=pop['keys'];cue=facts['timing']['cueIndex']
                focus=expected_focus(seq,keys,cue)
                need(pop.get('focusIndex')==focus,prefix+'focus not original cue')
                need(pop.get('cueText')==facts['timing']['cueText'],prefix+'cue text mismatch')
                actual_colors=keycap_colors(svg);wanted=[] if pop.get('mode')=='suppressed-no-safe-space' else ['#99f0dc' if i==focus else '#152731' for i,k in enumerate(keys)]
                need(actual_colors==wanted,prefix+'wrong highlighted key or misleading confirmed GUI fill')
            if pop.get('mode')=='suppressed-no-safe-space':continue
            if pop['kind']=='keys':
                need('等效推导' in pop.get('displayLabel','') and pop.get('scope')=='等效推导 · 未实测',prefix+'visible key label or evidence missing uncertainty')
                need(facts['step']['op']=='BEVEL' or '滚轮' not in pop.get('displayLabel',''),prefix+'unrelated operation received wheel instruction')
                for k in pop['keys']:
                    q=[q for q in t if q[0]==k]
                    need(len(q)==1 and q[0][3]>=14,prefix+'missing/duplicate/unreadable actual key '+k)
                    r=pop['rect'];need(r[0]<=q[0][1]<=r[2] and r[1]<=q[0][2]<=r[3],prefix+'key outside popup')
            if pop['kind']=='dimensions':
                q=[q for q in t if q[0]==pop['value']]
                need(len(q)==1 and q[0][3]>=10,prefix+'missing/duplicate/unreadable dimensions')
        oldref=oldrefs.get(n);oldfile=oldref['file'] if oldref else facts.get('legacyViewportFile')
        if oldfile:
            old=(legacy_dir if oldref else rawdir)/oldfile;need(sha(old)==(oldref['sha256'] if oldref else facts['legacyViewportSha256']),prefix+'legacy reference SHA')
            oldrgb=np.array(Image.open(old).convert('RGB'))[:,:w]
            need(oldrgb.shape==A.shape,prefix+'legacy viewport extent')
            for name,r in required.items():
                # Existing raw seam deliberately removes legacy top bar and duplicate detail TEXT;
                # visible geometry/panel/axes below that old bar must be unchanged.
                rr=[r[0],max(54,r[1]),r[2],r[3]]
                if rr[1]<rr[3]:
                    d,_=compare(A,oldrgb,rr);need(d==0,prefix+'raw seam changed legacy '+name+' pixels')
            old_checks+=1
        elif legacy_required:need(False,prefix+'missing actual legacy control')
        records.append({'focus':next((p.get('focusIndex') for p in hdu['popups'] if p['kind']=='keys'),None),'step':step,'frame':n,'op':facts['step']['op'],'snapshot':facts['snapshotIndex'],'stage':facts['step']['chapterTitle'],'popupKinds':[p['kind']+':'+p['mode'] for p in hdu['popups']],'level':hdu['level'],'headerMaskY':hdu['headerBackdrop']['maxY']})
    need(steps==set(range(1,16)),'not all 15 source steps')
    need(all(h==headers[0] for h in headers),'fixed header changed between steps/chapters')
    return {'frames':len(records),'allSteps':sorted(steps),'staticHeader':headers[0],'protectedPixelSamples':total,'changedProtectedPixelSamples':changed,'legacyControlFrames':old_checks,'axisGuideAffected':dict(axisGuideAffected),'axisGuideSamples':axisGuideSamples,'records':records}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('rawdir',type=Path);p.add_argument('outdir',type=Path);p.add_argument('--legacy-required',action='store_true');p.add_argument('--legacy-dir',type=Path);a=p.parse_args()
    print(json.dumps(audit(a.rawdir,a.outdir,a.legacy_required,a.legacy_dir),ensure_ascii=False,indent=2))
