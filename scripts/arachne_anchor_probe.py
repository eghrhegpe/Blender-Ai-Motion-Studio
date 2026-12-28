"""Independently verify probe scope, camera readback, source prefix, and pixels.
Not a film, not a complete chapter, and never a release artifact.
"""
import argparse,json,math,re
from pathlib import Path
from PIL import Image
from arachne_v8_bundle import source,sha,require,verify_glass_provenance,verify_glass_frame
from arachne_director_plan import chapter_view_step,dense_chapter_view,verify_teaching_plan,EXACT_PIXEL_POLICY
from arachne_glb_bounds import verified_document
from arachne_director_verify import (_camera_check,_prefix_triangles,_planned_range,
                                      _chapter_pixel_hit,_reveal_geometry,_opaque_stage_nodes,_enclosed_parts,_verify_enclosure,
                                      DENSE_HUD_CONTEXT,DENSE_HUD_RAIL)

def _visible_rgb(image,box):
    """Count only the light contributed by the displayed glyphs."""
    patch=image.crop(box).convert('RGBA')
    rgb=Image.new('RGB',patch.size)
    rgb.paste(patch,mask=patch.getchannel('A'))
    return rgb

def _lamp_dimension(f,step,d):
    """Only the unchanged lamp shots may use an explicitly labelled GUI candidate."""
    source=d.get('sourceValue')
    require(isinstance(source,str) and source and isinstance(d.get('value'),str),'missing lamp dimensions')
    compact=d.get('compact')
    require(('compact' in d)==(d.get('layout')=='compact-native-dimension-rail') and
            ('compact' not in d or isinstance(compact,dict)),'lamp dimension layout mismatch')
    if d['value']==source:
        require(not any(k in d for k in ('placementScope','coordinateFrame','values')) and
                (compact is None or compact.get('axisBasis')=='native Y-up'),'lamp native dimensions mislabeled')
        return
    gui=step.get('gui') or {}
    size=step['params']['size']
    expected=[size[0],size[2],size[1]]
    axes=gui.get('dimensionsXYZ_Zup_m')
    match=re.fullmatch(r'候选尺寸 · Z-up XYZ ([^ ]+) / ([^ ]+) / ([^ ]+) m',d['value'])
    require(f.get('guiCandidate') is True and gui.get('status')=='candidate-not-executed' and
            d.get('placementScope')=='尺寸/位置等效推导 · GUI 未实测' and d.get('coordinateFrame')=='Z-up XYZ' and
            (compact is None or (compact.get('axisBasis')=='candidate Z-up' and compact.get('titleLines')==['候选尺寸','Z-up'])),
            'lamp candidate dimensions mislabeled')
    require(match and isinstance(axes,list) and len(axes)==3 and d.get('values')==axes and
            all(type(v) in (int,float) for v in d['values']) and
            all(type(v) in (int,float) and abs(v-y)<=.00000051 and abs(float(x)-v)<=.00000051
                for x,v,y in zip(match.groups(),axes,expected,strict=True)),'lamp candidate axes changed')

def verify_dimension_popup(f,step,im,cm,*,chapter_view=False,lamp=False):
    """Separate visible teaching information from a successful locator ray."""
    dims=[p for p in f.get('hud',{}).get('popups',[]) if p.get('kind')=='dimensions']
    if not dims:return False
    require(len(dims)==1,'duplicate dimensions receipt')
    d=dims[0];rect=d['rect']
    if rect is None:
        require(d['mode']=='suppressed-no-safe-space','invalid missing dimensions mode')
        return False
    w,h=im.size
    require(len(rect)==4 and all(type(v) is int for v in rect),'invalid dimensions rectangle')
    l,t,r,b=rect
    region=f['hud']['nativePopupRegion']['region']
    require(0<=l<r<=w and 0<=t<b<=h,'dimensions outside native frame')
    require(region[0]<=l<r<=region[2] and region[1]<=t<b<=region[3],'dimensions outside measured header region')
    alpha=im.crop((max(0,l-12),max(0,t-12),min(w,r+12),min(h,b+12))).getchannel('A')
    require(alpha.getbbox() is None,'dimension rail overlaps real native alpha')
    if lamp:_lamp_dimension(f,step,d)
    if chapter_view:
        require(d.get('value')==d.get('sourceValue') and bool(d.get('sourceValue')),
                'chapter view display differs from native dimensions')
        require(('compact' in d)==(d.get('layout')=='compact-native-dimension-rail'),
                'chapter view dimension layout mismatch')
    if (lamp or chapter_view or f.get('hudFit')) and d.get('layout')!='compact-native-dimension-rail':
        # The ordinary short card must still contain real source dimensions
        # and actual secondary glyphs, not just a legal empty rectangle.
        match=re.fullmatch(r'尺寸 ([^ ]+) × ([^ ]+) × ([^ ]+) m(?: · 圆角 ([^ ]+) m)?(?: · (轮廓半径|内半径) ([^ ]+) m)?',d['sourceValue'])
        require(match and all(abs(float(x)-y)<=.00005001 for x,y in zip(match.groups()[:3],step['params']['size'],strict=True)),
                'dense card dimensions differ from source')
        require(match.group(5)!='内半径' or step['params'].get('shape')=='ring','inner radius requires source ring')
        for val,key in zip((match.group(4),match.group(6)),('bevel','radius'),strict=True):
            v=step['params'].get(key)
            require((val is None and not (v and v>0)) or (val is not None and v and abs(float(val)-v)<=.00005001),'dense card modifier changed')
        require(b-t>=48,'dense dimension card missing parameter line')
        if chapter_view and d.get('enclosedTitle'):
            # There is no leader on a concealed part. Require visible ink
            # across the name, enclosure note and operation on its top line.
            for i in range(3):
                left=l+9+(r-l-18)*i//3
                right=l+9+(r-l-18)*(i+1)//3
                ink=_visible_rgb(cm,(left,t+5,right,t+24))
                pixels=ink.get_flattened_data() if hasattr(ink,'get_flattened_data') else ink.getdata()
                require(sum(R>=70 and G>=110 and B>=100 for R,G,B in pixels)>=5,
                        'enclosed dimension card lacks visible title glyphs')
        glyphs=_visible_rgb(cm,(l+9,t+27,r-4,b-3))
        # Proof hosts use Pillow 11, while the fast gate uses Pillow 13.
        pixels=glyphs.get_flattened_data() if hasattr(glyphs,'get_flattened_data') else glyphs.getdata()
        require(sum(R>=70 and G>=110 and B>=100 for R,G,B in pixels)>=10,'dense dimension card lacks actual parameter glyphs')
    if d.get('layout')=='compact-native-dimension-rail':
        q=d['compact'];title=q['titleLines'];values=q['valueLines']
        max_chars=q.get('maxCodepoints',7)
        require((r-l,max_chars) in ((122,7),(196,11)) and (max_chars==7 or f.get('hudFit'))
                and b-t==20+21*(len(title)+len(values)) and q['sourceScale']==1 and q['minFontPx']==15
                and q['guardPaddingPx']==12 and all(0<len(row)<=max_chars for row in title+values),'invalid compact dimension rail')
        match=re.fullmatch(r'尺寸 ([^ ]+) × ([^ ]+) × ([^ ]+) m(?: · 圆角 ([^ ]+) m)?(?: · (轮廓半径|内半径) ([^ ]+) m)?',d['sourceValue'])
        require(match and all(abs(float(x)-y)<=.00005001 for x,y in zip(match.groups()[:3],step['params']['size'],strict=True)),
                'dimensions no longer match archived native parameters')
        require(match.group(5)!='内半径' or step['params'].get('shape')=='ring','inner radius requires source ring')
        for val,key in zip((match.group(4),match.group(6)),('bevel','radius'),strict=True):
            v=step['params'].get(key)
            require((val is None and not (v and v>0)) or (val is not None and v and abs(float(val)-v)<=.00005001),'dimension modifier changed')
        if chapter_view:
            require(q.get('axisBasis')=='native Y-up','chapter view requires native dimensions')
        if q.get('axisBasis')=='native Y-up':
            require(values[:4]==['Y-up m',*['XYZ'[i]+x for i,x in enumerate(match.groups()[:3])]],'native axes changed')
            expected=[]
            for label,val in zip(('圆角',match.group(5)),(match.group(4),match.group(6)),strict=True):
                if val is not None: expected.extend([label+val] if len(label+val)<=max_chars else [label,val])
            require(values[4:]==expected,'modifier rows omit source values')
        elif q.get('axisBasis')=='candidate Z-up':
            c=re.fullmatch(r'XYZ ([^ ]+) / ([^ ]+) / ([^ ]+) m',d['value'].removeprefix('候选尺寸 · Z-up '))
            require(c and values==['Z-up m',*['XYZ'[i]+x for i,x in enumerate(c.groups())]] and
                    all(abs(float(x)-y)<=.00000051 for x,y in zip(c.groups(),step['gui']['dimensionsXYZ_Zup_m'],strict=True)),'candidate axes changed')
        else:
            value=d['value'].removeprefix('候选尺寸 · Z-up ') if d.get('placementScope') else d['value']
            require(''.join(values).replace(' ','')==value.replace(' ',''),'wrapped dimensions omit data')
        # A receipt alone is not enough: each card row contains real bright
        # glyph pixels in the actual composite, away from card border/accent.
        rgb=_visible_rgb(cm,(l,t,r,b))
        pixels=rgb.load()
        for i in range(len(title)+len(values)):
            bright=0
            for y in range(5+i*21,min(rgb.height,25+i*21)):
                for x in range(9,rgb.width-4):
                    R,G,B=pixels[x,y]
                    if R>=70 and G>=115 and B>=100:
                        bright+=1
                        if bright>=5:break
                if bright>=5:break
            require(bright>=5,'dimension rail row has no visible rendered glyph')
    return True

def verify_chapter_pixels(f,step,im,cm,pixel,*,layout=None,lamp=False):
    """Check opacity before framing, clearance after framing, and text after composition."""
    require(im.getpixel(pixel)[3]>=250,'chapter view anchor lacks opaque native raster')
    visible=verify_dimension_popup(f,step,im if layout is None else layout,cm,chapter_view=True,lamp=lamp)
    require(visible,'chapter view dimensions missing')
    return visible

def verify_grid_pixel(f,im,geo,checked):
    """An opaque pixel alone may belong to a foreground blocker."""
    require(f['anchorMethod']=='projected-grid-native-first-hit-v1','fallback method missing')
    pixel=_chapter_pixel_hit(geo,f['actualCamera'],f['screenAnchor'],f['step'],*im.size,checked)
    require(im.getpixel(pixel)[3]>0,'fallback anchor not present in native raster')

def verify(input_dir,render,selector):
    data,proof,total,digests=source(input_dir)
    planfile=input_dir/'camera-plan.json'
    plan=json.loads(planfile.read_text(encoding='utf-8'))
    glb=(input_dir/'model.glb').read_bytes()
    doc,binary=verified_document(glb,proof)
    verify_teaching_plan(data,plan,glb=glb,proof=proof)
    start,end,_=_planned_range(plan,data,digests)
    require(re.fullmatch(r'[1-9][0-9]*(,[1-9][0-9]*)*',selector),'invalid probe selector')
    requested=list(map(int,selector.split(',')))
    require(1<=len(requested)<=32 and requested==sorted(set(requested)),'invalid probe scope')
    paths=render/'frame-manifest.json'
    m=json.loads(paths.read_text(encoding='utf-8'))
    require(m['schema']=='arachne-native-anchor-probe-v1' and m['status']=='passed' and
            m['publicReleaseEligible'] is False and m['complete'] is False and m['encodedFrameCount']==0 and
            not (render/'lesson.mp4').exists(),'probe cannot be a movie or public artifact')
    require(m['source']==digests and m['cameraPlanSHA256']==sha(planfile)
            and m['range']=={'start':start,'end':end} and m['totalSteps']==total,'probe source changed')
    require(m['provenance']['runtimeVersion']=='0.4.0' and m['provenance']['projectOpen']['opened'] is True,'runtime open proof')
    require(m.get('anchorPolicy')==plan.get('anchorPolicy') and ('anchorPolicy' in m)==('anchorPolicy' in plan),'probe anchor policy differs from plan')
    exact=plan.get('anchorPolicy')==EXACT_PIXEL_POLICY
    opaque_nodes=_opaque_stage_nodes(data,doc,binary,digests['glbSha256']) if exact else frozenset()
    if exact:verify_glass_provenance(data,m,start)
    w,h=m['width'],m['height'];require(w*9==h*16,'aspect mismatch')
    counts=_prefix_triangles(doc,data['steps'],end)
    cut=plan.get('chapterView')
    geo=None
    checked=set()
    require(len(m['frames'])==m['frameCount']==m['renderedSteps']==m['renderedDistinctStates']==len(requested),'probe coverage mismatch')
    results=[]
    for step,f in zip(requested,m['frames'],strict=True):
        candidates=[r for r in plan['frames'] if r['sourceStep']==step and r['representative'] and r['mode']!='visibility-close']
        require(candidates,'probe nonrepresentative step')
        row=candidates[len(candidates)//2];i=row['frame'];s=data['steps'][step-1];name=f'{i+1:06d}.png'
        require(f['step']==f['visible']==step and f['outputFrame']==i and f['node']==s['node']
                and f['name']==s['name'] and f['mainTriangles']==counts[step] and f['hasHistoricalKeys'] is False,'probe native source mismatch')
        if exact:verify_glass_frame(data,f)
        _camera_check(f['actualCamera'],row['camera'])
        require(f['file']=='frames/'+name and f['probeNativeFile']=='frames/probe-native-'+name,'probe filename mismatch')
        raw=render/f['probeNativeFile'];composite=render/f['file']
        require(sha(raw)==f['nativeCaptureSha256'] and sha(composite)==f['sha256'],'probe pixel hashes mismatch')
        with Image.open(raw) as im,Image.open(composite) as cm:
            require(im.size==cm.size==(w,h) and im.mode=='RGBA','probe native dimensions')
            a=f['screenAnchor'];old=f['legacyAnchor'];method=f['anchorMethod']
            pixel_view=chapter_view_step(cut,step)
            enclosed=step in _enclosed_parts(cut)
            if geo is None and (pixel_view or enclosed or (a is not None and (exact or old is None))):
                geo=_reveal_geometry(doc,binary,data['steps'],end,opaque_nodes=opaque_nodes)
            if enclosed:
                require(old is None and method is None,'false enclosed probe locator')
                _verify_enclosure(geo,cut,f['actualCamera'],f)
            elif pixel_view:
                require(method=='chapter-view-pixel-first-hit-v1','chapter view pixel method missing')
                require(old is None or (isinstance(old,list) and len(old)==2 and
                        all(type(v) in (int,float) and math.isfinite(v) for v in old)),'invalid prior locator sample')
                pixel=_chapter_pixel_hit(geo,f['actualCamera'],a,step,w,h,checked)
            elif exact:
                require(old is None or (isinstance(old,list) and len(old)==2 and all(type(v) in (int,float) and math.isfinite(v) for v in old)),
                        'invalid prior locator sample')
                if a is not None:
                    require(method=='exact-pixel-first-hit-v1','exact pixel method missing')
                    pixel=_chapter_pixel_hit(geo,f['actualCamera'],a,step,w,h,checked)
                    require(im.getpixel(pixel)[3]>=250,'ordinary exact anchor lacks opaque native raster')
                else:require(method is None,'false anchor method')
            elif old is not None:
                require(method=='legacy-first-hit' and isinstance(a,list) and len(a)==2 and isinstance(old,list) and len(old)==2 and all(abs(x-y)<1e-5 for x,y in zip(old,[a[0]*w,a[1]*h])),'existing anchor was changed')
            elif a is not None:
                verify_grid_pixel(f,im,geo,checked)
            else:require(method is None,'false anchor method')
            if dense_chapter_view(cut):
                lamp=cut['policy']=='n20-lamp-underside-v1'
                fit=f.get('hudFit') or {}
                require((a is not None or enclosed) and fit.get('contextTransform')==DENSE_HUD_CONTEXT and fit.get('railRegion')==DENSE_HUD_RAIL,
                        'dense probe framing mismatch')
                x,y,cw,ch=(DENSE_HUD_CONTEXT[k] for k in ('left','top','width','height'))
                require(enclosed or all(abs(u-v)<1e-6 for u,v in zip(fit['displayAnchor'],(x+a[0]*cw,y+a[1]*ch),strict=True)),
                        'dense probe display anchor mismatch')
                layout=Image.new('RGBA',im.size)
                layout.paste(im.resize((cw,ch),Image.Resampling.LANCZOS),(x,y))
                dimension=(verify_chapter_pixels(f,s,im,cm,pixel,layout=layout,lamp=lamp) if pixel_view
                           else verify_dimension_popup(f,s,layout,cm,chapter_view=not lamp,lamp=lamp))
                require(dimension,'dense probe dimensions missing')
            else:
                require(not f.get('hudFit'),'unexpected probe framing')
                dimension=verify_chapter_pixels(f,s,im,cm,pixel) if pixel_view else verify_dimension_popup(f,s,im,cm)
        results.append(dict(step=step,frame=i,legacy=old is not None,new=a is not None,method=method,dimensionVisible=dimension))
    require(m['probeFrames']==[r['frame'] for r in results],'probe plan frame identity changed')
    return dict(schema='arachne-native-anchor-probe-report-v1',publicReleaseEligible=False,steps=requested,
                recovered=sum(not r['legacy'] and r['new'] for r in results),
                unchanged=sum(r['method']=='legacy-first-hit' for r in results),
                **({'pixelRechecked':sum(r['method']=='chapter-view-pixel-first-hit-v1' and r['legacy'] for r in results)} if cut else {}),
                **({'exactPixelAnchors':sum(r['method']=='exact-pixel-first-hit-v1' for r in results)} if exact else {}),
                stillMissing=sum(not r['new'] for r in results),dimensionVisible=sum(r['dimensionVisible'] for r in results),results=results)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--render',type=Path,required=True);p.add_argument('--steps',required=True)
    a=p.parse_args();r=verify(a.input,a.render,a.steps);(a.render/'anchor-probe-report.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))
