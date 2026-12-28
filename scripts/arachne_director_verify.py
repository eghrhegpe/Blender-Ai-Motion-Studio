#!/usr/bin/env python3
"""Verify only a derived native camera preview. Cannot register full Releases."""
from pathlib import Path
import argparse, json, math, hashlib, subprocess, struct, shutil, re
from arachne_v8_bundle import source,video_probe,require,sha,verify_glass_provenance,verify_glass_frame,preview_manifest_digest
from arachne_director_plan import N20_RAIL_SPANS,CHECKOUT_V1,CHECKOUT_VIEW,CLOCK_CASE_VIEW,RUG_VIEW,chapter_view_step,dense_chapter_view,verify_teaching_plan,SEMANTIC_POLICIES,EXACT_PIXEL_POLICY
from arachne_glb_bounds import verified_document,step_world_bounds
from arachne_timing_projection import from_camera_plan

def _values(x,n):
    require(isinstance(x,list) and len(x)==n and all(isinstance(v,(int,float)) and math.isfinite(v) for v in x),'invalid detail numeric vector')
    return x

def _same(a,b,tol=1e-6):
    return len(a)==len(b) and all(abs(x-y)<=tol for x,y in zip(a,b))

def _camera_check(actual,planned):
    require(actual['projection']==planned['projection'],'detail projection mismatch')
    for key in ('eye','target','up'):
        require(_same(_values(actual[key],3),_values(planned[key],3)),'detail camera readback mismatch: '+key)
    require(abs(actual['fov']-planned['fov'])<=1e-6,'detail fov mismatch')
    if actual['projection']=='orthographic':
        require(abs(actual['orthoHeight']-planned['orthoHeight'])<=1e-6,'detail orthographic height mismatch')

def _project_box(bounds,camera,w,h):
    import itertools
    sub=lambda a,b:[x-y for x,y in zip(a,b)]
    dot=lambda a,b:sum(x*y for x,y in zip(a,b))
    cross=lambda a,b:[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
    def norm(a):
        d=math.hypot(*a);require(d>1e-8,'degenerate detail direction');return [x/d for x in a]
    forward=norm(sub(camera['target'],camera['eye']))
    right=norm(cross(forward,camera['up']));up=cross(right,forward)
    require(camera['projection']=='perspective','detail proof supports perspective only')
    t=math.tan(math.radians(camera['fov']/2));require(t>0,'invalid detail fov')
    pts=[]
    for p in itertools.product(*zip(*bounds)):
        v=sub(p,camera['eye']);z=dot(v,forward);require(z>0,'detail box behind camera')
        pts.append(((1+dot(v,right)/(z*t*w/h))*w/2,(1-dot(v,up)/(z*t))*h/2))
    return [min(p[0] for p in pts),min(p[1] for p in pts),max(p[0] for p in pts),max(p[1] for p in pts)]

def _check_rect(rect,w,h):
    l,t,r,b=_values(rect,4)
    require(0<=l<r<=w and 0<=t<b<=h,'detail rectangle clipped')
    return rect

def _pixel_in(point,rect,margin=2):
    return rect[0]-margin<=point[0]<=rect[2]+margin and rect[1]-margin<=point[1]<=rect[3]+margin

def _raw_image(path,w,h,filters=None,pix_fmt='rgba'):
    cmd=['ffmpeg','-v','error','-threads','1','-i',str(path)]
    if filters:cmd+=['-vf',filters]
    raw=subprocess.check_output(cmd+['-frames:v','1','-f','rawvideo','-pix_fmt',pix_fmt,'-'])
    require(len(raw)==w*h*(4 if pix_fmt=='rgba' else 3),'raw detail decode extent')
    return raw

def _raw_evidence(path,expected_hash,w,h,decode=True):
    require(path.is_file() and sha(path)==expected_hash,'raw native detail SHA mismatch')
    head=path.read_bytes()[:26]
    require(head[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',head[16:24])==(w,h) and head[25]==6,'native detail not expected RGBA PNG')
    return _raw_image(path,w,h) if decode else None

def _alpha_overlap(raw,w,rect):
    l,t,r,b=rect
    return any(any(raw[(y*w+l)*4+3:(y*w+r)*4:4]) for y in range(t,b))

def _affine(v,x,y,sx,sy):
    return [k*(sx if i%2==0 else sy)+(x if i%2==0 else y) for i,k in enumerate(v)]

def _expected_crop(rect,w,h,margin=1.16,portrait=False):
    l,t,r,b=rect;cx=(l+r)/2;cy=(t+b)/2
    cw=min(math.floor(min(w/3,h/4))*3,math.ceil(max(r-l+4,(b-t+4)*.75)/3)*3) if portrait else min(w,math.ceil((max(r-l+4,(b-t+4)*w/h) if margin is None else max(r-l,(b-t)*w/h)*margin)/16)*16);ch=cw*4//3 if portrait else cw*9//16
    roundjs=lambda v:math.floor(v+.5)
    left=roundjs(max(0,min(w-cw,cx-cw/2)));top=roundjs(max(0,min(h-ch,cy-ch/2)))
    require(left<=l and top<=t and left+cw>=r and top+ch>=b,'detail crop clips native target')
    return [left,top,cw,ch]


DENSE_HUD_CONTEXT={"left":12,"top":72,"width":1024,"height":576}
DENSE_HUD_RAIL=[1052,180,1256,666]
FULLFRAME_TEACHING_POLICY='native-wide-teaching-rail-v1'
CLOCKSHOP_RAIL='n20-continuous-rail-v1'
SOFA_RAIL='n19-sofa-continuous-rail-v1'

def _schedule_transition(j, count, w=1280, h=720, settled_width=832,base=None):
    """Independent editorial timing from real held states; no renderer imports."""
    require(isinstance(j,int) and isinstance(count,int) and 0<=j<count and count>=12,
            'invalid detail transition hold')
    smooth=lambda z:z*z*(3-2*z)
    if j<4:
        ease=smooth(j/3);opacity=0;phase='enter'
    elif j>=count-4:
        ease=smooth((count-1-j)/3);opacity=0;phase='exit'
    else:
        ease=1;opacity=min(1,(j-3)/2,(count-4-j)/2);phase='hold'
    roundjs=lambda v:math.floor(v+.5)
    origin=base or {'left':0,'top':0,'width':w,'height':h}
    cw=roundjs((origin['width']-(origin['width']-settled_width)*ease)/16)*16;ch=cw*9//16
    ctx={'left':roundjs(origin['left']+(12-origin['left'])*ease),'top':roundjs(origin['top']+(140-origin['top'])*ease),'width':cw,'height':ch}
    require(cw*h==ch*w and ctx['left']+cw<=w and ctx['top']+ch<=h,
            'invalid full-context transition extent')
    return {'holdIndex':j,'holdCount':count,'phase':phase,'ease':ease,
            'popupOpacity':opacity,'contextTransform':ctx}

def _is_span(plan):
    return plan['sourceGroup'].get('kind')=='verified-native-chapter-span'

def _bound_geometry(plan):
    return _is_span(plan) or plan.get('layoutPrefix')=='verified-first-chapter-layout-v1'

def _group_representatives(plan):
    group=plan['sourceGroup']
    return group['repSteps'] if _is_span(plan) else group['layout']['repSteps']

def _detail_layout(plan,manifest=None):
    # Layout contract derives from the independently verified camera policy,
    # not a claimed manifest width. Historical V6/V7 preserve exact values.
    auto=plan.get('semanticPolicy') in SEMANTIC_POLICIES or (plan.get('visibilityClose') or {}).get('policy')=='first-blocked-pair-v1'
    policy=(manifest or {}).get('detailLayoutPolicy')
    require(policy in (None,'tight-native-v1','adaptive-native-v2') and (policy is None or auto),'invalid detail layout policy')
    if policy in ('tight-native-v1','adaptive-native-v2'):return (752,370,208,None)
    return (752,362,204,1.08) if auto else (832,346,195,1.16)

def _linked_detail_steps(plan):
    selected=_group_representatives(plan)[:3]
    cfg=plan.get('visibilityClose') or {}
    if cfg.get('policy')=='first-blocked-pair-v1':
        selected=[n for n in selected if n not in cfg['steps']]
    return selected

def _planned_range(plan,data,digests):
    if not _is_span(plan):return 1,plan['sourceStepCount'],plan['sourceStepCount']
    group=plan['sourceGroup']
    start,end,count=group.get('start'),group.get('end'),plan.get('sourceStepCount')
    require(all(type(x) is int for x in (start,end,count))
            and 1<=start<=end<=len(data['steps']) and count==end-start+1
            and plan.get('sourceStart')==start and plan.get('prebuiltContextCount')==start-1,
            'chapter span count/range/prebuilt context mismatch')
    require(plan.get('glbSha256')==digests['glbSha256'],'chapter plan not bound to verified GLB')
    expected=[i+1 for i,row in enumerate(data['steps']) if row['chapter']==group['chapter']]
    require(expected==list(range(start,end+1)),'span does not equal original source chapter')
    return start,end,count

def _dense_step(plan,m,step):
    cut=plan.get('chapterView') or {}
    return bool(m.get('nativeHudFit') and (m.get('captureSampling') or
                (dense_chapter_view(cut) and cut['start']<=step<=cut['end'])))

def _transition_records(plan,m,selected,required=False):
    """Reject missing/tampered schedule or false fade claims before pixel decoding."""
    rows=plan['frames'];frames=m['frames']
    any_trans=any(f.get('detailTransition') is not None for f in frames)
    if not any_trans:
        require(not required,'required smooth transition evidence missing')
        return {}
    require(bool(selected),'unrequested detail transitions')
    if required:
        full_steps={c['step'] for c in m.get('detailCaptures',[]) if c.get('mode')=='full-frame'}
        require(selected==[st for st in _linked_detail_steps(plan) if st not in full_steps],
                'auto-transition representatives disagree with proven layout')
    wanted={}
    settled_width,_,_,_=_detail_layout(plan)
    for st in selected:
        indices=[i for i,r in enumerate(rows) if r['sourceStep']==st]
        require(indices and indices==list(range(indices[0],indices[0]+len(indices))),
                'transition hold not contiguous')
        base=DENSE_HUD_CONTEXT if _dense_step(plan,m,st) else None
        for j,i in enumerate(indices):wanted[i]=_schedule_transition(j,len(indices),settled_width=settled_width,base=base)
    for i,f in enumerate(frames):
        tr=f.get('detailTransition')
        if i not in wanted:
            require(tr is None,'unplanned transition evidence')
            continue
        exp=wanted[i]
        require(isinstance(tr,dict),'selected frame missing editorial transition')
        for k in ('holdIndex','holdCount','phase','popupOpacity','contextTransform'):
            require(tr.get(k)==exp[k],f'transition {k} disagrees with editorial schedule')
        require(isinstance(tr.get('ease'),(int,float)) and math.isfinite(tr['ease'])
                and abs(tr['ease']-exp['ease'])<1e-10,'transition easing disagrees with schedule')
        require(tr.get('layoutWideFile')==f'layout-wide/{i+1:06d}.png',
                'transition layout path mismatch')
        require(isinstance(tr.get('layoutWideSha256'),str) and len(tr['layoutWideSha256'])==64,
                'transition layout SHA missing')
        pop=f.get('detailPopover');reason=f.get('detailSuppressed')
        opacity=exp['popupOpacity']
        if opacity==0:
            require(pop is None and reason=='transition-only','popup visible before safe settled layout')
        else:
            require(pop and reason is None,'planned settled popup not visible')
            require(pop.get('popupOpacity')==opacity,'popup opacity disagrees with editorial schedule')
            require((pop.get('x'),pop.get('y'))==(864,272),'popup placement drift')
            require(pop.get('contextTransform')==exp['contextTransform']
                    and pop.get('layoutWideFile')==tr['layoutWideFile']
                    and pop.get('layoutWideSha256')==tr['layoutWideSha256'],
                    'popup/transition context mismatch')
        ref=tr.get('fadeReference')
        if opacity==.5:
            require(isinstance(ref,dict) and ref.get('baseFile')==f'fade-proof/base-{i+1:06d}.png'
                    and ref.get('opaqueFile')==f'fade-proof/opaque-{i+1:06d}.png'
                    and all(isinstance(ref.get(k),str) and len(ref[k])==64
                            for k in ('baseSha256','opaqueSha256')),'missing half-opacity reference')
        else:
            require(ref is None,'unexpected fade evidence')
    return wanted

def _check_context(original,layout,ctx,w,h):
    x,y,cw,ch=(ctx[k] for k in ('left','top','width','height'))
    require(not _alpha_overlap(layout,w,(0,0,w,y))
            and not _alpha_overlap(layout,w,(0,y,x,y+ch))
            and not _alpha_overlap(layout,w,(x+cw,y,w,y+ch))
            and not _alpha_overlap(layout,w,(0,y+ch,w,h)),
            'context geometry extends outside full-source placement')
    scaled=_raw_image(original,cw,ch,f'format=rgba,scale={cw}:{ch}:flags=lanczos')
    alpha_mae=sum(sum(abs(a-b) for a,b in zip(scaled[j*cw*4+3:(j+1)*cw*4:4],
                   layout[((y+j)*w+x)*4+3:((y+j)*w+x+cw)*4:4])) for j in range(ch))/(cw*ch)
    require(alpha_mae<=5,'context resize alpha mismatch (possible source crop/masking)')
    # Compare RGB on common opaque pixels, independent of premultiplied-edge
    # behavior in the two resamplers. Sample a sparse pixel grid for speed.
    e=n=0
    for j in range(0,ch,4):
        for k in range(0,cw,4):
            a=(j*cw+k)*4;b=((y+j)*w+x+k)*4
            if scaled[a+3]>=250 and layout[b+3]>=250:
                e+=sum(abs(scaled[a+c]-layout[b+c]) for c in range(3));n+=3
    require(n>0 and e/n<=5,'context RGB differs from full native source resize')
    return alpha_mae,e/n

HUD_SCRIM={'baseHeight':720,'textThroughY':171,'transparentFromY':205,'rgb':[16,29,36],'topAlpha':237,'textAlpha':230}
STATIC_SCRIM={'policy':'measured-compact-header-v1','baseHeight':720,'coreMargin':4,'halo':18,'columnGap':64,'rgb':[16,29,36],'alpha':237}

def _static_header_assets(m,render,w,h):
    """Independently reconstruct the master's measured mask from exact
    rasterized glyph pixels, not arbitrary supplied boxes or a full-width matte.
    """
    import numpy as np
    require(m.get('hudBackdrop')==STATIC_SCRIM and m.get('hudPresentation')=='static-floating-hud-v1','unexpected static header policy')
    p=m.get('staticHeader')
    require(isinstance(p,dict) and p.get('policy')==STATIC_SCRIM['policy'],'missing static header evidence')
    header=p.get('header',{})
    require(all(isinstance(header.get(k),str) and header[k] for k in ('title','credit','theme')) and
            all(header.get(k)=='' for k in ('operation','status','detail','cue','value')) and header.get('keys')==[],
            'nonstatic or incomplete editorial header')
    for f in m['frames']:
        require(f.get('hud',{}).get('header')==header,'header changed during chapter span')
    svg=render/'static-header.svg'
    require(svg.is_file() and sha(svg)==p.get('svgSha256'),'static header SVG digest mismatch')
    text=svg.read_text(encoding='utf-8')
    require('<svg ' in text and text.endswith('</svg>') and '<image' not in text and 'url(#fade)' not in text
            and len(text)<16000,'unexpected content in static header SVG')
    import html
    require(all(html.escape(header[k],quote=True) in text or html.escape(header[k],quote=False) in text for k in ('title','credit','theme')),
            'static header does not contain declared labels')
    glyph=np.frombuffer(_raw_evidence(render/'static-header.png',p.get('rasterSha256'),w,h),np.uint8).reshape(h,w,4)
    mask=np.frombuffer(_raw_evidence(render/'static-header-mask.png',p.get('maskSha256'),w,h),np.uint8).reshape(h,w,4)
    occupied=glyph[:,:,3]>0;yy,xx=np.where(occupied)
    require(len(xx)>0 and int(yy.max())<60,'static header glyphs enter operation row')
    layout=p.get('layout')
    require(isinstance(layout,dict) and layout.get('policy')=='pinned-raster-credit-gap-v1'
            and layout.get('gap')==12,'missing independently visible header layout gap')
    bounds=[layout.get(k) for k in ('titleBounds','creditBounds','themeBounds')]
    for box in bounds:
        require(isinstance(box,list) and len(box)==4 and all(type(q) is int for q in box)
                and 0<=box[0]<=box[2]<w and 0<=box[1]<=box[3]<60
                and occupied[box[1]:box[3]+1,box[0]:box[2]+1].any(),'header layout bounds have no actual glyph pixels')
    for k,a,b in (('titleCreditGap',bounds[0],bounds[1]),('creditThemeGap',bounds[1],bounds[2])):
        gap=b[0]-a[2]-1
        require(gap>=12 and gap==layout.get(k)
                and not occupied[min(a[1],b[1]):max(a[3],b[3])+1,a[2]+1:b[0]].any(),
                'actual header text gap is not empty')

    scale=h/720;gap=max(1,math.ceil(64*scale));margin=max(1,math.ceil(4*scale));halo=max(2,math.ceil(18*scale))
    columns=np.flatnonzero(occupied.any(axis=0));runs=np.split(columns,np.flatnonzero(np.diff(columns)>gap)+1)
    boxes=[];expected=np.zeros((h,w),dtype=np.uint8)
    Y,X=np.ogrid[:h,:w]
    for run in runs:
        l,r=int(run[0]),int(run[-1]);ys=np.flatnonzero(occupied[:,l:r+1].any(axis=1));t,b=int(ys[0]),int(ys[-1]);boxes.append([l,t,r,b])
        dx=np.maximum(0,np.maximum(l-margin-X,X-r-margin));dy=np.maximum(0,np.maximum(t-margin-Y,Y-b-margin))
        u=np.maximum(0,1-np.hypot(dx,dy)/halo)
        alpha=np.floor(237*u*u*(3-2*u)+.5).astype(np.uint8)
        expected=np.maximum(expected,alpha)
    require(np.array_equal(mask[:,:,3],expected) and
            (mask[:,:,:3][expected>0]==[16,29,36]).all() and (mask[:,:,:3][expected==0]==0).all(),
            'static measured mask differs from glyph-derived mask')
    max_y=int(np.where(expected>0)[0].max())
    require(max_y<170 and int(expected[occupied].min())==237 and p.get('boxes')==boxes
            and p.get('glyphPixels')==len(xx) and p.get('glyphMaxY')==int(yy.max()) and p.get('minGlyphAlpha')==237
            and p.get('affectedPixels')==int((expected>0).sum()) and p.get('maxY')==max_y
            and p.get('margin')==margin and p.get('halo')==halo,'static measured header evidence mismatch')
    # The existing weakest palette foreground over worst-case white remains >=4.5.
    def lum(rgb):
        x=np.asarray(rgb,dtype=float)/255
        return float((np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)*[.2126,.7152,.0722]).sum())
    dark=(np.array([16,29,36])*237+255*18)/255
    require(min((lum(c)+.05)/(lum(dark)+.05) for c in ([215,183,124],[241,231,211],[155,241,221],[210,194,252],[141,162,166]))>=4.5,'static header contrast floor')
    return glyph,mask

def _verify_static_header_pixels(layout,actual,w,h,assets):
    import numpy as np
    A=np.frombuffer(layout,np.uint8).reshape(h,w,4)[:170]
    B=np.frombuffer(actual,np.uint8).reshape(h,w,4)[:170]
    glyph,mask=(x[:170].astype(float) for x in assets)
    keep=A[:,:,3]==255
    # The static band has no floating operations, leaders or new geometry.
    alpha=mask[:,:,3:4]/255
    surface=A[:,:,:3]*(1-alpha)+mask[:,:,:3]*alpha
    a=glyph[:,:,3:4]/255;expected=surface*(1-a)+glyph[:,:,:3]*a
    delta=np.abs(expected-B[:,:,:3])
    n=int(keep.sum())*3
    contrast=int((keep & (mask[:,:,3]>=200)&((A[:,:,:3].max(axis=2)-surface.max(axis=2))>=50)).sum())
    return float(delta[keep].sum()),n,contrast


from functools import lru_cache

@lru_cache(maxsize=8)
def _pinned_background_band(v8_dir,w,h,band):
    """Render only the original pinned V8 background, not a substitute
    setting or the teaching video. No supplied output pixels are trusted."""
    import hashlib
    require(v8_dir is not None,'empty native header requires pinned external V8 background')
    v8=(Path(v8_dir)/'lesson-visuals.mjs').resolve();raw=v8.read_bytes()
    pin=hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
    require(pin=='590ad52aaef95db5e66cc5150ce9d190803174a6','wrong pinned V8 background source')
    script="""
import {pathToFileURL} from 'node:url';
import {createRequire} from 'node:module';
const require=createRequire(process.cwd()+'/package.json'),sharp=require('sharp');
const {background}=await import(pathToFileURL(process.argv[1]));
let s='';for await(const c of process.stdin)s+=c;
const {grid,w,h,band}=JSON.parse(s);
const png=await sharp(background({kind:'operation'},{grid},w,h)).resize(w,h).png().toBuffer();
process.stdout.write(await sharp(png).extract({left:0,top:0,width:w,height:band}).ensureAlpha().raw().toBuffer());
"""
    result=subprocess.check_output(['node','--input-type=module','-e',script,str(v8)],
        input=json.dumps({'grid':[],'w':w,'h':h,'band':band}).encode(),cwd=Path(__file__).resolve().parents[1])
    require(len(result)==w*band*4,'unexpected pinned background raster extent')
    return result

def _verify_empty_static_header(layout,actual,w,h,assets,frame,render,v8_dir,measured_band_only=False):
    """A genuinely empty native top band still must show real V8 mask+glyph
    pixels over an independently generated pinned background."""
    import numpy as np
    glyph,mask=assets
    occupied=mask[:,:,3]>0
    band=int(np.where(occupied)[0].max())+1
    A=np.frombuffer(layout,np.uint8).reshape(h,w,4)
    B=np.frombuffer(actual,np.uint8).reshape(h,w,4)
    # Semantic full-chapter framing verifies the actual measured header band
    # rather than an unrelated 170px region; the exact background and glyph
    # pixel checks below still cover every pixel of that measured band.
    require(not np.any(A[:band if measured_band_only else 170,:,3]),'native top band is not entirely transparent')
    tr=frame.get('detailTransition') or frame.get('detailFullFrame') or {}
    # Narrow layout-prefix proof: in this actual band no grid reaches the
    # compact header. Regenerate the *pinned V8* radial background without
    # grid and require exact equality on every recorded band pixel. Any line
    # or camera/overlay collision reaching this band fails closed.
    supplied=tr.get('headerBackgroundGrid')
    bg=_pinned_background_band(v8_dir,w,h,band)
    C=np.frombuffer(bg,np.uint8).reshape(band,w,4).astype(float)
    require(np.all(C[:,:,3]==255),'pinned background band not opaque')
    for key in ('headerBackgroundFile','headerBackgroundSha256','headerBackgroundGrid'):
        require((key in tr)==(supplied is not None),'partial native header background binding')
    if supplied is not None:
        rel=f"header-background/{frame['outputFrame']+1:06d}.png"
        require(tr['headerBackgroundFile']==rel,'wrong native background file path')
        D=np.frombuffer(_raw_evidence(render/rel,tr['headerBackgroundSha256'],w,h),np.uint8).reshape(h,w,4)
        require(np.array_equal(C,D[:band]),'recorded native background differs from pinned recomposition')
    g=glyph[:band].astype(float);m=mask[:band].astype(float)
    a=m[:,:,3:4]/255
    surface=C[:,:,:3]*(1-a)+m[:,:,:3]*a
    a=g[:,:,3:4]/255
    expected=surface*(1-a)+g[:,:,:3]*a
    actual=B[:band,:,:3].astype(float)
    select=occupied[:band]
    require(np.array_equal(actual[~select],C[:,:,:3][~select]),'native empty-header background or operation collision outside measured mask')
    glyph_select=g[:,:,3]>0
    n=int(select.sum())*3;gn=int(glyph_select.sum())*3
    require(n>=300 and gn>=300,'empty native header has insufficient actual scrim/glyph pixels')
    error=float(np.abs(expected-actual)[select].sum())
    glyph_error=float(np.abs(expected-actual)[glyph_select].sum())
    require(error/n<=3 and glyph_error/gn<=3,'empty native header differs from independently rendered V8 background/scrim/glyph')
    return error,n,gn

def _scrim_alpha(y,h):
    py=y*720/h
    def smooth(u):return u*u*(3-2*u)
    if py<=171:return math.floor(237-7*smooth(py/171)+.5)
    if py>=205:return 0
    return math.floor(230*(1-smooth((py-171)/34))+.5)

def _scrim_rgb(pixel,y,h):
    a=_scrim_alpha(y,h)
    return [math.floor((pixel[c]*(255-a)+HUD_SCRIM['rgb'][c]*a)/255+.5) for c in range(3)]

def _verify_header_backdrop(layout,actual,w,h):
    # Right of the left HUD, below top-right chapter title, above the card.
    # Use only opaque native pixels; light backgrounds distinguish actual
    # scrim compositing from a metadata claim with no image modification.
    e=n=contrast_samples=0
    for y in range(45,171,4):
        for x in range(900,1150,4):
            k=(y*w+x)*4
            if layout[k+3]>=250:
                expected=_scrim_rgb(layout[k:k+3],y,h)
                e+=sum(abs(actual[k+c]-expected[c]) for c in range(3));n+=3
                if max(layout[k:k+3])-max(expected)>=50:contrast_samples+=1
    return e,n,contrast_samples

def _check_composited_context(layout,actual,w,h,backdrop=False):
    # HUD is above, progress axis below. Native model should remain visible in
    # the central canvas, aside from the thin locator/outline in settled frames.
    e=n=0
    for y in range(170,h-66,4):
        for x in range(0,w,4):
            k=(y*w+x)*4
            if layout[k+3]>=250:
                expected=_scrim_rgb(layout[k:k+3],y,h) if backdrop else layout[k:k+3]
                e+=sum(abs(expected[c]-actual[k+c]) for c in range(3));n+=3
    require(n>=300 and e/n<=5,'final composite does not show transformed native context')
    return e/n

def _rgb_region(raw,w,rect):
    x,y,r,b=rect
    return b''.join(raw[(j*w+x)*4:(j*w+r)*4] for j in range(y,b))

def _fade_errors(base,opaque,actual,w,h,pop):
    """Opacity is independently checked on the card interior and whole canvas."""
    x,y,pw,ph=(pop[k] for k in ('x','y','width','height'))
    require(len(base)==len(opaque)==len(actual)==w*h*4,'fade proof extent mismatch')
    # SVG group opacity should interpolate between same-frame references in
    # RGB; both references use the same opaque background/native context.
    def errors(a,b,c):
        delta=blend=0
        for k in range(0,len(a),4):
            for j in range(3):
                v=k+j;delta+=abs(a[v]-b[v]);blend+=abs(2*c[v]-a[v]-b[v])
        denom=len(a)//4*3
        return delta/denom,blend/(2*denom)
    a=_rgb_region(base,w,(x,y,x+pw,y+ph))
    b=_rgb_region(opaque,w,(x,y,x+pw,y+ph))
    c=_rgb_region(actual,w,(x,y,x+pw,y+ph))
    delta,region=errors(a,b,c)
    # Whole canvas check including locator and label; sample every 4 pixels
    # spatially to keep CI bounded, while the card comparison is exhaustive.
    whole_delta=whole_err=n=0
    for j in range(0,h,4):
        for i in range(0,w,4):
            k=(j*w+i)*4
            whole_err+=sum(abs(2*actual[k+c]-base[k+c]-opaque[k+c]) for c in range(3));n+=3
    whole=whole_err/(2*n)
    require(delta>=4,'fade references do not contain a meaningful popup')
    require(region<=2 and whole<=2,'half-opacity pixels disagree with references')
    return region,whole,delta

def _detail_crop_error(source,actual,w,pop):
    rw,rh=pop['rw'],pop['rh'];l,t,sw,sh=pop['sourceCrop'];px,py=pop['x'],pop['y']
    expected=_raw_image(source,rw,rh,f'format=rgba,crop={sw}:{sh}:{l}:{t},scale={rw}:{rh}:flags=lanczos')
    actual=_rgb_region(actual,w,(px+8,py+27,px+8+rw,py+27+rh))
    bg=(24,42,51);err=0
    for k in range(0,len(expected),4):
        a=expected[k+3]/255
        err+=sum(abs(expected[k+j]*a+bg[j]*(1-a)-actual[k+j]) for j in range(3))
    err/=rw*rh*3
    require(err<=12,f'encoded detail region differs from native source crop {err:.3f}')
    return err

def _verify_detail_bounds(step,bounds,source_geometry=None):
    require(isinstance(bounds,list) and len(bounds)==2,'invalid detail world bounds')
    p=step['params']
    if source_geometry is not None:
        expected_bounds=step_world_bounds(*source_geometry,step)
    else:
        require(p['shape']=='cube' and not any(p['rotation']),'unverified detail geometry type')
        expected_bounds=[[v+side*sz/2 for v,sz in zip(p['position'],p['size'])] for side in (-1,1)]
    for k,expected in enumerate(expected_bounds):
        require(_same(_values(bounds[k],3),expected,2e-5),'native detail bbox disagrees with source geometry')
    return bounds

def _prefix_triangles(doc,steps,end):
    # Verified root-node GLB membership plus actual index accessor counts must
    # agree with the original archived teaching geometry for every visible part.
    prefix=[0];seen=set()
    for st in steps[:end]:
        n=st['node'];require(type(n) is int and 0<=n<len(doc['nodes']) and n not in seen,
                               'invalid/duplicate visible prefix node')
        seen.add(n);node=doc['nodes'][n]
        require(node['name']==st['name'],'visible prefix node mismatch')
        mesh=doc['meshes'][node['mesh']];triangles=0
        for prim in mesh['primitives']:
            require(prim.get('mode',4)==4,'nontriangle visible prefix primitive')
            a=doc['accessors'][prim['indices']]
            count=a['count']
            require(a['type']=='SCALAR' and a['componentType'] in (5121,5123,5125)
                    and type(count) is int and count>0 and count%3==0,'invalid visible prefix indices')
            triangles+=count//3
        teaching=st['teaching']['geometry']
        require(teaching['mesh']==node['mesh'] and teaching['triangles']==triangles,
                'archived teaching triangle count disagrees with GLB')
        prefix.append(prefix[-1]+triangles)
    return prefix

def _fitted_grid(lines,w,h):
    """Clip source grid segments to the raster before mapping to the rail layout."""
    x,y,cw,ch=(DENSE_HUD_CONTEXT[k] for k in ('left','top','width','height'))
    result=[]
    for a,b,c,d in lines:
        dx,dy=c-a,d-b
        lo,hi=0.,1.
        for p,q in ((-dx,a),(dx,w-a),(-dy,b),(dy,h-b)):
            if p<0:lo=max(lo,q/p)
            elif p>0:hi=min(hi,q/p)
            elif q<0:break
        else:
            if lo<=hi:
                result.append(_affine([a+lo*dx,b+lo*dy,a+hi*dx,b+hi*dy],x,y,cw/w,ch/h))
    return result


def _fullframe_records(plan,m,selected,captures):
    """Bind each held observation to its original wide and close timing."""
    full={c['step']:c for c in captures if c.get('mode')=='full-frame'}
    require(all(c.get('mode') in (None,'full-frame') for c in captures),'unknown native detail mode')
    require(set(full)<=set(selected),'unrequested full-frame detail')
    if full:
        require(_bound_geometry(plan) and plan.get('semanticPolicy') in SEMANTIC_POLICIES,
                'full-frame detail requires a verified semantic source chapter')
    teaching=m.get('detailFullFrameTeachingPolicy')
    require(teaching in (None,FULLFRAME_TEACHING_POLICY,SOFA_RAIL,CLOCKSHOP_RAIL),'unknown full-frame teaching policy')
    if teaching==CLOCKSHOP_RAIL:
        cut=plan.get('chapterView') or {}
        require(cut.get('policy')=='n20-dense-teaching-v1' and (cut.get('start'),cut.get('end')) in N20_RAIL_SPANS
                and set(full)=={cut['start']},'continuous clockshop rail outside registered chapter')
    if teaching==SOFA_RAIL:
        cut=plan.get('chapterView') or {}
        require(cut.get('policy')=='n19-dense-teaching-v1' and (cut.get('start'),cut.get('end'))==(584,586)
                and set(full)=={584},'continuous sofa rail outside registered chapter')
    require(teaching is None or bool(full),'unrequested full-frame teaching policy')
    wanted={}
    for st,c in full.items():
        normal_attempts=c.get('normalAttempts');full_attempts=c.get('fullframeAttempts')
        require(type(normal_attempts) is int and 0<=normal_attempts<=48 and
                type(full_attempts) is int and 1<=full_attempts<=48 and
                c.get('fallbackReason')==('native-inset-first-hit-unavailable' if normal_attempts else 'inset-projection-infeasible'),
                'full-frame detail fallback receipt inconsistent')
        indices=[i for i,r in enumerate(plan['frames']) if r['sourceStep']==st]
        require(len(indices)>=12 and indices==list(range(indices[0],indices[0]+len(indices))),
                'full-frame detail hold not contiguous')
        for j,i in enumerate(indices):
            if teaching:
                # Six contiguous original-wide teaching frames, exact endpoints,
                # and the same close-frame budget; no source frame is inserted.
                phase='wide' if j in (0,len(indices)-1) else 'teaching' if j<=6 else 'close'
            else:
                phase='close' if 4<=j<len(indices)-4 else 'wide'
            wanted[i]=(c,j,len(indices),phase)
    for i,f in enumerate(m['frames']):
        q=f.get('detailFullFrame')
        if i not in wanted:
            require(q is None,'unrequested full-frame detail row')
            continue
        c,j,n,phase=wanted[i]
        require(isinstance(q,dict) and type(q.get('holdIndex')) is int and type(q.get('holdCount')) is int
                and (q.get('holdIndex'),q.get('holdCount'),q.get('phase'))==(j,n,phase),
                'full-frame detail timing differs from source hold')
        require(all(f.get(k) is None for k in ('detailTransition','detailPopover','detailSuppressed','hudFit','visibilityReveal')),
                'full-frame detail cannot include inset, fit, suppression or reveal')
        require(q.get('nativeSha256')==(c['nativeSha256'] if phase=='close' else f['nativeCaptureSha256']),
                'full-frame detail displayed raw SHA mismatch')
        fitted=phase=='teaching' or teaching in (SOFA_RAIL,CLOCKSHOP_RAIL)
        require(('teachingFit' in q)==fitted and
                (not fitted or isinstance(q['teachingFit'],dict)),
                'full-frame teaching fit outside the verified teaching phase')
    return wanted


def _fullframe_projection(bounds,c,wide_camera,w,h,distance_camera=None):
    """Do not reward context shrinkage: compare both axes to unchanged wide."""
    distance_camera=distance_camera or wide_camera
    require(c['actualCamera']['projection']==wide_camera['projection'] and abs(c['actualCamera']['fov']-wide_camera['fov'])<=1e-6,
            'full-frame detail field of view differs from wide')
    wide=_project_box(bounds,wide_camera,w,h);close=_project_box(bounds,c['actualCamera'],w,h)
    require(_same(close,c['rect'],1),'full-frame detail rectangle differs from independent projection')
    require(26<=close[0]<close[2]<=w-26 and 82<=close[1]<close[3]<=h-56,
            'full-frame detail target outside safe canvas')
    ratio=min((close[2]-close[0])/(wide[2]-wide[0]),(close[3]-close[1])/(wide[3]-wide[1]))
    require(ratio>=1.25,f'full-frame detail insufficient projected magnification: {ratio:.6f}x')
    require(math.dist(c['actualCamera']['eye'],c['actualCamera']['target'])<.8*math.dist(distance_camera['eye'],distance_camera['target']),
            'full-frame detail not a genuine closer camera')
    return ratio


def _fullframe_ray(c,raw,geo,st,w,h):
    a=_values(c['anchor'],2)
    require(_pixel_in(a,c['rect'],0) and _reveal_ray_hit(geo,c['actualCamera'],a,st,w,h)==st,
            'full-frame detail independent prefix first-hit differs')
    x,y=math.floor(a[0]),math.floor(a[1])
    require(a==[x+.5,y+.5] and 1<=x<w-1 and 1<=y<h-1,
            'full-frame detail anchor must be an interior pixel center')
    alpha=raw[(y*w+x)*4+3]
    require(alpha>=250 and c.get('anchorAlpha')==alpha,
            'full-frame detail anchor lacks actual opaque source pixel')


def _fullframe_pixels(raw,actual,rect,w,h,anchor=None,backed=False,header_end=170):
    """Unscaled complete native raster must survive composition. Independently
    compare exact target pixels as well as the whole central model canvas."""
    import numpy as np
    A=np.frombuffer(raw,np.uint8).reshape(h,w,4)
    B=np.frombuffer(actual,np.uint8).reshape(h,w,4)
    yy,xx=np.mgrid[80:h-54,0:w]
    mask=A[80:h-54,:,3]>=250
    if anchor is not None:
        # Only the existing tiny locator is allowed to cover the hit, never a
        # claimed arbitrary rectangle or a whole target.
        mask &= (xx-anchor[0])**2+(yy-anchor[1])**2>25
    if backed:
        alpha=np.asarray([_scrim_alpha(y,h) for y in range(80,h-54)])[:,None,None]
        expected=np.floor((A[80:h-54,:,:3].astype(float)*(255-alpha)+np.asarray(HUD_SCRIM['rgb'])*alpha)/255+.5)
    else:
        expected=A[80:h-54,:,:3].astype(float)
    delta=np.abs(expected-B[80:h-54,:,:3]).mean(axis=2)
    # Static header glyphs/scrim are independently validated separately. The
    # target is guaranteed below y82, so compare target and central model
    # excluding the preexisting header zone only.
    mask &= yy>=header_end
    require(mask.sum()>=100,'full-frame detail missing opaque native context')
    err=float(delta[mask].mean())
    require(err<=5,'full-frame detail composite differs from unscaled native context')
    roi=mask & (xx>=rect[0])&(xx<rect[2])&(yy>=rect[1])&(yy<rect[3])
    if anchor is not None:
        require(roi.sum()>=100,'full-frame detail target has insufficient actual native raster')
        target_error=float(delta[roi].mean())
        require(target_error<=5,'full-frame detail composite masks or replaces native target')
    else:
        target_error=None
    return err,target_error


def _fullframe_teaching_layout(frame,i,render,original,raw,w,h):
    """Bind the fitted native PNG to the entire original wide or close capture: no
    crop, hidden geometry, fabricated anchor, or altered source camera."""
    q=frame['detailFullFrame'];fit=q['teachingFit']
    require(set(fit)=={'contextTransform','railRegion','layoutWideFile','layoutWideSha256',
                        'displayAnchor','displayTargetRect'} and
            fit['contextTransform']==DENSE_HUD_CONTEXT and fit['railRegion']==DENSE_HUD_RAIL and
            fit['layoutWideFile']==f'layout-wide/{i+1:06d}.png',
            'full-frame teaching layout identity or fixed rail differs')
    x,y,cw,ch=(DENSE_HUD_CONTEXT[k] for k in ('left','top','width','height'))
    for src,dest in (('anchor','displayAnchor'),('rect','displayTargetRect')):
        value=q.get(src);mapped=fit[dest]
        require((value is None and mapped is None) or
                (value is not None and isinstance(mapped,list) and
                 _same(mapped,_affine(value,x,y,cw/w,ch/h),1e-6)),
                'full-frame teaching affine display differs: '+src)
    path=render/fit['layoutWideFile']
    layout=_raw_evidence(path,fit['layoutWideSha256'],w,h)
    ae,re=_check_context(original,layout,fit['contextTransform'],w,h)
    return layout,path,ae,re


# Independently bind a short caption to the archived noun. Older proofs with
# no narrowPart receipt retain their original operation and validation rules.
_NARROW_NOUNS={
    'Bookshop | Checkout walnut structural cabinet':'收银柜体',
    'Architecture | window west reveal / jamb':'西侧窗洞立边',
    'Architecture | pane 1 rainfall streak 01':'窗1雨痕01',
    '雨夜书店 | 陈列桌 / 桌面':'陈列桌面',
    '雨夜书店 | 陈列桌 / 斜放插画集 下封面':'斜放画集下封面',
    'Bookshop | Reading loveseat solid foot 1.1':'实心脚1.1',
    'Bookshop | Reading loveseat brass shoe 1.1':'黄铜脚套1.1',
    'Bookshop | Reading loveseat solid foot 1.2':'实心脚1.2',
    'Bookshop | Checkout panel brass lozenge 1':'黄铜菱饰1',
    'Bookshop | Checkout lamp shade lip':'灯罩口沿',
    'Bookshop | Reading woven rug foundation':'地毯底布',
    'Bookshop | Reading rug small woven diamond 1':'地毯小菱纹1',
    'Bookshop | Window-side plant saucer':'花盆托盘',
}

def _verify_narrow_part(frame,step):
    hud=frame.get('hud') or {}
    for card in hud.get('popups',[]):
        compact=card.get('compact') or {}
        if 'narrowPart' not in compact:
            continue
        name=step['name']
        noun=_NARROW_NOUNS.get(name)
        book=re.fullmatch(r'雨夜书店 \| (?:后[左右]书柜|左侧双格书柜) / 格[0-9]+ 层[0-9]+ (册|平放书 )([0-9]+) · (书脊|左封皮|右封皮|烫金题签|纸页|封面|纸芯|封底|横书脊)',name)
        if book:
            noun=('册' if book[1]=='册' else '平放')+book[2]+'·'+book[3]
        title=hud['original']['title']
        rows=[row for part in title.split(' · ') for row in (part.split() if len(part)>7 else [part])]
        op=card.get('operation') or {}
        require(frame.get('name')==name and noun and len(noun)<=7 and compact['narrowPart']==noun
                and card.get('kind')=='dimensions' and card.get('rect') and not card.get('placementScope')
                and card.get('layout')=='compact-native-dimension-rail' and compact.get('maxCodepoints',7)==7
                and hud.get('level')=='procedural' and op.get('label')==hud.get('label')=='程序化操作'
                and op.get('title','').startswith(title+' · ') and compact.get('titleLines')==rows+[noun,hud['label']],
                'narrow part title differs from archived operation or part')

def _verify_readable_part_alias(frame,step):
    """Verify an explicit editorial alias against its original authored name.

    Earlier manifests have no alias receipt; these remain valid historical
    proofs. A readable name is not a geometry or GUI execution claim.
    """
    hud=frame.get('hud') or {}
    if 'partAlias' not in hud:
        return False
    source=step['name']
    suffix=source.split(' | ')[-1].strip().lower()
    alias={'checkout walnut structural cabinet':'收银柜体',
           'reading loveseat wooden plinth':'双人沙发木底座',
           'reading loveseat lower rail':'双人沙发下横档'}.get(suffix)
    foot=re.fullmatch(r'reading loveseat solid foot ([0-9]+\.[0-9]+)',suffix)
    if foot:alias='双人沙发实心脚 '+foot[1]
    require(alias is not None and frame.get('name')==source and hud['partAlias']=={
        'policy':'native-readable-part-v1','sourceName':source,'displayName':alias}
        and hud.get('sourcePart')==alias,'readable part alias differs from archived name')
    # When a reserved rail actually uses the compact merged operation
    # card, its reflowed title must carry this very alias. We do not require
    # aliases to appear in other cards where the locator carries the name.
    for pop in hud.get('popups',[]):
        compact=pop.get('compact') or {}
        if (pop.get('kind')=='dimensions' and pop.get('rect') and
                compact.get('maxCodepoints')==11 and pop.get('operation') and
                (frame.get('hudFit') or (frame.get('detailFullFrame') or {}).get('teachingFit'))):
            expected=''.join((hud['original']['title'],alias,hud['label']))
            without_space=lambda text:''.join(text.split())
            require(without_space(''.join(compact['titleLines']))==without_space(expected),
                    'readable part alias absent from compact teaching title')
    return True


def _verify_fullframe_teaching_hud(frame,step,im,cm):
    """Check source-derived factual cards and their actual raster, not only
    a nonempty text receipt. Reuse the registered native dimension verifier
    with the validated full-source teaching fit as its rail context."""
    from arachne_anchor_probe import verify_dimension_popup,_visible_rgb
    hud=frame.get('hud',{});popups=hud.get('popups',[])
    require(hud.get('level')=='procedural' and hud.get('label')=='程序化操作' and
            hud.get('verificationSha256') is None and frame.get('hasHistoricalKeys') is False,
            'full-frame teaching must retain original native procedural evidence level')
    # Validate every visible card in the fixed rail including the complete
    # 12px alpha safety margin; dimensions are verified again for source values.
    rects=[];w,h=im.size
    for pop in popups:
        rect=pop.get('rect')
        if rect is None:
            require(pop.get('mode')=='suppressed-no-safe-space','suppressed teaching popup has false mode')
            continue
        require(isinstance(rect,list) and len(rect)==4 and all(type(v) is int for v in rect),
                'invalid full-frame teaching popup rectangle')
        l,t,r,b=rect;L,T,R,B=DENSE_HUD_RAIL
        require(L<=l<r<=R and T<=t<b<=B,'teaching popup outside fixed rail')
        require(im.crop((max(0,l-12),max(0,t-12),min(w,r+12),min(h,b+12))).getchannel('A').getbbox() is None,
                'teaching popup overlaps actual native alpha including 12px guard')
        require(all(_clear_rect(rect,prior,12) for prior in rects),'overlapping teaching popups')
        rects.append(rect)
    native_basis='archived native params.size (m), optional bevel/radius'
    # Rail is for human-readable original dimensions. It must not invent or
    # silently relabel a candidate value in another coordinate frame.
    dims=[p for p in popups if p.get('kind')=='dimensions']
    require(len(dims)==1 and dims[0].get('rect') is not None and dims[0].get('basis')==native_basis and
            not dims[0].get('placementScope'),'full-frame teaching rail lacks native dimension card')
    scoped={**frame,'hudFit':True}
    require(verify_dimension_popup(scoped,step,im,cm,chapter_view=True),'full-frame teaching dimensions not visible')
    p=step['params'];labels={'cube':'立方体','cylinder':'圆柱体','sphere':'球体','cone':'圆锥体',
        'ring':'圆环件','torus':'圆环体','plane':'平面','knob':'旋钮轮廓','cyclorama':'弧面背景'}
    expected='新增 '+('圆角' if p.get('bevel') else '')+labels.get(p['shape'],p['shape'])
    op=hud.get('operation',{})
    require(hud.get('original',{}).get('title')==expected and op.get('title','').startswith(expected) and
            op.get('label')=='程序化操作','full-frame teaching operation does not describe archived construct')
    # This factual beat uses the merged operation/dimension card. Candidate
    # shape-entry routes remain available as metadata but are not presented as
    # verified keystrokes or squeezed into the narrow rail.
    require(not any(p.get('kind') in ('keys','native-position','native-transform-panel') for p in popups),
            'full-frame teaching rail claims fabricated or unavailable shortcut card')
    require((hud.get('scopedRoute') is None and hud.get('nativeCandidateDisplay') is None) or
            (hud.get('scopedRoute') is not None and hud.get('nativeCandidateDisplay')=='not-shown-in-teaching-rail'),
            'full-frame teaching route display scope differs')
    visible_ops=[p for p in popups if p.get('rect') is not None and isinstance(p.get('operation'),dict)]
    require(dims[0] in visible_ops and any(p['operation'].get('title')==op['title'] and
                p['operation'].get('label')==op['label'] for p in visible_ops),
            'full-frame teaching operation not represented by a visible dimension card')
    for pop in visible_ops:
        require(pop['operation'].get('title')==op['title'] and pop['operation'].get('label')==op['label'],
                'full-frame teaching operation popup identity differs')
        compact=pop.get('compact')
        if pop is dims[0] and compact:
            title=''.join(compact['titleLines']).replace(' ','')
            require(expected.replace(' ','') in title and op['label'] in title,
                    'full-frame teaching dimension title omits actual operation or credibility')
        else:
            l,t,r,b=pop['rect'];patch=_visible_rgb(cm,(l+9,t+4,r-4,min(t+26,b-3)))
            pixels=patch.get_flattened_data() if hasattr(patch,'get_flattened_data') else patch.getdata()
            require(sum(R>=70 and G>=110 and B>=100 for R,G,B in pixels)>=10,
                    'full-frame teaching operation card lacks visible title glyphs')
    return True


def _verify_details(data,plan,m,render,require_transition=False,source_geometry=None,require_hud_backdrop=False,v8_dir=None,*,opaque_nodes=frozenset()):
    """Verify actual second-camera/native RGBA evidence without trusting self-reported overlap."""
    selected=m.get('detailSteps',[]);captures=m.get('detailCaptures',[])
    fullframe=_fullframe_records(plan,m,selected,captures)
    full_steps={c['step'] for c in captures if c.get('mode')=='full-frame'}
    inset_steps=[st for st in selected if st not in full_steps]
    transition=_transition_records(plan,m,inset_steps,require_transition and (bool(inset_steps) or not selected))
    if not selected:
        require(not captures and not any(f.get('detailPopover') or f.get('detailSuppressed') for f in m['frames']),'unrequested detail')
        return None,[],[]
    w,h=m['width'],m['height'];require((w,h)==(1280,720),'unsupported detail frame extent')
    require(isinstance(selected,list) and len(set(selected))==len(selected) and all(isinstance(st,int) for st in selected),'invalid requested detail steps')
    reps={r['sourceStep'] for r in plan['frames'] if r['representative']}
    require(set(selected)<=reps,'detail on nonrepresentative state')
    require(len(captures)==len(selected) and {c['step'] for c in captures}==set(selected),'missing/duplicate native detail capture')
    dmap={c['step']:c for c in captures};first={st:next(f for f in m['frames'] if f['step']==st) for st in selected}
    detail_paths=[];wide_paths=[];magnifications=[];details_rgb_errors=[];context_alpha_errors=[];shown=set();suppressed={};shown_indices=[]
    opaque_seen=set();fade_seen=set();fade_errors=[];context_rgb_errors=[];composite_context_errors=[]
    transition_samples=[];opaque_frames=0;fade_frames=0
    settled_width,expected_rw,expected_rh,crop_margin=_detail_layout(plan,m)
    backed=m.get('hudBackdrop')==HUD_SCRIM;static=m.get('hudBackdrop')==STATIC_SCRIM;header_error=header_samples=header_contrast=0
    assets=_static_header_assets(m,render,w,h) if static else None
    empty_error=empty_samples=empty_glyph_samples=empty_frames=0
    semantic=plan.get('semanticPolicy') in SEMANTIC_POLICIES
    semantic_opaque_frames=0
    full_samples=[];full_errors=[];full_target_errors=[];full_ray_count=0;full_raw={};full_dimensions=full_dimensions_suppressed=0
    rail_alpha_errors=[];rail_rgb_errors=[];rail_composite_errors=[];rail_target_errors=[];rail_operations=0;rail_steps=set()
    measured_band=m.get('staticHeader',{}).get('maxY',-1)+1 if static else 0
    require(('hudBackdrop' not in m or ((backed or static) and _bound_geometry(plan))) and (not require_hud_backdrop or backed or static),'unexpected HUD scrim policy')
    for st,c in dmap.items():
        s=data['steps'][st-1];p=s['params'];base=first[st]
        require(c['step']==c['visible']==st and c['triangles']==base['mainTriangles'],'native detail source prefix/geometry mismatch')
        require(c['restoredWideSha256']==base['nativeCaptureSha256'] and c['nativeSha256']!=base['nativeCaptureSha256'],'native detail capture/restoration mismatch')
        require(c['file']==f'native-detail/detail-{st:06d}.png','native detail path mismatch')
        path=render/c['file'];detail_raw=_raw_evidence(path,c['nativeSha256'],w,h);detail_paths.append(path)
        if _bound_geometry(plan):require(source_geometry is not None,'missing verified GLB geometry for linked detail')
        bounds=_verify_detail_bounds(s,c['worldBounds'],source_geometry if _bound_geometry(plan) else None)
        _camera_check(c['actualCamera'],c['camera'])
        if plan.get('chapterView')==CHECKOUT_VIEW and st==CHECKOUT_VIEW['fullframeClose']['step']:
            require(st in full_steps and _same(c['camera']['eye'],CHECKOUT_VIEW['fullframeClose']['eye'],2e-5),
                    'checkout close camera mismatch')
        center=[(x+y)/2 for x,y in zip(*bounds)]
        require(_same(c['camera']['target'],center,2e-5),'native detail camera not centered on target')
        require(math.dist(c['camera']['eye'],c['camera']['target'])<math.dist(base['actualCamera']['eye'],base['actualCamera']['target'])*.8,'detail is not a genuine closer camera')
        drect=_check_rect(c['rect'],w,h)
        require(_same(drect,_project_box(bounds,c['actualCamera'],w,h),1.0),'detail projected rectangle disagrees with actual camera')
        require(_pixel_in(_values(c['anchor'],2),drect),'detail ray anchor outside target projection')
        if st in full_steps or plan.get('anchorPolicy')==EXACT_PIXEL_POLICY:
            require(source_geometry is not None,'exact detail lacks verified GLB')
            geo=_reveal_geometry(*source_geometry,data['steps'],st,opaque_nodes=opaque_nodes)
            _fullframe_ray(c,detail_raw,geo,st,w,h)
            if st in full_steps:full_raw[st]=detail_raw;full_ray_count+=1
    # Decode and compare real context and detail pixels, not only manifest claims.
    # Independent FFmpeg Lanczos vs sharp uses a small tolerance for edge filtering.
    for i,f in enumerate(m['frames']):
        st=f['step'];pop=f.get('detailPopover');reason=f.get('detailSuppressed')
        if st not in dmap:
            require(not pop and not reason,'unplanned detail frame');continue
        c=dmap[st];raw_name=f'native-wide/{i+1:06d}.png'
        require(f['detailWideFile']==raw_name,'missing original context evidence')
        original=render/raw_name;_raw_evidence(original,f['nativeCaptureSha256'],w,h,decode=False)
        if i in fullframe:
            c,j,count,phase=fullframe[i];q=f['detailFullFrame']
            close=phase=='close';teaching='teachingFit' in q
            original_raw=_raw_evidence(original,f['nativeCaptureSha256'],w,h)
            raw=full_raw[st] if close else original_raw
            rect=c['rect'] if close else _project_box(c['worldBounds'],f['actualCamera'],w,h)
            if close:
                grid_ok=q.get('grid')==c.get('grid')
                if teaching:
                    expected=_fitted_grid(c['grid'],w,h)
                    grid_ok=len(expected)==len(q['grid']) and all(_same(a,b) for a,b in zip(expected,q['grid']))
                require(q.get('rect')==c['rect'] and q.get('anchor')==c['anchor'] and grid_ok,
                        'full-frame detail display geometry differs from actual second camera')
                magnifications.append(_fullframe_projection(c['worldBounds'],c,f['actualCamera'],w,h,first[st]['actualCamera']))
                shown.add(st);shown_indices.append(i)
            else:
                if q.get('rect') is not None:require(_same(q['rect'],rect,1),'full-frame wide target projection differs')
                else:require(not (0<=rect[0]<rect[2]<=w and 0<=rect[1]<rect[3]<=h),'full-frame wide omitted valid target rectangle')
                wide_anchor=f.get('screenAnchor')
                require((wide_anchor is None and q.get('anchor') is None) or
                        (wide_anchor is not None and _same(q.get('anchor') or [],[wide_anchor[0]*w,wide_anchor[1]*h],1e-6)),
                        'full-frame wide anchor differs from original native ray')
            actual_final=_raw_image(render/f['file'],w,h)
            if teaching:
                source_path=render/c['file'] if close else original
                raw,layout_path,ae,re=_fullframe_teaching_layout(f,i,render,source_path,raw,w,h)
                rail_alpha_errors.append(ae);rail_rgb_errors.append(re)
                x,y,cw,ch=(DENSE_HUD_CONTEXT[k] for k in ('left','top','width','height'))
                fitted_rect=_affine(rect,x,y,cw/w,ch/h)
                fe,te=_fullframe_pixels(raw,actual_final,fitted_rect,w,h,q['teachingFit']['displayAnchor'],backed,
                                         header_end=measured_band if static else 170)
                rail_composite_errors.append(fe)
                if te is not None:rail_target_errors.append(te)
                if j in (1,6):full_samples.append(i);wide_paths.extend((original,layout_path))
            else:
                fe,te=_fullframe_pixels(raw,actual_final,rect,w,h,q.get('anchor') if close else None,backed,
                                         header_end=measured_band if static else 170)
                full_errors.append(fe)
                if te is not None:full_target_errors.append(te)
            from PIL import Image
            from arachne_anchor_probe import verify_dimension_popup
            with Image.frombytes('RGBA',(w,h),raw) as displayed,Image.frombytes('RGBA',(w,h),actual_final) as composite:
                if teaching:
                    visible=_verify_fullframe_teaching_hud(f,data['steps'][st-1],displayed,composite)
                    rail_operations+=1;rail_steps.add(st)
                else:
                    visible=verify_dimension_popup(f,data['steps'][st-1],displayed,composite,
                                                    chapter_view=chapter_view_step(plan.get('chapterView'),st))
                if visible:full_dimensions+=1
                elif any(p.get('kind')=='dimensions' for p in f.get('hud',{}).get('popups',[])):
                    full_dimensions_suppressed+=1
            require(q.get('grid')==q.get('headerBackgroundGrid'),'full-frame background grid differs from displayed native camera')
            if static:
                he,hn,hc=_verify_static_header_pixels(raw,actual_final,w,h,assets)
                header_error+=he;header_samples+=hn;header_contrast+=hc
                if semantic and not any(raw[3:measured_band*w*4:4]):
                    ee,en,eg=_verify_empty_static_header(raw,actual_final,w,h,assets,f,render,v8_dir,measured_band_only=True)
                    empty_error+=ee;empty_samples+=en;empty_glyph_samples+=eg;empty_frames+=1
                elif semantic:
                    require(hn>=300 and he/hn<=3,'semantic full-frame header has insufficient actual opaque pixel proof')
                    semantic_opaque_frames+=1
            sample_rows=(0,7,count-2,count-1) if m.get('detailFullFrameTeachingPolicy') else (0,3,4,count-5,count-4,count-1)
            if j in sample_rows:
                full_samples.append(i);wide_paths.append(original)
            continue
        tr=f.get('detailTransition') if transition else None
        actual_final=None
        if tr:
            ctx=tr['contextTransform'];layoutpath=render/tr['layoutWideFile'];layout=_raw_evidence(layoutpath,tr['layoutWideSha256'],w,h)
            if tr['ease']==0 and not _dense_step(plan,m,f['step']):require(tr['layoutWideSha256']==f['nativeCaptureSha256'],'transition endpoint differs from untouched native PNG')
            alphaerr,rgb=_check_context(original,layout,ctx,w,h)
            context_alpha_errors.append(alphaerr);context_rgb_errors.append(rgb)
            actual_final=_raw_image(render/f['file'],w,h)
            composite_context_errors.append(_check_composited_context(layout,actual_final,w,h,backed))
            if static:
                he,hn,hc=_verify_static_header_pixels(layout,actual_final,w,h,assets)
                header_error+=he;header_samples+=hn;header_contrast+=hc
                empty_band=measured_band if semantic else 170
                if (semantic or plan.get('layoutPrefix')=='verified-first-chapter-layout-v1') and not any(layout[3:empty_band*w*4:4]):
                    ee,en,eg=_verify_empty_static_header(layout,actual_final,w,h,assets,f,render,v8_dir,measured_band_only=semantic)
                    empty_error+=ee;empty_samples+=en;empty_glyph_samples+=eg;empty_frames+=1
                elif semantic:
                    require(hn>=300 and he/hn<=3,'semantic native header has insufficient actual opaque pixel proof')
                    semantic_opaque_frames+=1
            elif backed:
                he,hn,hc=_verify_header_backdrop(layout,actual_final,w,h)
                header_error+=he;header_samples+=hn;header_contrast+=hc
            j,H=tr['holdIndex'],tr['holdCount']
            if j in (0,2,4,5,H-1):transition_samples.append(i)
            if j==2:wide_paths.extend((original,layoutpath))
        if not pop:
            if tr:
                suppressed[reason]=suppressed.get(reason,0)+1;continue
            require(reason in ('no-safe-placement','missing-wide-anchor'),'unexplained detail suppression')
            require((f['screenAnchor'] is None)==(reason=='missing-wide-anchor'),'invalid missing-anchor suppression')
            suppressed[reason]=suppressed.get(reason,0)+1;continue
        require(reason is None and pop['activeCalloutSuppressed'] is True,'overlapping/double callout')
        require(pop['wideFile']==raw_name and pop['nativeSha256']==c['nativeSha256'],'detail popover source binding')
        require(pop['modelOverlap']==0 and pop['detailRect']==c['rect'],'detail popover native rectangle mismatch')
        ctx=pop['contextTransform'];require(ctx=={'left':12,'top':140,'width':settled_width,'height':settled_width*9//16},'unexpected context transform')
        x,y,cw,ch=ctx['left'],ctx['top'],ctx['width'],ctx['height'];sx=cw/w;sy=ch/h
        require(pop['layoutWideFile']==f'layout-wide/{i+1:06d}.png','context layout evidence path mismatch')
        layoutpath=render/pop['layoutWideFile'];layout=_raw_evidence(layoutpath,pop['layoutWideSha256'],w,h)
        require(not _alpha_overlap(layout,w,(0,0,w,y)) and not _alpha_overlap(layout,w,(0,y,x,y+ch)) and not _alpha_overlap(layout,w,(x+cw,y,w,y+ch)) and not _alpha_overlap(layout,w,(0,y+ch,w,h)),'context geometry extends outside full-source placement')
        first_shown=st not in (opaque_seen if tr else shown)
        if first_shown and not tr:
            scaled=_raw_image(original,cw,ch,f'format=rgba,scale={cw}:{ch}:flags=lanczos')
            ctx_alpha=sum(sum(abs(a-b) for a,b in zip(scaled[j*cw*4+3:(j+1)*cw*4:4],layout[((y+j)*w+x)*4+3:((y+j)*w+x+cw)*4:4])) for j in range(ch))/(cw*ch)
            require(ctx_alpha<=5,'context resize alpha mismatch (possible source crop/masking)')
            context_alpha_errors.append(ctx_alpha)
        projected=_project_box(c['worldBounds'],f['actualCamera'],w,h)
        target=_check_rect(pop['targetRect'],w,h)
        require(_same(target,_affine(projected,x,y,sx,sy),1.0),'transformed wide target rectangle mismatch')
        anchor=_values(f['screenAnchor'],2);point=_values(pop['point'],2)
        require(_same(point,_affine([anchor[0]*w,anchor[1]*h],x,y,sx,sy),1.0) and _pixel_in(point,target),'transformed ray anchor mismatch')
        px,py,pw,ph,rw,rh=(pop[k] for k in ('x','y','width','height','rw','rh'))
        close_rect=c['rect'];tall=m.get('detailLayoutPolicy')=='adaptive-native-v2' and (close_rect[2]-close_rect[0])/(close_rect[3]-close_rect[1])<.85
        expected_size=(240,320) if tall else (expected_rw,expected_rh)
        require(all(isinstance(v,int) for v in (px,py,pw,ph,rw,rh)) and (rw,rh)==expected_size and pw==rw+16 and ph==rh+42,'popover layout extent mismatch')
        require(24<=px and 200<=py and px+pw<=w-24 and py+ph<=h-50 and pw*ph<=w*h*.105,'popover outside V8 safe layout')
        require(not _alpha_overlap(layout,w,(px-8,py-8,px+pw+8,py+ph+8)),'actual popover overlaps native geometry including padding')
        crop=pop['sourceCrop'];require(crop==_expected_crop(c['rect'],w,h,crop_margin,tall),'popover source crop mismatch')
        l,t,sw,sh=crop
        ratio=min((c['rect'][2]-c['rect'][0])*rw/sw/(target[2]-target[0]),(c['rect'][3]-c['rect'][1])*rh/sh/(target[3]-target[1]))
        require(ratio>=1.25,f'native detail insufficient projected magnification at step {st}, output frame {i}: {ratio:.6f}x')
        magnifications.append(ratio)
        if tr and tr['popupOpacity']==.5:
            ref=tr['fadeReference'];bp=render/ref['baseFile'];op=render/ref['opaqueFile']
            base_rgb=_raw_evidence(bp,ref['baseSha256'],w,h)
            opaque_rgb=_raw_evidence(op,ref['opaqueSha256'],w,h)
            fade_errors.append(_fade_errors(base_rgb,opaque_rgb,actual_final,w,h,pop))
            # The opaque reference must itself be the genuine second-camera
            # crop, rather than an arbitrary image constructed to pass blending.
            details_rgb_errors.append(_detail_crop_error(render/c['file'],opaque_rgb,w,pop))
            fade_frames+=1
            if st not in fade_seen:wide_paths.extend((bp,op));fade_seen.add(st)
        elif tr:
            opaque_frames+=1
            if first_shown:
                details_rgb_errors.append(_detail_crop_error(render/c['file'],actual_final,w,pop))
                wide_paths.extend((original,layoutpath));opaque_seen.add(st)
        elif first_shown:
            expected=_raw_image(render/c['file'],rw,rh,f'format=rgba,crop={sw}:{sh}:{l}:{t},scale={rw}:{rh}:flags=lanczos')
            actual=_raw_image(render/f['file'],rw,rh,f'format=rgba,crop={rw}:{rh}:{px+8}:{py+27}')
            # Existing V8 flattens transparent native detail onto #182a33.
            bg=(24,42,51);err=0
            for k in range(0,len(expected),4):
                a=expected[k+3]/255
                err+=sum(abs(expected[k+j]*a+bg[j]*(1-a)-actual[k+j]) for j in range(3))
            err/=rw*rh*3;require(err<=12,f'encoded detail region differs from native source crop {err:.3f}')
            details_rgb_errors.append(err)
        shown.add(st);shown_indices.append(i)
        # Keep one original and transformed raw context pair per distinct source
        # step in the exported artifact; all frames have already been verified.
        if not tr and sum(1 for j in shown_indices if m['frames'][j]['step']==st)==1:wide_paths.extend((original,layoutpath))
    require(shown==set(selected),'requested detail never visible for some states: '+str(sorted(set(selected)-shown)))
    report={'requestedSteps':selected,'nativeDetailCaptures':len(captures),'shownSteps':sorted(shown),'shownFrames':len(shown_indices),'suppressedFrames':suppressed,'minProjectedMagnification':min(magnifications),'maxContextAlphaMAE':max(context_alpha_errors,default=None),'maxInsetRGBMAE':max(details_rgb_errors,default=None),'modelOverlapVerified':0 if inset_steps else None,'pixelComparisonSteps':sorted(shown),'proofScope':'independent native detail capture; full raw context transformed (not cropped); selected representative states only'}
    if backed or static:
        opaque_ok=header_samples>=300 and (static or header_contrast>=100) and header_error/header_samples<=3
        empty_ok=(static and (semantic or plan.get('layoutPrefix')=='verified-first-chapter-layout-v1') and bool(transition or fullframe)
                  and empty_frames==len(transition)+len(fullframe) and empty_samples>=300 and empty_glyph_samples>=300 and empty_error/empty_samples<=3)
        if semantic:
            require(empty_frames+semantic_opaque_frames==len(transition)+len(fullframe),'semantic static header proof missing a transition frame')
        require(opaque_ok or empty_ok,'HUD scrim missing or inconsistent with native pixels')
        report['hudBackdrop']={'verifiedOpaquePixelRGBSamples':header_samples,'lightBackgroundPixels':header_contrast,'meanRGBMAE':header_error/header_samples if opaque_ok else empty_error/empty_samples,'rawNativeUnchanged':True}
        if empty_ok:report['hudBackdrop'].update(emptyNativeHeaderFrames=empty_frames,verifiedPinnedBackgroundRGBSamples=empty_samples,verifiedGlyphRGBSamples=empty_glyph_samples,emptyNativeHeaderProof=('actual native alpha zero in measured header band' if semantic else 'actual native alpha zero')+'; exact pinned V8 grid-free header band and independently verified glyph/scrim composition')
        if semantic and empty_frames:report['hudBackdrop']['verifiedEmptyHeaderBandPx']=measured_band
    if transition:
        require(opaque_seen==fade_seen==set(inset_steps),'missing actual opaque/fade pixel evidence')
        require(opaque_frames==sum(t['popupOpacity']==1 for t in transition.values())
                and fade_frames==sum(t['popupOpacity']==.5 for t in transition.values()),
                'transition visible coverage mismatch')
        report['editorialTransition']={'verifiedFrames':len(transition),'opaqueFrames':opaque_frames,
            'halfOpacityFrames':fade_frames,'transitionOnlyFrames':suppressed.get('transition-only',0),
            'maxContextResizeRGBMAE':max(context_rgb_errors),
            'maxCompositedContextRGBMAE':max(composite_context_errors),
            'maxFadeCardRGBMAE':max(e[0] for e in fade_errors),
            'maxFadeCanvasRGBMAE':max(e[1] for e in fade_errors),
            'minReferenceCardDelta':min(e[2] for e in fade_errors),
            'pinnedPlacement':[864,272],'sampleFrameIndices':sorted(set(transition_samples)),
            'scope':'editorial full-image affine and opacity; not a new moving native close camera'}
    if fullframe:
        report['proofScope']='actual independent native detail evidence; temporal second-camera with verified display geometry; selected representative states only'
        report['fullFrameObservation']={'steps':sorted(full_steps),'verifiedFrames':len(fullframe),
            'closeFrames':sum(v[3]=='close' for v in fullframe.values()),
            'independentPrefixRayQueries':full_ray_count,'maxUnscaledCompositeRGBMAE':max(full_errors,default=None),
            'maxNativeTargetRGBMAE':max(full_target_errors,default=None),'dimensionVisibleFrames':full_dimensions,
            'dimensionSuppressedFrames':full_dimensions_suppressed,
            'sampleFrameIndices':sorted(set(full_samples)),
            'scope':'actual independent native second-camera raster; original wide precedes/follows; complete unchanged source timeline'}
        if m.get('detailFullFrameTeachingPolicy'):
            continuous=m['detailFullFrameTeachingPolicy'] in (SOFA_RAIL,CLOCKSHOP_RAIL)
            beats=len(fullframe) if continuous else 6
            require(rail_steps==full_steps and rail_operations==beats*len(full_steps),
                    'full-frame teaching rail missing contiguous operation/parameter beats')
            report['fullFrameObservation']['teachingRail']={'policy':m['detailFullFrameTeachingPolicy'],
                'steps':sorted(rail_steps),'verifiedTeachingFrames':rail_operations,
                'contiguousFramesPerStep':beats,'secondsPerStep':beats/plan['fps'],
                'dimensionVisibleFrames':rail_operations,'operationVisibleFrames':rail_operations,
                'maxFullSourceFitAlphaMAE':max(rail_alpha_errors),'maxFullSourceFitRGBMAE':max(rail_rgb_errors),
                'maxFullSourceCompositeRGBMAE':max(rail_composite_errors),
                'maxFittedTargetRGBMAE':max(rail_target_errors,default=None),
                'scope':'complete wide and close rasters fitted to one continuous rail' if continuous else 'actual full native wide resize plus verified original parameter and operation cards; close and endpoints unscaled'}
    return report,list(dict.fromkeys(detail_paths+wide_paths)),shown_indices


def _reveal_steps(plan):
    """Fail closed on unknown/forged reveal modes; no effect on historical plans."""
    cfg=plan.get('visibilityClose')
    mode_steps={r['sourceStep'] for r in plan['frames'] if r.get('mode')=='visibility-close'}
    if cfg is None:
        require(not mode_steps,'unregistered visibility-close rows')
        return []
    require(_is_span(plan) and isinstance(cfg,dict),'visibility reveal requires native span')
    group=plan['sourceGroup'];end=group['end']
    steps=cfg.get('steps');gsteps=cfg.get('groupSteps')
    policy=cfg.get('policy')
    require(policy in (None,'first-blocked-pair-v1'),'unknown visibility policy')
    if policy=='first-blocked-pair-v1':
        start=group['start']
        require(isinstance(steps,list) and len(steps)==2 and
                all(type(x) is int for x in steps) and start<=steps[0]<steps[1]<=end
                and steps[1]==steps[0]+1
                and gsteps==list(range(max(start,steps[0]-2),steps[1]+1))
                and mode_steps==set(steps),'invalid blocked-pair reveal window')
        require(bool(_linked_detail_steps(plan)),'reveal removed all linked detail representatives')
        why='occluded neighboring parts: independent view'
    else:
        require(steps==[end-1,end] and gsteps==list(range(end-3,end+1))
                and mode_steps==set(steps),'visibility reveal is not the planned terminal pair')
        require(not set(steps).intersection(_group_representatives(plan)[:3]),
                'visibility reveal overlaps an existing detail capture')
        why='occluded terminal part: independent view'
    for row in plan['frames']:
        if row['sourceStep'] in steps:
            require(row.get('mode')=='visibility-close' and
                    row.get('why')==why and
                    row.get('representative') is True,'visibility reveal row scope mismatch')
            _camera_check(row['camera'],cfg['camera'])
    return steps

def _opaque_stage_nodes(data,doc,binary,glb_sha):
    """Derive the original opaque viewport material, never from PNG alpha."""
    annex=data.get('glassAnnex')
    if not annex:return frozenset()
    steps=data['steps'];nodes=annex['nodeIndices'];slot=annex['materialIndex'];pr=annex['proof'];op=annex['opaqueMaterialPbrLinear']
    require(annex['kind']=='material-transform-not-native-part-add' and annex['chapter']==len(data['chapters'])
            and pr['nativeARCDReopenedParts']==len(steps) and pr['changedMaterialSlots']==1
            and pr['geometryAndTransformsUnchanged'] is True and pr['nativeArchiveRegistrationExact'] is True
            and pr['derivedGLBSha256']==glb_sha and pr['binaryChunkSha256']==hashlib.sha256(binary).hexdigest(),
            'unverified historical glass stage')
    require(type(slot) is int and 0<=slot<len(doc['materials']) and doc['materials'][slot]==annex['derivedMaterial']
            and doc['materials'][slot].get('alphaMode','OPAQUE')=='OPAQUE' and op['baseColorFactor'][3]==1,
            'invalid glass material mapping')
    require(isinstance(nodes,list) and nodes and all(type(i) is int and 0<=i<len(doc['nodes']) for i in nodes)
            and len(nodes)==len(set(nodes)),'invalid glass node membership')
    def primitives(i):return doc['meshes'][doc['nodes'][i]['mesh']]['primitives']
    actual={i for i,n in enumerate(doc['nodes']) if 'mesh' in n and any(p.get('material')==slot for p in primitives(i))}
    require(actual==set(nodes) and all(p.get('material')==slot for i in nodes for p in primitives(i)),
            'glass slot membership/sharing differs')
    from arachne_full import pbr_from_source,matches_source_pbr
    affected=[s for s in steps if s['node'] in actual]
    require(len(affected)==len(actual)==data['chapters'][-1]['partCount']
            and all(s['chapter']==data['chapters'][-1]['index'] and s['params']['material']==annex['opaqueMaterial']
                    and matches_source_pbr(op,pbr_from_source(s['params']['material'])) for s in affected),
            'historical glass PBR differs from archived part')
    return frozenset(actual)


def _reveal_geometry(doc,binary,steps,end,*,opaque_nodes=frozenset()):
    """Decode all prefix triangles separately from renderer or candidate ranking.

    Reject unsupported transforms/primitive materials rather than guess visibility.
    The raw original GLB has already been hash-bound by verified_document.
    This conservative ray oracle treats opaque fronts exactly as Three.js and
    other surfaces as possible blockers; only a confirmed opaque target can win.
    """
    import numpy as np
    from arachne_glb_bounds import _binary_payload,_position_rows
    require(type(end) is int and 1<=end<=len(steps),'not an archived geometry prefix')
    payload=_binary_payload(doc,binary)
    alltri=[];which=[];opaque=[];two=[]
    for stnum,st in enumerate(steps[:end],1):
        idx=st['node'];node=doc['nodes'][idx];mesh=doc['meshes'][node['mesh']]
        step_world_bounds(doc,binary,st)  # source mapping + original supported TRS guard
        x,y,z,w=node.get('rotation',[0,0,0,1]);scale=np.asarray(node.get('scale',[1,1,1]))
        require(np.all(scale>0),'visibility proof unsupported mirrored TRS')
        r=np.array(((1-2*y*y-2*z*z,2*x*y-2*z*w,2*x*z+2*y*w),
                    (2*x*y+2*z*w,1-2*x*x-2*z*z,2*y*z-2*x*w),
                    (2*x*z-2*y*w,2*y*z+2*x*w,1-2*x*x-2*y*y)))
        for p in mesh['primitives']:
            a=doc['accessors'][p['indices']];v=doc['bufferViews'][a['bufferView']]
            typ={5121:('<B',1),5123:('<H',2),5125:('<I',4)}
            require(a.get('componentType') in typ and not a.get('normalized') and 'sparse' not in a,
                    'unsupported visibility index encoding')
            code,size=typ[a['componentType']];count=a['count']
            vs=v.get('byteOffset',0);vl=v['byteLength'];ofs=a.get('byteOffset',0);stride=v.get('byteStride',size)
            require(v.get('buffer')==0 and all(type(q) is int for q in (vs,vl,ofs,stride,count))
                    and vs>=0 and ofs>=0 and stride>=size and stride%size==0 and count>0 and count%3==0
                    and vs+vl<=len(payload) and ofs+(count-1)*stride+size<=vl,
                    'invalid visibility index bounds')
            indices=np.array([struct.unpack_from(code,payload,vs+ofs+i*stride)[0]
                              for i in range(count)]).reshape(-1,3)
            pos=np.asarray(_position_rows(doc,payload,p['attributes']['POSITION']),dtype=float)
            require(int(indices.max())<len(pos),'visibility index outside POSITION')
            pos=(pos*scale)@r.T+np.asarray(node.get('translation',[0,0,0]))
            mat=doc['materials'][p['material']]
            alpha=mat.get('pbrMetallicRoughness',{}).get('baseColorFactor',[1,1,1,1])[3]
            isopaque=idx in opaque_nodes or mat.get('alphaMode','OPAQUE')=='OPAQUE' and alpha>=.999 and not (
                    mat.get('extensions',{}).get('KHR_materials_transmission',{}).get('transmissionFactor',0)>0)
            alltri.append(pos[indices]);which.extend([stnum]*len(indices))
            opaque.extend([isopaque]*len(indices));two.extend([bool(mat.get('doubleSided'))]*len(indices))
    require(bool(alltri),'empty visibility triangle prefix')
    tri=np.concatenate(alltri,axis=0)
    return tri,np.asarray(which),np.asarray(opaque),np.asarray(two)

def _enclosed_step(cut):
    """Only this registered, source-verified shot may show dimensions without a locator."""
    if not cut or 'enclosed' not in cut:return None
    require(cut=={'policy':'n19-reading-corner-v1','start':587,'end':653,
                  'ranges':[[587,641],[643,653]],'enclosed':{'step':642,'container':640}},
            'unregistered enclosed step')
    return 642

def _enclosed_parts(cut):
    if cut and 'enclosedParts' in cut:
        require(cut in (RUG_VIEW,CHECKOUT_V1,CHECKOUT_VIEW,CLOCK_CASE_VIEW),'unregistered enclosed parts')
        return {p['step']:p for p in cut['enclosedParts']}
    step=_enclosed_step(cut)
    return {} if step is None else {step:{**cut['enclosed'],'label':'咖啡液面 · 杯内遮挡'}}

def _verify_kernel_contact(shell,vertices,normals,offsets,points,eye,part):
    """Prove containment even when a rounded bevel makes the shell nonconvex."""
    import numpy as np
    require(np.any((eye<vertices.min(axis=0)-1e-6)|(eye>vertices.max(axis=0)+1e-6)),
            'camera inside enclosure bounds')
    # A winding number of +1 puts the center inside the closed oriented shell.
    # Each segment to the target stays in every inward half-space, so it
    # cannot cross a shell triangle before its endpoint.
    distances=points@normals.T-offsets
    require(distances.mean(axis=0).max()<-1e-6,'target center outside enclosure kernel')
    directions=shell-points.mean(axis=0)
    directions/=np.linalg.norm(directions,axis=2,keepdims=True)
    a,b,c=directions.transpose(1,0,2)
    def dot(u,v):return (u*v).sum(axis=1)
    winding=np.arctan2(dot(a,np.cross(b,c)),1+dot(a,b)+dot(b,c)+dot(c,a)).sum()/(2*np.pi)
    require(abs(winding-1)<1e-7,'invalid enclosure winding')
    margin=-float(distances.max())
    touch=distances>=-1e-10
    touched=touch.any(axis=1)
    if part['contact']=='interior':
        require(margin>1e-6,'target not strictly inside enclosure kernel')
        return {'step':part['step'],'container':part['container'],'vertices':len(points),
                'contact':part['contact'],'kernelMarginMeters':round(margin,9),'touchingVertices':0}
    # This registered stripe has four lower corners inside, and only its
    # four upper corners can coincide with the rug's horizontal top plane.
    require(part['contact']=='flush' and margin>=-1e-10 and len(points)==8 and touched.sum()==4
            and distances[~touched].max()<-1e-6
            and np.all(np.abs(points[touched,1]-vertices[:,1].max())<1e-10)
            and np.all(normals[touch.any(axis=0),1]>1-1e-10),'invalid flush contact')
    return {'step':part['step'],'container':part['container'],'vertices':len(points),
            'contact':part['contact'],'kernelMarginMeters':round(margin,9),
            'touchingVertices':int(touched.sum())}

def _verify_enclosure(geo,cut,camera,frame):
    """Prove the registered contact against a closed opaque shell."""
    import numpy as np
    step=frame['step'];part=_enclosed_parts(cut).get(step)
    require(part is not None and frame['screenAnchor'] is None
            and (frame.get('hudFit') or {}).get('displayAnchor') is None,
            'enclosed step must not claim a visible locator')
    cards=[p for p in frame['hud']['popups'] if p['kind']=='dimensions']
    require(len(cards)==1 and cards[0].get('rect') and cards[0].get('anchor') is None,
            'enclosed dimension card must identify the hidden target')
    if cut==CLOCK_CASE_VIEW:
        require(cards[0].get('mode')=='floating-card' and 'compact' not in cards[0]
                and cards[0].get('enclosedTitle')=='新增'+part['label']+' · 程序化操作',
                'enclosed dimension card must identify the hidden target')
    else:
        require(cards[0].get('compact',{}).get('titleLines')==part['label'].split(' · ')+['尺寸'],
                'enclosed dimension card must identify the hidden target')
    container=part['container']
    tri,steps,opaque,_=geo
    shell=tri[steps==container]
    inner=tri[steps==step]
    require(len(shell) and len(inner) and opaque[steps==container].all(),'missing or transparent enclosure')
    # Matching edges in both directions rules out holes and inconsistent winding.
    vertices,indices=np.unique(shell.reshape(-1,3),axis=0,return_inverse=True)
    faces=indices.reshape(-1,3)
    edges=np.stack((faces,np.roll(faces,-1,axis=1)),axis=-1).reshape(-1,2)
    _,counts=np.unique(np.sort(edges,axis=1),axis=0,return_counts=True)
    require(np.all(counts==2) and len(np.unique(edges,axis=0))==len(edges),'open or misoriented enclosure')
    a,b,c=shell.transpose(1,0,2)
    normals=np.cross(b-a,c-a)
    lengths=np.linalg.norm(normals,axis=1)
    require(np.all(lengths>1e-12),'degenerate enclosure')
    normals/=lengths[:,None]
    offsets=(a*normals).sum(axis=1)
    points=np.unique(inner.reshape(-1,3),axis=0)
    if 'contact' in part:
        return _verify_kernel_contact(shell,vertices,normals,offsets,points,np.asarray(camera['eye']),part)
    require(np.max(vertices@normals.T-offsets)<1e-7,'enclosure is not outward convex')
    require(np.max(normals@np.asarray(camera['eye'])-offsets)>1e-6,'camera inside enclosure')
    clearance=-float(np.max(points@normals.T-offsets))
    require(clearance>1e-6,'target not strictly inside enclosure')
    return {'step':step,'container':container,'vertices':len(points),'minClearanceMeters':round(clearance,9)}

def _reveal_ray_hit(geo,camera,anchor,st,w,h):
    """Nearest forward triangle on a pixel ray, independent of native hit label."""
    import numpy as np
    tri,steps,opaque,two=geo
    eye=np.asarray(camera['eye'],dtype=float)
    f=np.asarray(camera['target'],dtype=float)-eye;f/=np.linalg.norm(f)
    r=np.cross(f,camera['up']);r/=np.linalg.norm(r);u=np.cross(r,f)
    x=2*anchor[0]/w-1;y=1-2*anchor[1]/h;t=math.tan(math.radians(camera['fov']/2))
    ray=f+x*t*w/h*r+y*t*u;ray/=np.linalg.norm(ray)
    # Möller–Trumbore, with front-side culling and a tiny edge tolerance.
    e1=tri[:,1]-tri[:,0];e2=tri[:,2]-tri[:,0]
    p=np.cross(ray,e2);det=np.einsum('ij,ij->i',e1,p)
    valid=(steps<=st)&((det>1e-12)|(two&(np.abs(det)>1e-12)))
    inv=np.zeros(len(det));inv[valid]=1/det[valid]
    tv=eye-tri[:,0];b=np.einsum('ij,ij->i',tv,p)*inv
    q=np.cross(tv,e1);c=(q@ray)*inv;dist=np.einsum('ij,ij->i',e2,q)*inv
    valid &= (b>=-1e-8)&(c>=-1e-8)&(b+c<=1+1e-8)&(dist>1e-6)
    if not bool(np.any(valid)):return None
    i=np.argmin(np.where(valid,dist,np.inf))
    # If another visible object is coplanar at the hit, a unique target is
    # not established. Duplicate triangles belonging to the same part are OK.
    if np.any(valid&(steps!=steps[i])&(np.abs(dist-dist[i])<=1e-7)):
        return None
    return int(steps[i]) if bool(opaque[i]) else None

def _chapter_pixel_hit(geo,camera,anchor,st,w,h,checked):
    """Check the displayed pixel, not just a nearby projected vertex.

    Reuse an intersection only for the exact same readback, visible prefix
    and pixel. A different step can add a blocker even on a static shot.
    """
    require(isinstance(anchor,list) and len(anchor)==2 and
            all(type(v) in (int,float) and math.isfinite(v) for v in anchor),
            f'missing or invalid chapter view anchor at step {st}')
    x,y=anchor[0]*w,anchor[1]*h
    require(0<=x<w and h*80/720<=y<=h*666/720 and
            all(abs(v-math.floor(v)-.5)<1e-5 for v in (x,y)),
            f'chapter view anchor is not a safe pixel center at step {st}')
    pixel=(math.floor(x)+.5,math.floor(y)+.5)
    require(camera['projection']=='perspective','chapter view requires perspective projection')
    key=(st,pixel,w,h,tuple(camera['eye']),tuple(camera['target']),tuple(camera['up']),camera['fov'])
    if key not in checked:
        require(_reveal_ray_hit(geo,camera,pixel,st,w,h)==st,
                f'chapter view pixel blocked or on another part at step {st}')
        checked.add(key)
    return int(x),int(y)

def _verify_chapter_rasters(render,manifest,data,targets,hold_paths,*,ordinary_indices=()):
    """Decode each native raster once. Every composite, including holds, needs its own check."""
    from PIL import Image
    from arachne_anchor_probe import verify_chapter_pixels,verify_dimension_popup
    size=(manifest['width'],manifest['height'])
    groups={};files={};held=set(hold_paths);ordinary_indices=set(ordinary_indices)
    for i,pixel in targets:
        f=manifest['frames'][i];digest=f['nativeCaptureSha256']
        if digest not in groups:
            # Only alias keys already bound to the independently verified hold schedule.
            key=f'native-hold/{i+1:06d}.png'
            rel=key if render/key in held else f'native-chapter/{i+1:06d}.png'
            files[digest]=rel
            groups[digest]=[]
        require(f.get('chapterNativeFile')==files[digest],f'chapter native raster reference mismatch at frame {i}')
        groups[digest].append((i,f,pixel))
    paths=[]
    for digest,frames in groups.items():
        path=render/files[digest]
        require(path.is_file() and sha(path)==digest,'chapter native raster digest mismatch')
        paths.append(path)
        with Image.open(path) as raw:
            require(raw.format=='PNG' and raw.mode=='RGBA' and raw.size==size,'invalid chapter native raster')
            for i,f,pixel in frames:
                if i in ordinary_indices:
                    require(pixel is not None and raw.getpixel(pixel)[3]>=250,
                            'ordinary exact anchor lacks opaque native raster')
                    continue
                with Image.open(render/f['file']) as composite:
                    step=data['steps'][f['step']-1]
                    if pixel is None:
                        # Enclosed parts in the unscaled clock shot still need
                        # an independently clear, source-bound dimension card.
                        require(not any(f.get(k) for k in ('hudFit','detailTransition','detailFullFrame'))
                                and verify_dimension_popup(f,step,raw,composite,chapter_view=True),
                                'enclosed chapter dimensions missing')
                        continue
                    args=(f,step,raw,composite,pixel)
                    # The detail and dense HUD verifiers independently reproduce
                    # these transforms. The ray still addresses the original PNG.
                    fit=f.get('hudFit')
                    tr=f.get('detailTransition')
                    if f.get('detailFullFrame'):
                        require(raw.getpixel(pixel)[3]>=250,'chapter wide anchor lacks opaque native raster')
                        continue
                    if fit or tr:
                        rel=fit['layoutFile'] if fit else tr['layoutWideFile']
                        digest_expected=fit['layoutSha256'] if fit else tr['layoutWideSha256']
                        layout_path=render/rel
                        require(sha(layout_path)==digest_expected,'chapter layout digest mismatch')
                        with Image.open(layout_path) as layout:
                            require(layout.mode=='RGBA' and layout.size==size,'invalid chapter layout raster')
                            verify_chapter_pixels(*args,layout=layout)
                    else:
                        verify_chapter_pixels(*args)
    return paths

def _reveal_fit(cfg,source_geometry,data,w,h):
    doc,binary=source_geometry
    bounds=[step_world_bounds(doc,binary,data['steps'][n-1]) for n in cfg['groupSteps']]
    union=[[fn(v[k][j] for v in bounds) for j in range(3)]
           for k,fn in ((0,min),(1,max))]
    camera=cfg['camera'];box=_check_rect(_project_box(union,camera,w,h),w,h)
    ndc=max(abs(2*box[0]/w-1),abs(2*box[2]/w-1),
            abs(1-2*box[1]/h),abs(1-2*box[3]/h))
    require(ndc<=.84+1e-7 and abs(ndc-cfg['maxGroupNDC'])<=2e-6,
            'visibility group fails independently projected fit')
    d=[a-b for a,b in zip(camera['eye'],camera['target'])]
    elevation=math.degrees(math.atan2(d[1],math.hypot(d[0],d[2])))
    require(elevation<=0 and abs(elevation-cfg['elevationDegrees'])<=1e-6,
            'visibility camera is not a lower viewpoint')
    # Verify the camera eye is outside all earlier primitive AABBs.
    eye=camera['eye'];end=cfg['steps'][-1]
    for st in data['steps'][:end]:
        b=step_world_bounds(doc,binary,st)
        require(not all(l-.003<=e<=r+.003 for l,r,e in zip(*b,eye)),
                'visibility camera eye intersects visible geometry AABB')
    return box,ndc,elevation

def _safe_rect(rect,w,h):
    return rect if 0<=rect[0]<rect[2]<=w and 0<=rect[1]<rect[3]<=h else None

def _clear_rect(a,b,pad):
    return a[2]+pad<=b[0]+1e-6 or b[2]+pad<=a[0]+1e-6 or a[3]+pad<=b[1]+1e-6 or b[3]+pad<=a[1]+1e-6

def _expected_panel(target,group,anchor,size,w,h,pad=12):
    if target is None:return None
    guard=group or target;cw,ch=size
    frame=[24,205*h/720+pad,w-24,h-54*h/720]
    if cw>frame[2]-frame[0] or ch>frame[3]-frame[1]:return None
    clamp=lambda x,a,b:max(a,min(b,x))
    x=clamp(anchor[0]-cw/2,frame[0],frame[2]-cw);y=clamp(anchor[1]-ch/2,frame[1],frame[3]-ch)
    rnd=lambda z:math.floor(z+.5)
    options=[('left',math.floor(guard[0]-pad-cw),rnd(y)),
             ('right',math.ceil(guard[2]+pad),rnd(y)),
             ('bottom',rnd(x),math.ceil(guard[3]+pad)),
             ('top',rnd(x),math.floor(guard[1]-pad-ch))]
    candidates=[]
    for i,(side,x,y) in enumerate(options):
        r=[x,y,x+cw,y+ch]
        if r[0]<frame[0] or r[1]<frame[1] or r[2]>frame[2] or r[3]>frame[3] or not _clear_rect(r,guard,pad):continue
        endpoint=[clamp(anchor[0],r[0],r[2]),clamp(anchor[1],r[1],r[3])]
        candidates.append((i//2,math.dist(anchor,endpoint),i,r,endpoint,side))
    return min(candidates) if candidates else None

def _verify_callout(c,anchor,target,group,raw,composite,w,h):
    require(isinstance(c,dict) and c.get('basis')=='native world mesh AABB projected through actual captured camera'
            and c.get('canvas')==[w,h] and c.get('padding')==12
            and _same(_values(c.get('anchor'),2),anchor,1e-6),'invalid safe callout identity')
    for key,rect in (('targetRect',target),('groupRect',group)):
        if rect is None:
            require(c.get(key) is None,'unproven callout projection')
        else:
            require(_same(_values(c.get(key),4),rect,1),'callout projection differs from original GLB')
    original=_values(c.get('originalPanelRect'),4)
    size=[original[2]-original[0],original[3]-original[1]]
    # Exact maximum from pinned V8 callout(): width clamp 122..350,
    # one-line height30 or confirmed secondary annotation height50.
    require(122<=size[0]<=350 and abs(size[0]-round(size[0]))<1e-6
            and any(abs(size[1]-h0)<1e-6 for h0 in (30,50)),
            'invalid original panel extent')
    expected=_expected_panel(target,group,anchor,size,w,h)
    mode=c.get('mode')
    require(mode in ('target-safe-card','anchor-only'),'unknown safe callout mode')
    endpoint=anchor
    if mode=='target-safe-card':
        panel=_check_rect(c.get('panelRect'),w,h)
        require(expected is not None and _same(panel,expected[3],1)
                and _same(c.get('endpoint') or [],expected[4],1) and c.get('side')==expected[5],
                'callout does not reproduce independently calculated placement')
        require(panel[1]>=205 and panel[3]<=h-54,'callout occupies protected HUD/timeline')
        require(target is not None and _clear_rect(panel,target,12),'callout overlaps target')
        require(group is None or _clear_rect(panel,group,12),'callout overlaps group')
        require(c.get('groupClear') is (group is not None),'misstated group clearance')
        endpoint=_values(c.get('endpoint'),2);side=c.get('side')
        require(side in ('left','right','bottom','top') and _pixel_in(endpoint,panel,1),
                'callout endpoint outside panel')
        # Endpoint may be on either side depending on relative placement; it
        # must be on a real card edge, not in the model interior.
        require(min(abs(endpoint[0]-panel[0]),abs(endpoint[0]-panel[2]),
                    abs(endpoint[1]-panel[1]),abs(endpoint[1]-panel[3]))<=1,
                'callout endpoint not on panel edge')
    else:
        require(expected is None and c.get('groupClear') is False,'unnecessary anchor-only fallback')
        require(c.get('panelRect') is None and c.get('endpoint') is None and c.get('side') is None,
                'anchor-only claims an actual card')
    # Directly compare native opaque pixels within the target/group bounds,
    # excluding the verified small anchor glyph and connector. A forged safe
    # placement with an actually overlapping opaque box cannot pass.
    import numpy as np
    A=np.frombuffer(raw,dtype=np.uint8).reshape(h,w,4);B=np.frombuffer(composite,dtype=np.uint8).reshape(h,w,4)
    v=np.asarray(endpoint)-anchor;den=float(v@v)
    errors=[];counts=[]
    for rect in (target,group):
        if rect is None:
            errors.append(None);counts.append(0);continue
        x0,y0,x1,y1=rect
        yy,xx=np.mgrid[max(205,math.ceil(y0)):min(h-66,math.floor(y1)+1),max(0,math.ceil(x0)):min(w,math.floor(x1)+1)]
        if not xx.size:
            errors.append(None);counts.append(0);continue
        dx=xx-anchor[0];dy=yy-anchor[1]
        q=np.clip((dx*v[0]+dy*v[1])/den,0,1) if den else 0
        mask=((dx-q*v[0])**2+(dy-q*v[1])**2>8**2)&(A[yy,xx,3]>=250)
        count=int(mask.sum());counts.append(count)
        if not count:
            errors.append(None);continue
        delta=np.abs(A[yy[mask],xx[mask],:3].astype(int)-B[yy[mask],xx[mask],:3].astype(int))
        error=float(delta.mean())
        require(error<=2,'safe callout composite covers native target/group pixels')
        errors.append(error)
    require(sum(counts)>0,'safe callout lacks independent visible pixel samples')
    return mode,errors,counts

def _verified_callout_context(c,anchor,target,group,raw,composite,w,h,backdrop=True):
    # Keep target/group proof as an independent prerequisite. No crop,
    # enlarged exclusion strip, or untrusted overlay mask is accepted.
    proof=_verify_callout(c,anchor,target,group,raw,composite,w,h)
    import numpy as np
    A=np.frombuffer(raw,dtype=np.uint8).reshape(h,w,4)
    B=np.frombuffer(composite,dtype=np.uint8).reshape(h,w,4)
    yy,xx=np.mgrid[170:h-66,0:w]
    opaque=A[yy,xx,3]>=250
    a=np.asarray(anchor,dtype=float);ep=np.asarray(c.get('endpoint') or anchor,dtype=float)
    v=ep-a;den=float(v@v);dx=xx-a[0];dy=yy-a[1]
    q=np.clip((dx*v[0]+dy*v[1])/den,0,1) if den else 0
    anchor_mask=dx**2+dy**2<=5**2  # r3 + 1px stroke + AA
    leader_mask=((dx-q*v[0])**2+(dy-q*v[1])**2<=2**2) if den else np.zeros_like(opaque)
    panel_mask=np.zeros_like(opaque)
    if c['mode']=='target-safe-card':
        l,t,r,b=c['panelRect']
        panel_mask=(xx>=l-2)&(xx<=r+2)&(yy>=t-2)&(yy<=b+2)
        # The pinned opaque #0e242e card must actually occupy its predicted
        # position rather than an arbitrary mask hiding a wrong render.
        interior=B[math.ceil(t+4):math.floor(b-4),math.ceil(l+4):math.floor(r-4),:3]
        needfill=(np.abs(interior.astype(int)-[14,36,46]).max(axis=2)<=3).mean()
        require(needfill>=.40,'predicted callout card missing from composited pixels')
        # On opaque contrast backgrounds, independently observe the expected
        # 1px mint leader rather than accept a declared path with no drawing.
        if den:
            loc=(q>.04)&(q<.96)&(opaque)&(~panel_mask)&(~anchor_mask)&(leader_mask)
            native=A[yy,xx,:3].astype(float);direction=np.asarray([155,241,221])-native
            contrast=(direction**2).sum(axis=2)
            loc &= contrast>=60**2
            if loc.sum()>=30:
                delta=B[yy,xx,:3].astype(float)-native
                progress=(delta*direction).sum(axis=2)/np.maximum(contrast,1)
                require((progress[loc]>.15).mean()>=.08,'expected callout leader absent from composited pixels')
    excluded=panel_mask|leader_mask|anchor_mask
    require(excluded.sum()<=w*h*.025,'callout exclusion exceeds pinned pixel budget')
    keep=opaque&~excluded
    require(keep.sum()>=100 and keep.sum()>=opaque.sum()*.90,'callout hides excessive native context')
    # Preserve the original <=5 RGB MAE threshold on full-resolution opaque
    # pixels and on the legacy 4px sample lattice. Keep excluded-area counts
    # alongside unmasked MAE, never silently report occlusion as absent.
    alpha=np.asarray([_scrim_alpha(y,h) if backdrop else 0 for y in range(170,h-66)])[:,None,None]
    expected=np.floor((A[170:h-66,:,:3].astype(float)*(255-alpha)+np.asarray(HUD_SCRIM['rgb'])*alpha)/255+.5)
    delta=np.abs(expected-B[170:h-66,:,:3]).mean(axis=2)
    lattice=np.zeros_like(keep);lattice[::4,::4]=True
    sample=keep&lattice
    require(sample.sum()>=100,'too few original context lattice samples')
    error=float(delta[keep].mean());sample_error=float(delta[sample].mean())
    require(error<=5 and sample_error<=5,'final composite does not show transformed native context')
    return proof,{'unmaskedRGBMAE':float(delta[opaque].mean()),'fullRGBMAE':error,
        'latticeRGBMAE':sample_error,'opaquePixels':int(opaque.sum()),'excludedOpaquePixels':int((opaque&excluded).sum()),
        'excludedCanvasPixels':int(excluded.sum()),'verifiedOpaquePixels':int(keep.sum()),
        'visibleOpaqueFraction':float(keep.sum()/opaque.sum())}

def _verify_interior_anchor(v,a,raw,w,h,geo,st,ray_results):
    """Stricter opt-in proof: actual pixel center, bounded native seed, all 3x3
    raw pixels exactly opaque and independent full-prefix first-hit geometry.
    The legacy rounded-alpha gate remains independently enforced.
    """
    p=v.get('interiorSelection')
    require(isinstance(p,dict) and p.get('policy')=='opaque-interior-pixel-v1'
            and p.get('radiusPixels')==3 and p.get('minNeighborhoodAlpha')==255,
            'missing strict interior reveal policy')
    radius=3
    xi,yi=math.floor(a[0]),math.floor(a[1])
    require(a==[xi+.5,yi+.5] and 1<=xi<w-1 and 1<=yi<h-1,
            'strict reveal anchor is not an interior pixel center')
    seed=_values(p.get('seed'),2)
    require(0<=seed[0]<w and h*255/720<=seed[1]<=h*666/720 and
            abs(xi-math.floor(seed[0]))<=radius and abs(yi-math.floor(seed[1]))<=radius,
            'strict reveal pixel outside bounded safe seed scan')
    count,checked,index=p.get('candidateCount'),p.get('checked'),p.get('seedIndex')
    require(type(count) is int and type(checked) is int and type(index) is int
            and 1<=checked<=count<=min(128,v['safeFirstHits']*(2*radius+1)**2)
            and 0<=index<v['safeFirstHits'],
            'invalid strict interior scan counters')
    for label,point in (('seed',seed),('center',a)):
        key=(st,*point)
        if key not in ray_results:ray_results[key]=_reveal_ray_hit(geo,v['actualCamera'],point,st,w,h)
        require(ray_results[key]==st,'strict interior '+label+' is not original GLB target first-hit')
    require(len(raw)==w*h*4 and all(raw[(y*w+x)*4+3]==255
                for y in range(yi-1,yi+2) for x in range(xi-1,xi+2)),
            'strict interior reveal 3x3 alpha is not fully opaque')
    return 9

def _verify_visibility_reveal(data,plan,m,render,source_geometry,prefix_triangles,require_safe_callout=False):
    steps=_reveal_steps(plan)
    if not steps:
        require(not require_safe_callout,'required safe callout proof missing')
        require(m.get('visibilityClose') is None,'unplanned manifest visibility-close policy')
        require(not any(f.get('visibilityReveal') is not None for f in m['frames']),
                'unplanned native visibility reveal')
        return None,[],[]
    require(source_geometry is not None,'native reveal lacks original SHA-bound geometry')
    cfg=plan['visibilityClose'];w,h=m['width'],m['height']
    require(m.get('visibilityClose')==cfg,'native manifest visibility-close plan mismatch')
    static=m.get('hudBackdrop')==STATIC_SCRIM
    require(static or m.get('hudBackdrop')==HUD_SCRIM,'native reveal requires readable chapter HUD')
    assets=_static_header_assets(m,render,w,h) if static else None
    header_error=header_samples=header_contrast=0
    box,ndc,elevation=_reveal_fit(cfg,source_geometry,data,w,h)
    geo=_reveal_geometry(*source_geometry,data['steps'],steps[-1])
    require(len(geo[0])==prefix_triangles[steps[-1]],'decoded reveal triangle prefix mismatch')
    paths=[];sample_indices=[];ray_results={};errors=[];opaque_counts=[];counts={};callouts=[];context_proofs=[]
    for i,(r,f) in enumerate(zip(plan['frames'],m['frames'],strict=True)):
        st=r['sourceStep'];v=f.get('visibilityReveal')
        if st not in steps:
            require(v is None,'unplanned reveal evidence on prior step')
            continue
        require(isinstance(v,dict) and v.get('kind')=='native-full-frame',
                'missing native visibility reveal evidence')
        require(v.get('step')==v.get('visible')==st and v.get('triangles')==prefix_triangles[st]==f['mainTriangles'],
                'native visibility reveal prefix mismatch')
        require(v.get('firstHitTarget')==f['name']==data['steps'][st-1]['name']
                and v.get('firstHitNode')==f['node']==data['steps'][st-1]['node'],
                'native reveal first-hit identity mismatch')
        _camera_check(v['camera'],cfg['camera']);_camera_check(v['actualCamera'],cfg['camera'])
        require(v['actualCamera']==f['actualCamera'],'reveal native camera evidence differs')
        counters=[v.get(k) for k in ('sampleCount','inFrustumSamples','targetFirstHits','safeFirstHits')]
        require(all(type(q) is int for q in counters)
                and counters[0]>=counters[1]>=counters[2]>=counters[3]>=1,
                'invalid native visibility ray sample counts')
        a=_values(v['anchor'],2)
        require(0<=a[0]<w and a[1]>=255*h/720 and a[1]<=h-54*h/720,
                'native reveal hit outside safe teaching canvas')
        require(_same([a[0]/w,a[1]/h],_values(f['screenAnchor'],2),1e-8),
                'native reveal anchor differs from registered hit')
        # Independently test target AABB and exact first-hit triangle in full
        # visible source prefix; every asserted native anchor is ray-tested.
        target=_project_box(step_world_bounds(*source_geometry,data['steps'][st-1]),cfg['camera'],w,h)
        require(_pixel_in(a,target,1),'native reveal hit outside source target projection')
        key=(st,*a)
        if key not in ray_results:ray_results[key]=_reveal_ray_hit(geo,v['actualCamera'],a,st,w,h)
        require(ray_results[key]==st,'independent original GLB first-hit differs from native reveal')
        require(v.get('rawFile')==f'native-reveal/{i+1:06d}.png'
                and v.get('rawSha256')==f['nativeCaptureSha256'],
                'native reveal raw path/digest differs')
        path=render/v['rawFile'];raw=_raw_evidence(path,v['rawSha256'],w,h)
        # Target ray must actually strike an opaque captured pixel (sampling
        # a 3x3 pixel neighborhood for subpixel raster-edge rounding).
        xx,yy=int(round(a[0])),int(round(a[1]))
        alphas=[raw[(y*w+x)*4+3] for y in range(max(0,yy-1),min(h,yy+2))
                for x in range(max(0,xx-1),min(w,xx+2))]
        require(alphas and max(alphas)>=250,'native reveal hit is not opaque in raw capture')
        px=v.get('rawAnchorPixel',{});xi,yi=px.get('x'),px.get('y')
        require(type(xi) is int and type(yi) is int and 0<=xi<w and 0<=yi<h
                and xi==min(w-1,math.floor(a[0])) and yi==min(h-1,math.floor(a[1])),
                'native reveal raw anchor pixel is not the projected hit')
        pixel=list(raw[(yi*w+xi)*4:(yi*w+xi)*4+4])
        require(px.get('rgba')==pixel and pixel[3]>0,'native reveal raw anchor pixel mismatch')
        if cfg.get('policy')=='first-blocked-pair-v1':
            _verify_interior_anchor(v,a,raw,w,h,geo,st,ray_results)
        else:
            require('interiorSelection' not in v,'unexpected strict interior reveal policy')
        opaque_counts.append(sum(q>=250 for q in alphas))
        composite=_raw_image(render/f['file'],w,h)
        if static:
            he,hn,hc=_verify_static_header_pixels(raw,composite,w,h,assets)
            header_error+=he;header_samples+=hn;header_contrast+=hc
        callout=v.get('calloutPlacement')
        if require_safe_callout or callout is not None:
            bounds=[step_world_bounds(*source_geometry,data['steps'][n-1]) for n in cfg['groupSteps'] if n<=st]
            union=[[fn(v[k][j] for v in bounds) for j in range(3)] for k,fn in ((0,min),(1,max))]
            group=_safe_rect(_project_box(union,v['actualCamera'],w,h),w,h)
            actual_target=_safe_rect(_project_box(step_world_bounds(*source_geometry,data['steps'][st-1]),v['actualCamera'],w,h),w,h)
            checked,context_proof=_verified_callout_context(callout,a,actual_target,group,raw,composite,w,h,not static)
            callouts.append(checked);context_proofs.append(context_proof);errors.append(context_proof['fullRGBMAE'])
        else:
            errors.append(_check_composited_context(raw,composite,w,h,not static))
        require(f.get('detailPopover') is None and f.get('detailTransition') is None
                and not f.get('detailSuppressed'),'reveal cannot be mislabeled as linked inset')
        if st not in counts:sample_indices.append(i)
        counts[st]=counts.get(st,0)+1;paths.append(path)
    require(set(counts)==set(steps),'incomplete native reveal coverage')
    if static:require(header_samples>=300 and header_contrast>=100 and header_error/header_samples<=3,'static header not visible or inconsistent in real reveal pixels')
    return {'steps':steps,'frames':sum(counts.values()),'framesPerStep':counts,
            'nativeAnchorFrames':sum(counts.values()),'independentRayQueries':len(ray_results),
            'firstHitTargetsVerified':True,'actualCameraReadbacks':sum(counts.values()),
            'fullPrefixTrianglesVerified':True,'groupProjectedRect':box,'maxGroupNDC':ndc,
            'elevationDegrees':elevation,'minOpaqueAnchorNeighborhoodPixels':min(opaque_counts),
            'maxFinalCompositeRGBMAE':max(errors),
            **({'safeCallout':{'modeCounts':{mode:sum(c[0]==mode for c in callouts) for mode in ('target-safe-card','anchor-only')},
                'maxTargetRGBMAE':max((c[1][0] for c in callouts if c[1][0] is not None),default=None),
                'maxGroupRGBMAE':max((c[1][1] for c in callouts if c[1][1] is not None),default=None),
                'verifiedTargetPixels':sum(c[2][0] for c in callouts),'verifiedGroupPixels':sum(c[2][1] for c in callouts),
                'contextCoverage':{'minVisibleOpaqueFraction':min(c['visibleOpaqueFraction'] for c in context_proofs),
                    'maxExcludedCanvasPixels':max(c['excludedCanvasPixels'] for c in context_proofs),
                    'maxExcludedOpaquePixels':max(c['excludedOpaquePixels'] for c in context_proofs),
                    'maxUnmaskedRGBMAE':max(c['unmaskedRGBMAE'] for c in context_proofs),
                    'maxFullRGBMAE':max(c['fullRGBMAE'] for c in context_proofs),
                    'maxLatticeRGBMAE':max(c['latticeRGBMAE'] for c in context_proofs)}}}
               if callouts else {}),'proofScope':'native full-frame capture + independent original GLB pixel-ray first-hit; no historical GUI claim'},paths,sample_indices

def compare_v6_baseline(old,new,reveal_steps):
    """Compare a SHA-checked prior V6 manifest to final V7 after cloud rendering.

    Not a claim of source/camera-only equivalence: all unchanged raw capture
    bytes and detailed camera/anchor records must match exactly.
    """
    require(old['source']==new['source'] and old['range']==new['range']
            and old['renderedSteps']==new['renderedSteps'] and len(old['frames'])==len(new['frames']),
            'V6 baseline source/range differs')
    require(old['detailCaptures']==new['detailCaptures'],'V6 native detail capture changed')
    fields=('outputFrame','step','visible','node','name','actualCamera','nativeCaptureSha256','mainTriangles','screenAnchor')
    checked=0;changed=set()
    for a,b in zip(old['frames'],new['frames'],strict=True):
        require(a['step']==b['step'] and a['outputFrame']==b['outputFrame'],
                'V6 baseline schedule differs')
        if a['step'] in reveal_steps:
            require(a['actualCamera']!=b['actualCamera'],'planned reveal did not change camera')
            changed.add(a['step']);continue
        require(all(a[k]==b[k] for k in fields),'unplanned V6 native frame changed')
        checked+=1
    require(changed==set(reveal_steps),'baseline reveal steps absent')
    return {'unchangedNativeFrames':checked,'allSourceStepsAndOrderUnchanged':True,
            'unchangedDetailCaptures':len(old['detailCaptures']),'changedOnlySteps':sorted(changed)}



def _verify_capture_sampling(plan_bytes, plan, manifest, render, allow):
    """Validate held outputs as explicit references, never fresh observations."""
    sampling=manifest.get('captureSampling')
    require((sampling is not None)==allow,'capture sampling requires explicit proof-only opt-in')
    fields={'captureKind','captureRef','effectiveCamera','rawHoldFile'}
    if not allow:
        require(not any(fields.intersection(f) for f in manifest['frames']),'unexpected capture sampling fields')
        return None,[]
    from arachne_capture_hold import verify_schedule,verify_runtime_receipt
    path=render/'hold-schedule.json'; side=json.loads(path.read_bytes())
    verify_schedule(plan_bytes,side,protect_steps=_linked_detail_steps(plan))
    require(side['heldPlanFrames']>0 and manifest.get('publicReleaseEligible') is False,'capture hold proof must contain genuine holds and remain unpublished')
    verify_runtime_receipt(manifest['provenance'].get('captureSamplingRuntime',{}))
    require(manifest['provenance']['captureSamplingRuntime']['sourceCommit']==manifest['provenance']['runtimeSourceCommit'],'capture hold runtime provenance mismatch')
    require(sampling=={'policy':side['policy'],'scheduleSha256':sha(path),'logicalFrames':side['planFrames'],
                      'nativeCaptures':side['plannedNativeCaptures'],'heldFrames':side['heldPlanFrames'],'publicReleaseEligible':False},
            'capture sampling counters or source digest mismatch')
    keys={r['nativeCapturePlanFrame'] for r in side['rows'] if r['disposition']=='hold'}
    frames=manifest['frames']; raw_paths=[]; w,h=manifest['width'],manifest['height']
    require((w,h)==(1280,720),'capture hold requires standard native 720p')
    for i,(r,f) in enumerate(zip(side['rows'],frames,strict=True)):
        key=r['nativeCapturePlanFrame']
        require(f.get('captureKind')==r['disposition'] and f.get('captureRef')==key and f['step']==r['sourceStep'],
                'capture sampling frame/ref differs from verified plan')
        if r['disposition']=='native-capture':
            require(key==i and f.get('actualCamera') is not None and f.get('effectiveCamera')==f['actualCamera'],
                    'native key requires actual camera readback')
            if i in keys:
                rel=f'native-hold/{i+1:06d}.png'
                require(f.get('rawHoldFile')==rel,'native hold key PNG path mismatch')
                file=render/rel;_raw_evidence(file,f['nativeCaptureSha256'],w,h,decode=False);raw_paths.append(file)
            else:require('rawHoldFile' not in f,'unexpected hold key PNG')
        else:
            k=frames[key]
            require(key<i and f.get('actualCamera') is None and f.get('nativeMs')==0 and k.get('captureKind')=='native-capture',
                    'held row cannot claim an actual capture or chain references')
            require(f.get('effectiveCamera')==k.get('actualCamera') and f.get('rawHoldFile')==k.get('rawHoldFile'),
                    'held effective camera or raw PNG differs from key')
            require(not any(f.get(v) is not None for v in ('detailPopover','detailTransition','detailFullFrame','visibilityReveal')),
                    'held row cannot claim a special native observation')
            for name in ('step','visible','node','name','nativeCaptureSha256','mainTriangles','screenAnchor','glassMaterial','glassApplied'):
                require(f.get(name)==k.get(name),'held native evidence differs from key: '+name)
    require(set((render/'native-hold').iterdir())==set(raw_paths),'unexpected hold native PNG evidence')
    return side,[path,*raw_paths]


def _verify_dense_native_hud(plan, m, render, data, source_geometry, hold):
    """Independently prove chapter-stable full-frame fit and visible native
    parameter cards. The raw source coordinates/camera evidence stay untouched.
    """
    from PIL import Image
    import numpy as np
    from arachne_anchor_probe import verify_dimension_popup
    profile=m.get('nativeHudFit')
    cut=plan.get('chapterView') or {}
    lamp=cut.get('policy')=='n20-lamp-underside-v1'
    registered=dense_chapter_view(cut)
    enclosed=_enclosed_parts(cut)
    if not profile:
        require(not registered,'registered dense HUD profile missing')
        require(not any(f.get('hudFit') for f in m['frames']),'unrequested native HUD fit')
        return None,[]
    require((hold or registered) and not plan.get('visibilityClose') and m.get('publicReleaseEligible') is False,
            'dense HUD fit is limited to capture-hold or registered chapter proofs')
    if registered:
        planned_steps={r['sourceStep'] for r in plan['frames']}
        require(planned_steps==set(range(cut['start'],cut['end']+1)),
                'registered dense HUD must cover complete chapter')
    w,h=m['width'],m['height'];require((w,h)==(1280,720),'dense fit extent')
    storage=profile.get('rawStorage');require(storage in (None,'reuse-held-native-v1'),'unknown dense raw evidence storage')
    first=m['frames'][0]
    origin_path=(first.get('detailWideFile') or (first.get('hudFit') or {}).get('rawFile')) if storage else 'hud-fit-origin.png'
    expected_profile={'policy':'dense-native-hud-fit-v1','sourceFrame':0,'sourceFile':origin_path,
        'sourceSha256':first['nativeCaptureSha256'],'alphaCoverage':profile.get('alphaCoverage'),
        'threshold':.95,'contextTransform':DENSE_HUD_CONTEXT,'railRegion':DENSE_HUD_RAIL}
    if registered and cut['policy'] in ('n19-window-rail-v1','n19-rug-plant-stool-v1','n19-checkout-v1','n19-checkout-v2'):
        expected_profile['coverageRegion']=DENSE_HUD_RAIL
    if storage:
        expected_profile['rawStorage']=storage
        require(origin_path in ('native-wide/000001.png','hud-fit-raw/000001.png','native-hold/000001.png'),'dense origin is not first actual key')
    require(profile==expected_profile,'dense fit profile mismatch')
    origin=render/profile['sourceFile'];_raw_evidence(origin,profile['sourceSha256'],w,h,decode=False)
    with Image.open(origin) as im:
        alpha=np.asarray(im.getchannel('A'))
        left,top,right,bottom=expected_profile.get('coverageRegion',(24,80,1256,666))
        coverage=float((alpha[top:bottom,left:right]>0).mean())
    require(coverage>=.95 and abs(coverage-profile['alphaCoverage'])<1e-12,'dense chapter trigger not bound to actual native opacity')
    x,y,cw,ch=(DENSE_HUD_CONTEXT[k] for k in ('left','top','width','height'))
    rail=DENSE_HUD_RAIL; paths=[origin];keys=set();raws=set();layouts=set()
    last=None;cached=None;ctx_rgb=ctx_alpha=comp_rgb=0.;representative=ordinary_visible=repeat_count=detail_visible=0;steps=set();shown=set()
    held_worst=0.;held_covered=held_visible=aliases=alias_bytes=0
    for i,(r,f) in enumerate(zip(plan['frames'],m['frames'],strict=True)):
        st=f['step'];step=data['steps'][st-1]
        native_dims=(registered and not lamp) or chapter_view_step(cut,st)
        if registered and r['representative']:
            if st in enclosed:require(f['screenAnchor'] is None,'enclosed step has a locator')
            else:require(f.get('screenAnchor') is not None,'dense representative locator missing')
        if r['representative']:steps.add(st)
        q=f.get('detailFullFrame')
        if q:
            require(not f.get('hudFit'),'full-frame detail must not use dense fitting')
            c=next(c for c in m['detailCaptures'] if c['step']==st)
            fitted='teachingFit' in q
            rel=q['teachingFit']['layoutWideFile'] if fitted else c['file'] if q['phase']=='close' else f['detailWideFile']
            # Independent full-frame detail verification validates the whole
            # teaching fit and its strict card evidence. Dense summary uses
            # the actual displayed fit instead of the original unscaled PNG.
            with Image.open(render/rel) as raw,Image.open(render/f['file']) as comp:
                visible=verify_dimension_popup({**f,'hudFit':True} if fitted else f,step,raw,comp,chapter_view=native_dims or fitted,lamp=lamp)
                # Only explicitly registered full-frame steps may leave the
                # unscaled endpoints and close shot clear. The independent
                # detail proof checks every fitted frame.
                unscaled=(not fitted and cut.get('policy') in ('n19-dense-teaching-v1','n19-checkout-v1')
                          and st in cut.get('fullframeTeachingSteps',()) and q.get('phase') in ('wide','close'))
                if registered and r['representative'] and not unscaled:
                    require(visible,'dense representative dimension popup missing')
                if visible:detail_visible+=1;shown.add(st)
            # Full-frame detail is reserved for genuine close observation; the
            # independent popup verifier checks any safe card actually shown.
            continue
        tr=f.get('detailTransition')
        if tr:
            require(not f.get('hudFit'),'detail must use one shared transform, not double fitting')
            with Image.open(render/tr['layoutWideFile']) as fit,Image.open(render/f['file']) as comp:
                visible=verify_dimension_popup(f,step,fit,comp,chapter_view=native_dims,lamp=lamp)
                if visible:detail_visible+=1;shown.add(st)
                if registered and r['representative']:
                    require(visible,'dense representative dimension popup missing')
            continue
        q=f.get('hudFit');require(isinstance(q,dict),'dense chapter wide frame missing fit')
        key=hold['rows'][i]['nativeCapturePlanFrame'] if hold else i
        canonical_hold=m['frames'][key].get('rawHoldFile') if storage else None
        if canonical_hold:require(canonical_hold==f'native-hold/{key+1:06d}.png','dense raw alias is not matching true key')
        rawfile=canonical_hold or f'hud-fit-raw/{key+1:06d}.png';layoutfile=f'hud-fit-layout/{key+1:06d}.png'
        require(q.get('key')==key and q.get('rawFile')==rawfile and q.get('layoutFile')==layoutfile
                and q.get('contextTransform')==DENSE_HUD_CONTEXT and q.get('railRegion')==rail
                and q.get('rawSha256')==f['nativeCaptureSha256'],'dense fit raw key/affine mismatch')
        a=f['screenAnchor'];display=q.get('displayAnchor')
        require((a is None and display is None) or (a is not None and display is not None and
                _same(display,_affine([a[0]*w,a[1]*h],x,y,cw/w,ch/h),1e-6)),'dense display anchor differs from raw ray')
        rect=q.get('displayTargetRect')
        if rect is not None:
            projected=_project_box(step_world_bounds(*source_geometry,step),f['effectiveCamera'] if hold else f['actualCamera'],w,h)
            require(_same(rect,_affine(projected,x,y,cw/w,ch/h),1.0),'dense display target differs from actual camera')
        if key!=last:
            rawpath=render/rawfile;fitpath=render/layoutfile
            _raw_evidence(rawpath,q['rawSha256'],w,h,decode=False);_raw_evidence(fitpath,q['layoutSha256'],w,h,decode=False)
            with Image.open(rawpath) as raw,Image.open(fitpath) as fit:
                actual=np.asarray(fit,dtype=np.int16);alpha=actual[:,:,3]
                require(not any(np.any(a) for a in (alpha[:y,:],alpha[y+ch:,:],alpha[y:y+ch,:x],alpha[y:y+ch,x+cw:])),
                        'dense layout has geometry outside full-source destination')
                expected=np.asarray(raw.resize((cw,ch),Image.Resampling.LANCZOS),dtype=np.int16)
                center=actual[y:y+ch,x:x+cw]
                ae=float(np.abs(center[:,:,3]-expected[:,:,3]).mean());mask=(center[:,:,3]>=250)&(expected[:,:,3]>=250)
                require(mask.any(),'dense layout has no opaque source context')
                rgb=float(np.abs(center[:,:,:3]-expected[:,:,:3])[mask].mean())
                require(ae<=5 and rgb<=5,'dense layout differs from entire original source resize')
                ctx_alpha=max(ae,ctx_alpha);ctx_rgb=max(rgb,ctx_rgb);cached=fit.copy()
            keys.add(key);layouts.add(fitpath);last=key
            if canonical_hold:aliases+=1;alias_bytes+=rawpath.stat().st_size
            else:raws.add(rawpath)
            base=np.asarray(cached,dtype=np.int16)[170:h-66:4,::4]
            mask=base[:,:,3]>=250;require(mask.sum()>=100,'dense composite missing opaque context')
            # Retain one raw/fit pair per true source state, and every held key,
            # not the entire intermediate image directory in the proof artifact.
            if (not hold or hold['rows'][i]['disposition']=='native-capture') and (i==0 or m['frames'][i-1]['step']!=st or
                    (hold and any(z['nativeCapturePlanFrame']==key and z['disposition']=='hold' for z in hold['rows']))):
                paths.extend((rawpath,fitpath))
        else:
            require(q['layoutSha256']==m['frames'][key]['hudFit']['layoutSha256'],'held dense fit hash differs from actual key')
        with Image.open(render/f['file']) as comp:
            actual=np.asarray(comp.convert('RGBA'),dtype=np.int16)[170:h-66:4,::4]
            delta=float(np.abs(base[:,:,:3]-actual[:,:,:3])[mask].mean())
            require(delta<=5,'dense composite loses true fitted native context')
            comp_rgb=max(comp_rgb,delta)
            visible=verify_dimension_popup(f,step,cached,comp,chapter_view=native_dims,lamp=lamp)
            # Same exact independent pixel/card comparison previously repeated
            # by _verify_held_composites; aggregate it here without reopening PNGs.
            if hold and hold['rows'][i]['disposition']=='hold':
                held_covered+=1;held_worst=max(held_worst,delta);held_visible+=int(visible)
            if r['representative']:
                representative+=1
                require(visible,'dense representative dimension popup missing')
                card=next(a for a in f['hud']['popups'] if a['kind']=='dimensions')
                l,t,rr,b=card['rect'];require(rail[0]<=l<rr<=rail[2] and rail[1]<=t<b<=rail[3],'dimension not in fixed rail')
                ordinary_visible+=1;shown.add(st)
            else:
                repeat_count+=1;require(not visible,'repeated growth must not duplicate dimension lesson')
    full_steps={f['step'] for f in m['frames'] if f.get('detailFullFrame')}
    require(shown<=steps and (shown==steps if registered else steps-shown<=full_steps),
            'representative teaching state lacks visible dimensions')
    if hold:require(held_covered==sum(r['disposition']=='hold' for r in hold['rows']),'dense held independent coverage differs')
    require(set((render/'hud-fit-raw').iterdir())==raws and set((render/'hud-fit-layout').iterdir())==layouts,'unexpected or missing fit evidence files')
    return {'policy':profile['policy'],'rawAlphaCoverage':coverage,'contextScale':cw/w,'representativeStates':len(steps),
            'dimensionVisibleStates':len(shown),'ordinaryRepresentativeFrames':representative,'ordinaryVisibleDimensions':ordinary_visible,
            'detailVisibleDimensions':detail_visible,'dimensionVisibleFrames':ordinary_visible+detail_visible,
            'repeatGrowthFrames':repeat_count,'verifiedNativeFits':len(keys),
            'maxContextAlphaMAE':ctx_alpha,'maxContextRGBMAE':ctx_rgb,'maxCompositeRGBMAE':comp_rgb,
            'rawAliasesVerified':aliases,'rawAliasBytes':alias_bytes,
            'heldPixelProof':{'heldCompositesCompared':held_covered,'maxOpaqueContextMeanRGB8Error':held_worst,'visibleDimensionFrames':held_visible}},paths

def _verify_held_composites(hold, manifest, render, data):
    # Check actual full-size composited pixels against the exact key PNG, not
    # only two matching receipt hashes. The existing native popup verifier also
    # checks the real safe area and rendered dimension glyphs when displayed.
    from PIL import Image
    import numpy as np
    from arachne_anchor_probe import verify_dimension_popup
    w,h=manifest['width'],manifest['height'];cache=None;last=None
    worst=0.;covered=0;dim_visible=0
    for r,f in zip(hold['rows'],manifest['frames'],strict=True):
        if r['disposition']!='hold':continue
        key=r['nativeCapturePlanFrame']
        if key!=last:
            with Image.open(render/(f['hudFit']['layoutFile'] if manifest.get('nativeHudFit') else f['rawHoldFile'])) as im:cache=im.copy()
            base=np.asarray(cache,dtype=np.int16)[170:h-66:4,::4]
            mask=base[:,:,3]>=250;require(mask.sum()>=100,'insufficient opaque native context for hold pixel proof')
            last=key
        with Image.open(render/f['file']) as comp:
            actual=np.asarray(comp.convert('RGBA'),dtype=np.int16)[170:h-66:4,::4]
            delta=float(np.abs(base[:,:,:3]-actual[:,:,:3])[mask].mean())
            require(delta<=5,'held composite does not retain key native model pixels')
            worst=max(worst,delta);covered+=1
            dim_visible+=verify_dimension_popup(f,data['steps'][f['step']-1],cache,comp)
    return {'heldCompositesCompared':covered,'maxOpaqueContextMeanRGB8Error':worst,'visibleDimensionFrames':dim_visible}


def _verify_render_timing(manifest,n,hold,dense):
    """Accounting only. Time buckets are measurements, not causal speedup
    evidence. In particular host wait includes IPC and the host callback."""
    host=manifest.get('hostTiming')
    timing=manifest.get('provenance',{}).get('native',{}).get('phaseTiming')
    if host is not None:
        require(isinstance(host,dict) and all(type(v) in (int,float) and math.isfinite(v) and v>=0 for v in host.values()),
                'invalid host timing counter')
        require(host.get('frameCallbacks')==n and host.get('compositeWrites')==n,'host output timing count differs')
        require(host.get('headerRasters')==1 and host.get('backgroundHits',-1)+host.get('backgroundRasters',-1)==n,
                'fixed header/background cache accounting differs')
        if dense:
            require(host.get('rawAliases')==dense['rawAliasesVerified'] and host.get('rawAliasBytes')==dense['rawAliasBytes'],
                    'host raw alias bytes differ from independently verified files')
            require(host.get('occupancyHits')==(hold['heldPlanFrames'] if hold else 0),'dense hold occupancy cache count differs')
    if timing is not None:
        require(timing.get('policy')=='native-directed-phase-timing-v1','unknown native phase timing policy')
        buckets=timing.get('buckets',{})
        for b in buckets.values():
            require(type(b.get('count')) is int and b['count']>0 and all(type(b.get(k)) in (int,float) and math.isfinite(b[k]) and b[k]>=0 for k in ('sumMs','p50Ms','p95Ms'))
                and b['p50Ms']<=b['p95Ms']<=b['sumMs']+1e-6,'invalid native phase timing bucket')
        expected=hold['plannedNativeCaptures'] if hold else n
        require(buckets.get('wideCaptureSyncMs',{}).get('count')==expected and buckets.get('hostWaitMs',{}).get('count')==n,
                'native real capture or host wait count differs')
        require(buckets.get('detailCaptureSyncMs',{}).get('count',0)==buckets.get('restoreCaptureSyncMs',{}).get('count',0)==len(manifest.get('detailCaptures',[])),
                'native auxiliary capture count differs')
        measured=timing.get('interactiveMeasuredWaits')
        require(type(measured) is int and 0<=measured<=n,'invalid interactive observation count')
        for v in (timing.get('interactiveFramesTotal'),timing.get('interactiveFramesDuringHostWait')):
            require(v is None or type(v) is int and v>=0,'invalid interactive draw count')
        if timing.get('interactiveFramesTotal') is not None and timing.get('interactiveFramesDuringHostWait') is not None:
            require(timing['interactiveFramesDuringHostWait']<=timing['interactiveFramesTotal'],'interactive draws exceed entire measured loop')

def _representative_hud_receipts(rows,frames):
    """Coverage of rendered HUD receipts, deliberately not a claim that
    every ordinary frame was independently OCR/pixel verified."""
    states={r['sourceStep'] for r in rows if r['representative']};visible_steps=set()
    representative_frames=visible_frames=suppressed_frames=missing_frames=0
    for r,f in zip(rows,frames,strict=True):
        if not r['representative']:continue
        representative_frames+=1
        dims=[p for p in f.get('hud',{}).get('popups',[]) if p.get('kind')=='dimensions']
        if any(p.get('rect') is not None for p in dims):
            visible_frames+=1;visible_steps.add(r['sourceStep'])
        elif dims:suppressed_frames+=1
        else:missing_frames+=1
    return {'representativeSteps':len(states),'dimensionVisibleSteps':len(visible_steps),
            'dimensionCompletelyAbsentSteps':sorted(states-visible_steps),
            'representativeFrames':representative_frames,'dimensionVisibleFrames':visible_frames,
            'dimensionSuppressedFrames':suppressed_frames,'dimensionMissingReceiptFrames':missing_frames,
            'scope':'rendered HUD receipt coverage only; independent pixel verification is separately reported for each verified path'}


def verify(input_dir,render,out,require_transition=False,require_hud_backdrop=False,baseline_manifest=None,require_visibility_close=False,require_safe_callout=False,v8_dir=None,allow_capture_hold=False):
    data,proof,total,digests=source(input_dir);plan=json.loads((input_dir/'camera-plan.json').read_text(encoding='utf-8'))
    span=_is_span(plan);source_geometry=None;prefix_triangles=None
    start,end,count=_planned_range(plan,data,digests)
    require(not require_visibility_close or bool(_reveal_steps(plan)),'required native visibility-close proof missing')
    if _bound_geometry(plan):
        glb=(input_dir/'model.glb').read_bytes()
        source_geometry=verified_document(glb,proof)
        verify_teaching_plan(data,plan,glb=glb,proof=proof)
        prefix_triangles=_prefix_triangles(source_geometry[0],data['steps'],end)
    else:
        verify_teaching_plan(data,plan)
    m=json.loads((render/'frame-manifest.json').read_text(encoding='utf-8'));rows=plan['frames'];n=len(rows)
    require(m['schema']=='arachne-directed-preview-v1' and m['status']=='passed' and m['renderer']=='arachne-native-v8' and m['complete'] is False,'not a passed directed preview')
    require(m['source']==digests and m['totalParts']==len(data['steps']) and m['totalSteps']==total,'source mismatch')
    if m.get('hudBackdrop')==STATIC_SCRIM:
        editorial=m.get('staticHeader',{}).get('header',{})
        themes={'n19':'室内设计 / RAINY BOOKSHOP','n20':'室内设计 / MIDNIGHT HOROLOGY','n21':'室内设计 / GLASSHOUSE'}
        require(editorial.get('title')==str(data['title']).split(' · ')[0]
                and editorial.get('credit')=='DOT · Arachne 原生建模'
                and editorial.get('theme')==themes.get(data.get('scene'),'原生空间设计'),
                'static header is not fixed whole-course identity')

    require(m['cameraPlanSHA256']==sha(input_dir/'camera-plan.json') and m['cameraPlanStepsSHA256']==digests['stepsSha256'],'plan/source mismatch')
    prov=m['provenance'];require(prov['runtimeVersion']=='0.4.0' and prov['v8Commit']=='853a9a6f6cd2e38b01aee0f79e3d8037efdcc359','runtime pins mismatch')
    require(prov['projectOpen']['opened'] is True,'native open missing')
    factor=24//plan['fps'];enc=n*factor
    timing=from_camera_plan((input_dir/'steps.json').read_bytes(),plan)
    require(timing['encodedFrameCount']==enc and timing['sourceStart']==start and timing['sourceEnd']==end and not timing['complete'] and len(timing['steps'])==count,'derived step timing differs')
    require(m['range']=={'start':start,'end':end} and m['renderedSteps']==m['renderedDistinctStates']==count and m['frameCount']==len(m['frames'])==n,'state coverage mismatch')
    if span:require(m.get('prebuiltContextCount')==start-1,'manifest prebuilt native context count mismatch')
    require(m['encodedFrameCount']==enc and abs(m['durationSeconds']-n/plan['fps'])<1e-8,'timing mismatch')
    semantic=plan.get('semanticPolicy') in SEMANTIC_POLICIES
    require(m.get('semanticPolicy')==plan.get('semanticPolicy'),'semantic policy manifest differs from verified plan')
    anchor_policy=plan.get('anchorPolicy');exact=anchor_policy==EXACT_PIXEL_POLICY
    require(anchor_policy in (None,EXACT_PIXEL_POLICY) and m.get('anchorPolicy')==anchor_policy
            and ('anchorPolicy' in m)==('anchorPolicy' in plan),'anchor policy manifest differs from verified plan')
    require(not exact or ((span and semantic or plan.get('layoutPrefix')=='verified-first-chapter-layout-v1') and source_geometry is not None and not plan.get('visibilityClose')),
            'exact anchors require a source-bound semantic span or proven layout prefix')
    if semantic:
        # The independently re-derived plan is the only allowed scope. A chapter
        # with no eligible detail must not fabricate one, and one with eligible
        # detail may not discard it to bypass native-camera evidence.
        require(m.get('detailSteps',[])==_linked_detail_steps(plan),'semantic automatic detail scope differs')
    interval_fields=semantic or 'captureFps' in m or any('startFrame' in f or 'endFrame' in f for f in m['frames'])
    if interval_fields:
        require(m.get('captureFps')==plan['fps'],'capture FPS differs from verified plan')
    w,h=m['width'],m['height'];require(w*9==h*16,'aspect mismatch')
    hold,hold_paths=_verify_capture_sampling((input_dir/'camera-plan.json').read_bytes(),plan,m,render,allow_capture_hold)
    cut=plan.get('chapterView');cut_paths=[];cut_targets=[];enclosed_targets=[]
    ordinary_targets=[];ordinary_checked=set()
    opaque_nodes=_opaque_stage_nodes(data,*source_geometry,digests['glbSha256']) if exact else frozenset()
    if exact:verify_glass_provenance(data,m,start)
    if cut or exact:
        cut_geo=_reveal_geometry(*source_geometry,data['steps'],end if exact else cut['end'],opaque_nodes=opaque_nodes)
    if cut:
        checked=set();cut_steps=set();cut_captures=0
        enclosed=_enclosed_parts(cut);enclosures={};enclosed_frames=0
    anchors=0;anchored_steps=set();representative_steps={r["sourceStep"] for r in rows if r["representative"]};states=set();actual_cameras=[]
    for i,(r,f) in enumerate(zip(rows,m['frames'],strict=True)):
        st=r['sourceStep'];require(start<=st<=end,'source frame outside claimed rendered span');s=data['steps'][st-1];file=render/'frames'/f'{i+1:06d}.png'
        require(r['frame']==f['outputFrame']==i and f['file']==f'frames/{i+1:06d}.png',f'frame identity at output frame {i}')
        if interval_fields:
            require(type(f.get('startFrame')) is int and type(f.get('endFrame')) is int
                    and (f['startFrame'],f['endFrame'])==(i*factor,(i+1)*factor),
                    'native capture encoded interval differs from verified plan')
        require(f['step']==f['visible']==st and f['node']==s['node'] and f['name']==s['name'] and not f['glassApplied'] and f['hasHistoricalKeys'] is False,f'native source identity mismatch at output frame {i}')
        if exact:verify_glass_frame(data,f)
        _verify_readable_part_alias(f,s)
        _verify_narrow_part(f,s)
        if _bound_geometry(plan):require(f['mainTriangles']==prefix_triangles[st],'native visible prefix triangle count mismatch')
        require(file.is_file() and sha(file)==f['sha256'],f'capture digest mismatch at output frame {i}')
        raw=file.read_bytes()[:24];require(raw[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',raw[16:24])==(w,h),f'PNG dimensions at output frame {i}')
        key=hold['rows'][i]['nativeCapturePlanFrame'] if hold else i
        a=f['effectiveCamera'] if hold else f['actualCamera'];c=rows[key]['camera']
        if not hold or f['captureKind']=='native-capture':actual_cameras.append(a)
        for k in ('eye','target','up'):
            require(len(a[k])==len(c[k])==3 and all(math.isfinite(x) and abs(x-y)<1e-6 for x,y in zip(a[k],c[k])),'actual native camera readback differs')
        require(a['projection']==c['projection'] and abs(a['fov']-c['fov'])<1e-6,'projection differs')
        if a['projection']=='orthographic':require(abs(a['orthoHeight']-c['orthoHeight'])<1e-6,'ortho height differs')
        if cut and st in enclosed and r['representative']:
            enclosures[st]=_verify_enclosure(cut_geo,cut,a,f)
            enclosed_frames+=1
            if cut==CLOCK_CASE_VIEW:enclosed_targets.append((i,None))
        if chapter_view_step(cut,st) and r['representative']:
            pixel=_chapter_pixel_hit(cut_geo,a,f['screenAnchor'],st,w,h,checked)
            cut_targets.append((i,pixel))
            cut_steps.add(st)
            if not hold or f['captureKind']=='native-capture':cut_captures+=1
            if exact:require(f.get('anchorMethod')=='chapter-view-pixel-first-hit-v1','registered anchor method differs')
        elif exact and f['screenAnchor'] is not None:
            require(r['representative'] and not(cut and st in enclosed) and f.get('anchorMethod')=='exact-pixel-first-hit-v1',
                    'invalid ordinary exact anchor method or scope')
            pixel=_chapter_pixel_hit(cut_geo,a,f['screenAnchor'],st,w,h,ordinary_checked)
            ordinary_targets.append((i,pixel))
        elif exact:
            require(f.get('anchorMethod') is None,'anchor method without a claimed anchor')
        if f['screenAnchor'] is not None:
            require(r['representative'] and all(math.isfinite(v) and 0<=v<=1 for v in f['screenAnchor']),'unverified or invalid anchor')
            if not hold or f['captureKind']=='native-capture':anchors+=1
            anchored_steps.add(st)
        states.add(st)
    require(states==set(range(start,end+1)),'missing source state')
    require(exact or anchors>0,'no representative ray-verified anchors')
    if cut:
        require(set(enclosures)==set(enclosed),'missing enclosed representative proof')
        require(cut_steps and (exact or anchored_steps==representative_steps-set(enclosed)),'chapter view representative anchor regression')
    if cut or exact:
        targets=sorted(cut_targets+enclosed_targets+ordinary_targets)
        if exact:
            wanted={i for i,_ in targets}
            require(all(('chapterNativeFile' in f)==(i in wanted) for i,f in enumerate(m['frames'])),
                    'exact anchor native raster scope differs from asserted locators')
        cut_paths=_verify_chapter_rasters(render,m,data,targets,hold_paths,ordinary_indices={i for i,_ in ordinary_targets})
    dense_report,dense_paths=_verify_dense_native_hud(plan,m,render,data,source_geometry,hold)
    held_pixels=dense_report.pop('heldPixelProof') if dense_report else _verify_held_composites(hold,m,render,data) if hold else None
    _verify_render_timing(m,n,hold,dense_report)
    transition_required=(require_transition or span) and (not semantic or bool(_linked_detail_steps(plan)))
    detail_report,detail_paths,detail_indices=_verify_details(data,plan,m,render,transition_required,source_geometry,require_hud_backdrop,v8_dir,opaque_nodes=opaque_nodes)
    if detail_report:
        if span:
            require(set(detail_report['requestedSteps'])<=anchored_steps,'requested native detail missing wide ray anchor')
        else:
            require(anchored_steps==representative_steps,'representative anchor regression')
    reveal_report,reveal_paths,reveal_indices=_verify_visibility_reveal(data,plan,m,render,source_geometry,prefix_triangles,require_safe_callout)
    if baseline_manifest is not None:
        require(not hold,'original-camera baseline comparison cannot accept hold approximation')
        require(reveal_report is not None,'baseline comparison requires visibility reveal')
        baseline=json.loads(baseline_manifest.read_text(encoding='utf-8'))
        reveal_report['baselineComparison']=compare_v6_baseline(baseline,m,reveal_report['steps'])
    require(len({tuple(x['eye']) for x in actual_cameras})>1,'static camera')
    video=render/'lesson.mp4';require(sha(video)==m['video']['sha256'] and video.stat().st_size==m['video']['bytes'],'video digest')
    video_probe(video,enc,w,h)
    # Reuse the full verifier's exact lossy-thumbnail principle, but compare
    # every encoded preview frame to its corresponding native capture.
    thumb_w,thumb_h=96,54
    actual=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i',str(video),'-vf',f'scale={thumb_w}:{thumb_h}:flags=area','-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgb24','-'])
    ref=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-framerate',str(plan['fps']),'-start_number','1','-i',str(render/'frames/%06d.png'),'-frames:v',str(n),'-vf',f'scale={thumb_w}:{thumb_h}:flags=area','-f','rawvideo','-pix_fmt','rgb24','-'])
    k=thumb_w*thumb_h*3;require(len(ref)==n*k and len(actual)==enc*k,'sample count')
    worst,encoded_index=max((sum(abs(a-b) for a,b in zip(actual[i*k:(i+1)*k],ref[(i//factor)*k:(i//factor+1)*k]))/k,i) for i in range(enc))
    require(worst<=6,f'encoded/capture thumbnail parity {worst:.3f} at output frame {encoded_index//factor}')
    out.mkdir(parents=True,exist_ok=False)
    keep=[0,n-1]+[next(i for i,r in enumerate(rows) if r['sourceStep']==st) for st in _group_representatives(plan)]
    if detail_report:
        keep+=(detail_report.get('editorialTransition') or {}).get('sampleFrameIndices',[])
        keep+=(detail_report.get('fullFrameObservation') or {}).get('sampleFrameIndices',[])
        # Export representative inset frames and independently checked native capture evidence.
        keep+=list(dict.fromkeys(next(i for i in detail_indices if m['frames'][i]['step']==st) for st in detail_report['shownSteps']))
        for path in detail_paths:
            dest=out/path.relative_to(render);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest)
    keep+=reveal_indices
    for path in dict.fromkeys([*reveal_paths,*hold_paths,*dense_paths,*cut_paths]):
        dest=out/path.relative_to(render);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest)
    header_paths=[render/f for f in ('static-header.svg','static-header.png','static-header-mask.png')] if m.get('hudBackdrop')==STATIC_SCRIM else []
    if detail_report and detail_report.get('hudBackdrop',{}).get('emptyNativeHeaderProof'):
        for f in m['frames']:
            rel=(f.get('detailTransition') or f.get('detailFullFrame') or {}).get('headerBackgroundFile')
            if rel:
                require(rel==f"header-background/{f['outputFrame']+1:06d}.png",'unexpected source header background path')
                src=render/rel;dest=out/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dest)
    for path in [video,render/'frame-manifest.json',input_dir/'camera-plan.json',input_dir/'proof.json',*header_paths]:
        shutil.copyfile(path,out/path.name)
    (out/'samples').mkdir()
    for i in sorted(set(keep)):shutil.copyfile(render/'frames'/f'{i+1:06d}.png',out/'samples'/f'{i+1:06d}.png')
    report={'schema':'arachne-directed-preview-proof-v1','status':'passed','publicReleaseEligible':False,'source':digests,'sourceSteps':count,'nativeCaptures':n,'encodedFrames':enc,'captureFPS':plan['fps'],'fps':24,'durationSeconds':n/plan['fps'],'actualCameraReadbacks':n,'verifiedAnchorFrames':anchors,'uniqueAnchoredSteps':len(anchored_steps),'representativeSteps':sorted(representative_steps),'missingRepresentativeSteps':sorted(representative_steps-anchored_steps),'maxThumbnailMeanRGB8Error':worst,'threshold':6,'runtimeSourceCommit':prov['runtimeSourceCommit'],'renderSeconds':m['renderSeconds'],'encodeSeconds':m['encodeSeconds'],'video':m['video']}
    report['representativeHudReceipts']=_representative_hud_receipts(rows,m['frames'])
    if hold:
        report.update(schema='arachne-directed-hold-preview-proof-v1',nativeCaptures=hold['plannedNativeCaptures'],
                      actualCameraReadbacks=hold['plannedNativeCaptures'],logicalFrames=n,heldFrames=hold['heldPlanFrames'],
                      captureSampling=m['captureSampling'],heldPixelProof=held_pixels)
    if span:report.update(sourceRange={'start':start,'end':end},prebuiltContextCount=start-1,
                         detailBoundsBasis='verified original GLB decoded POSITION world vertex extrema')
    report['stepTimingProjection']={'intervalCount':len(timing['steps']),'firstFrame':timing['steps'][0]['startFrame'],'lastEndFrame':timing['steps'][-1]['endFrame'],'complete':False,'source':'camera-plan.json'}
    if dense_report:report['nativeHudFit']=dense_report
    if m.get('hostTiming') is not None:report['hostTiming']=m['hostTiming']
    if prov.get('native',{}).get('phaseTiming') is not None:report['nativePhaseTiming']=prov['native']['phaseTiming']
    if detail_report:report['nativeDetail']=detail_report
    if reveal_report:report['visibilityReveal']=reveal_report
    if cut:
        report['chapterView']={**cut,'nativeAnchorFrames':cut_captures,'independentRayQueries':len(checked),
                               'distinctNativeRasters':len({m['frames'][i]['nativeCaptureSha256'] for i,_ in cut_targets+enclosed_targets}),'opaqueAnchorFrames':len(cut_targets),
                               'dimensionVisibleFrames':(dense_report['dimensionVisibleFrames'] if cut in (CHECKOUT_V1,CHECKOUT_VIEW)
                                                         else len(cut_targets)+enclosed_frames),
                               'pixelFirstHitSteps':sorted(cut_steps)}
        if enclosures:
            report['chapterView']['enclosedDimensionFrames']=enclosed_frames
            if 'enclosed' in cut:report['chapterView']['enclosureProof']=enclosures[cut['enclosed']['step']]
            else:report['chapterView']['enclosureProofs']=list(enclosures.values())
    if exact:
        exact_targets=ordinary_targets+cut_targets
        report['exactAnchorProof']={'policy':anchor_policy,'canonicalPreviewManifestSha256':preview_manifest_digest(m),'logicalFrames':len(exact_targets),'actualCaptureFrames':anchors,
            'independentRayQueries':len(ordinary_checked)+(len(checked) if cut else 0),
            'distinctNativeRasters':len({m['frames'][i]['nativeCaptureSha256'] for i,_ in exact_targets}),
            'pixelFirstHitSteps':sorted(anchored_steps),'missingRepresentativeSteps':sorted(representative_steps-anchored_steps),
            'exactDetailCaptures':len(m.get('detailCaptures',[]))}
    (out/'preview-proof.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(out).as_posix()}\n' for p in sorted(out.rglob('*')) if p.is_file() and p.name!='SHA256SUMS'))
    print(json.dumps(report,ensure_ascii=True))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('input','render','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--require-transition',action='store_true')
    p.add_argument('--require-hud-backdrop',action='store_true')
    p.add_argument('--baseline-manifest',type=Path)
    p.add_argument('--require-visibility-close',action='store_true')
    p.add_argument('--require-safe-callout',action='store_true')
    p.add_argument('--v8-dir',type=Path,help='pinned external V8 source for independent transparent-header pixel proof')
    p.add_argument('--allow-capture-hold',action='store_true',help='verify an explicit capture-hold proof; never accepts it as a release shard')
    a=p.parse_args();verify(a.input,a.render,a.out,a.require_transition,a.require_hud_backdrop,a.baseline_manifest,a.require_visibility_close,a.require_safe_callout,a.v8_dir,a.allow_capture_hold)

