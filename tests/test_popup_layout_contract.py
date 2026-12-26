#!/usr/bin/env python3
"""Independent V8 popup presentation audit (SVG text/geometry + raw PNG pixels).
Not evidence of GUI execution: caller supplies already-verified receipt and model
projection; the visual audit only verifies what the renderer actually displays.
"""
import argparse,json,math,re,unittest
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
from PIL import Image

def need(c,m):
    if not c:raise ValueError(m)

def inside(rect,guard,pad=0):
    return all((rect[0]>=guard[0]+pad,rect[1]>=guard[1]+pad,rect[2]<=guard[2]-pad,rect[3]<=guard[3]-pad))

def separated(a,b,pad=0):
    return a[2]+pad<=b[0] or b[2]+pad<=a[0] or a[3]+pad<=b[1] or b[3]+pad<=a[1]

def parse_svg(svg):
    """Independent absolute-coordinate extraction; reject unsupported transforms."""
    root=ET.fromstring(svg);all_nodes=[]
    def visit(node,dx,dy):
        tr=node.get('transform')
        if tr:
            m=re.fullmatch(r'translate\(\s*([-+0-9.eE]+)(?:[ ,]+([-+0-9.eE]+))?\s*\)',tr)
            need(m,'unsupported popup transform: '+tr)
            dx+=float(m[1]);dy+=float(m[2] or 0)
        tag=node.tag.split('}')[-1]
        if tag=='defs':return
        if tag=='text':
            x=float(node.get('x',0))+dx;y=float(node.get('y',0))+dy
            all_nodes.append((tag,''.join(node.itertext()),[x,y],float(node.get('font-size',0)),node))
        elif tag=='rect':
            x=float(node.get('x',0))+dx;y=float(node.get('y',0))+dy
            all_nodes.append((tag,node.get('fill',''),[x,y,x+float(node.get('width',0)),y+float(node.get('height',0))],0,node))
        elif tag=='circle':
            all_nodes.append((tag,node.get('fill',''),[float(node.get('cx',0))+dx,float(node.get('cy',0))+dy],float(node.get('r',0)),node))
        elif tag=='path':
            all_nodes.append((tag,node.get('d',''),[dx,dy],float(node.get('stroke-width','0')),node))
        for ch in node:visit(ch,dx,dy)
    visit(root,0,0)
    return all_nodes

def audit_popup(svg,expect,raw=None,composite=None):
    nodes=parse_svg(svg)
    texts=[n for n in nodes if n[0]=='text'];rects=[n for n in nodes if n[0]=='rect']
    header=expect['headerRect'];safe=expect['safeRect'];keys=expect.get('keys',[]);dim=expect.get('dimensions')
    labels=expect['headerTexts'];mode=expect['level'];key_rect=expect.get('keyRect');dim_rect=expect.get('dimensionRect')
    # Header has no teaching payload. Credit/theme may be anchored elsewhere;
    # use an explicit list so raw metadata cannot leak into text rows.
    actual_header=[n[1] for n in texts if inside([*n[2],*n[2]],header)]
    need(sorted(actual_header)==sorted(labels),'header text content differs')
    need(mode in ('gui-tested','equivalent-derived','procedural'),'unknown credibility level')
    need((mode=='gui-tested' and expect.get('verifiedReceipt')) or mode!='gui-tested','unbound GUI-tested label')
    if mode=='procedural':need(not keys and key_rect is None,'procedural operation cannot claim keycaps')
    if keys:
        need(key_rect is not None and inside(key_rect,safe),'key popup outside safe viewport')
        found=[]
        for k in keys:
            matches=[n for n in texts if n[1]==k];need(len(matches)==1,'key missing or duplicated: '+k)
            n=matches[0];need(n[3]>=14 and inside([*n[2],*n[2]],key_rect) and not inside([*n[2],*n[2]],header),'key text outside readable popup')
            found.append(n)
        need(all(found[i][2][0]<found[i+1][2][0] for i in range(len(found)-1)),'key order changed')
    else:need(key_rect is None,'empty key popup')
    if dim is not None:
        need(dim_rect is not None and inside(dim_rect,safe),'dimension popup outside safe viewport')
        matches=[n for n in texts if n[1]==dim]
        need(len(matches)==1,'dimension missing or duplicated')
        n=matches[0];need(n[3]>=10 and inside([*n[2],*n[2]],dim_rect) and not inside([*n[2],*n[2]],header),'dimension outside readable popup')
    else:need(dim_rect is None,'empty dimensions popup')
    guarded=expect.get('modelRect')
    for rect in (key_rect,dim_rect):
        if rect is None:continue
        need(separated(rect,header,8),'popup overlaps header')
        if guarded:need(separated(rect,guarded,12),'popup covers model target')
        # Real V8 card/backplate extent, not simply claim in sidecar.
        backings=[n for n in rects if n[1] not in ('none','') and inside(n[2],rect)]
        if rect==key_rect:
            # Existing V8 composition uses a 30px scope card followed by
            # 38px individual keycaps, not one large backing rectangle.
            need(backings and all(any(inside([*point[2],*point[2]],r[2]) for r in backings) for point in found),'keycap backing missing')
            ext=[min(n[2][0] for n in backings),min(n[2][1] for n in backings),max(n[2][2] for n in backings),max(n[2][3] for n in backings)]
            need(all(abs(a-b)<=2 for a,b in zip(ext,rect)),'key popup backing extent differs')
        else:need(any(all(abs(a-b)<=2 for a,b in zip(n[2],rect)) for n in backings),'popup backing rectangle absent')
    if key_rect and dim_rect:need(separated(key_rect,dim_rect,8),'popups overlap')
    # V8's active native-callout glyph must not be fabricated for a floating
    # GUI/dimension card. Other decorations such as chapter icons remain.
    anchor=expect.get('anchor')
    glyphs=[n for n in nodes if n[0]=='circle' and n[3]==3 and n[4].get('stroke')=='#15232c']
    if anchor is None:
        leaders=[n for n in nodes if n[0]=='path' and n[3]==1 and n[4].get('opacity')=='.9' and re.fullmatch(r'M[-+\d.]+ [-+\d.]+L[-+\d.]+ [-+\d.]+',n[1])]
        need(not glyphs and not leaders,'fabricated model anchor or leader')
    else:
        need(len(glyphs)==1 and math.dist(anchor,glyphs[0][2])<=1,'native anchor mismatch')
        lines=[]
        for n in nodes:
            if n[0]!='path' or n[3]!=1:continue
            m=re.fullmatch(r'M([-+\d.]+) ([-+\d.]+)L([-+\d.]+) ([-+\d.]+)',n[1])
            if m:
                a,b,c,d=(float(x) for x in m.groups());dx,dy=n[2]
                if math.dist([a+dx,b+dy],anchor)<=1:lines.append([c+dx,d+dy])
        if expect.get('anchorOnly'):need(not lines,'anchor-only evidence unexpectedly draws a leader')
        else:need(bool(lines) and any(inside([*q,*q],dim_rect or key_rect) for q in lines),'anchor leader does not reach popup')
    if raw is not None and composite is not None:
        A=np.array(Image.open(raw).convert('RGB')).astype(np.int16);B=np.array(Image.open(composite).convert('RGB')).astype(np.int16)
        need(A.shape==B.shape,'raw/composite canvas mismatch')
        if guarded:
            x,y,r,b=map(int,guarded)
            need(np.abs(A[y:b,x:r]-B[y:b,x:r]).mean()<=2,'model covered by popup composition')
        for rect in (key_rect,dim_rect):
            if rect is None:continue
            x,y,r,b=map(int,rect);diff=np.abs(A[y:b,x:r]-B[y:b,x:r])
            need((diff.max(axis=2)>20).sum()>=max(30,(r-x)*(b-y)*.05),'popup not actually painted')
    return {'actualHeaderTexts':actual_header,'keys':keys,'dimensions':dim,'modelRect':guarded,'hasAnchor':anchor is not None}

def fixture():
    svg='<svg xmlns="http://www.w3.org/2000/svg"><text x="20" y="25" font-size="22">作品</text><text x="20" y="50" font-size="18">操作</text><text x="20" y="75" font-size="14">已实测</text><g transform="translate(40 100)"><rect x="0" y="0" width="200" height="50" fill="#0e242e"/><text x="20" y="30" font-size="19">S</text><text x="65" y="30" font-size="19">0.25</text><text x="130" y="30" font-size="19">Enter</text></g></svg>'
    e={'headerRect':[0,0,350,90],'safeRect':[0,0,1280,720],'headerTexts':['作品','操作','已实测'],'level':'gui-tested','verifiedReceipt':True,'keys':['S','0.25','Enter'],'keyRect':[40,100,240,150],'modelRect':[500,200,900,500],'anchor':None}
    return svg,e
class PopupAudit(unittest.TestCase):
    def test_key_popup_and_negatives(self):
        svg,e=fixture();self.assertEqual(audit_popup(svg,e)['keys'],['S','0.25','Enter'])
        for v in [svg.replace('translate(40 100)','translate(500 200)'),svg.replace('</svg>','<text x="20" y="20" font-size="19">0.25</text></svg>'),svg.replace('<text x="65" y="30" font-size="19">0.25</text>',''),svg.replace('font-size="19">Enter','font-size="7">Enter'),svg.replace('</svg>','<circle cx="500" cy="200" r="3" stroke="#15232c"/></svg>')]:
            with self.assertRaises(ValueError):audit_popup(v,e)
        with self.assertRaisesRegex(ValueError,'unbound'):audit_popup(svg,{**e,'verifiedReceipt':False})
        with self.assertRaisesRegex(ValueError,'procedural'):audit_popup(svg,{**e,'level':'procedural'})
    def test_dimension_once_and_not_header(self):
        svg,e=fixture();svg=svg.replace('</g></svg>','</g><g transform="translate(40 280)"><rect x="0" y="0" width="250" height="50" fill="#0e242e"/><text x="20" y="30" font-size="14">尺寸 1×2×3 m</text></g></svg>')
        e={**e,'dimensions':'尺寸 1×2×3 m','dimensionRect':[40,280,290,330]}
        audit_popup(svg,e)
        for mutation in [svg.replace('</svg>','<text x="50" y="65" font-size="14">尺寸 1×2×3 m</text></svg>'),svg.replace('translate(40 280)','translate(500 280)'),svg.replace('font-size="14">尺寸','font-size="7">尺寸')]:
            with self.assertRaises(ValueError):audit_popup(mutation,e)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--svg',type=Path);p.add_argument('--expected',type=Path);p.add_argument('--raw',type=Path);p.add_argument('--composite',type=Path);a=p.parse_args()
    import sys
    result=unittest.main(argv=[sys.argv[0]],exit=False)
    if not result.result.wasSuccessful():sys.exit(1)
    if a.svg or a.expected:
        if not a.svg or not a.expected:p.error('both --svg and --expected required')
        print(json.dumps(audit_popup(a.svg.read_text(),json.loads(a.expected.read_bytes()),a.raw,a.composite),ensure_ascii=False))
