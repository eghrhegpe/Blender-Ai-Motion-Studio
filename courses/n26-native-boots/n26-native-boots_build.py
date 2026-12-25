#!/usr/bin/env python3
"""N26 COCOA LACE · original Arachne-native unbound footwear.

All final geometry is created in an empty native modeling project via the
official mesh command. A straight native loft seeds editable ring topology;
the sculpting stage reshapes the native logical vertices, without importing
any externally created mesh or assembling a final GLB.

Coordinates: glTF Y-up metres; toe -Z. Both shoes use a neutral symmetrical
stylized last (translated pair, not an anatomical fitted left/right pair).
"""
from __future__ import annotations
import argparse, inspect, json, math, subprocess, time
from pathlib import Path
from native_studio import Studio, dump, unpack, mesh_info

# Local matte color swatches; PBR remains the native material defaults.
PALETTE={
    'leather':('Cocoa smooth leather','#654637'),
    'heel':('Dark outsole charcoal','#302B2B'),
    'mid':('Deep espresso edge','#44302D'),
    'welt':('Warm ivory welt','#C5A986'),
    'trim':('Burnished coffee leather','#412D2C'),
    'brass':('Muted antique brass eyelets','#C7A565'),
    'lace':('Cream waxed cord','#F1DABD'),
    'rose':('Dusty rose ribbon accent','#A15158'),
}
BASE_X=-.088
SEGS=40

class BootStudio(Studio):
    def op(self,label,request):
        # The stack captures actual executing source lines, including loop and
        # helper call sites. No labels or line numbers are invented post hoc.
        frames=inspect.stack(context=0)
        sources=[{'file':Path(f.filename).name,'line':f.lineno,'function':f.function}
                 for f in frames[1:] if Path(f.filename).name=='create_boots.py']
        r=super().op(label,request)
        row=self.steps[-1]
        row['sourceFile']=sources[0]['file']
        row['sourceLine']=sources[0]['line']
        row['sourceCallStack']=sources
        dump(self.out/'progress.json',{'status':'running','initialFile':'checkpoints/000.glb',
             'initialSha256':__import__('hashlib').sha256(self.checkpoint_initial.read_bytes()).hexdigest(),'steps':self.steps})
        return r

# (height, horizontal halfwidth, axial centre, forward radius, rear radius,
# plan-foot contour coefficient, front vertical droop). For ankle rings the
# coefficient tends to 0: ellipse without the wider metatarsal/rounded toe.
# Each ring is an authored sizing parameter, not a baked external mesh.
UPPER=[
 (0.027,.050,-.022,.123,.114,1,.000),
 (.041,.053,-.022,.126,.116,1,.002),
 (.060,.052,-.022,.122,.114,1,.004),
 (.080,.049,-.015,.109,.106,1,.006),
 (.102,.046,.005,.088,.087,.7,.010),
 (.126,.044,.029,.064,.064,.3,.009),
 (.149,.044,.039,.055,.054,.0,.005),
 (.171,.046,.040,.056,.056,.0,.001),
 (.185,.047,.040,.057,.057,.0,.000),
 (.188,.047,.040,.057,.057,.0,.000),
 # genuine turned rim into a cavity; the inner sweep reverses vertical travel
 # and ends at the closed insole bed. No blanket top cap obstructs the opening.
 (.188,.041,.040,.051,.051,.0,.000),
 (.181,.040,.040,.050,.050,.0,.000),
 (.150,.038,.039,.049,.048,.0,.005),
 (.126,.038,.029,.057,.057,.3,.009),
 (.103,.040,.005,.080,.080,.7,.010),
 (.081,.043,-.015,.101,.099,1,.006),
 (.061,.046,-.022,.114,.107,1,.004),
 (.038,.044,-.022,.114,.106,1,.000),
]

def profile(r,theta,base_x=BASE_X):
    y,rx,zc,fwd,rear,foot,droop=r
    c=math.cos(theta); s=math.sin(theta)
    # broad metatarsal, narrower instep and round toe, gradually blend to
    # ordinary elliptic ankle section. All formulas evaluate native rings.
    bulge=1+foot*(.14*s-.16*math.exp(-((s+.23)/.27)**2))
    x=base_x+rx*c*bulge
    z=zc-(fwd if s>=0 else rear)*s
    return (x,y-droop*max(s,0),z)

def native_rows(s,node):
    f=s.cp/f'{len(s.steps):03}.glb'
    return json.loads(subprocess.check_output([str(s.node),str(Path(__file__).with_name('native_rows.mjs')),
           str(s.c),str(f),str(node)],env=s.env,text=True))

class Boots:
    def __init__(self,s):
        self.s=s;self.parts=[];self.by_node={};self.eyes=[]
    def node_count(self):
        return len(unpack(self.s.current)[0].get('nodes',[]))
    def record(self,name,node,kind,mat,**extra):
        d,_=unpack(self.s.current); info=mesh_info(self.s.current,node)
        row={'label':name,'node':node,'shape':kind,'material':mat,'bounds':info[2],**extra}
        self.parts.append(row);self.by_node[node]=row;self.s.parts[name]=node
        dump(self.s.out/'design-parts.json',self.parts);return node
    def color(self,name,node,mat):
        if mat is not None:
            label,color=PALETTE[mat]
            mode='new' if label not in self.s.materials else 'existing'
            request={'type':'assignMaterial','node':node,'nodes':[node],'mode':mode,'name':label}
            if mode=='new':request['color']=color
            self.s.op('材质 · '+name,request); self.s.materials.add(label)
    def rings(self,name,rings,mat,segments=SEGS,cap=True,curve=False):
        # Seed by the intended scale / average profile. Straight vertical
        # native path gives one ring per section, avoiding an inflection flip
        # at the turned-over upper lining. Every subsequent vertex mutation is
        # an actual native vertexPatch of native row identifiers.
        node=self.node_count()
        if curve:
            sections=[[0,0,10*i,1000*r[1],1000*(r[3]+r[4])/2] for i,r in enumerate(rings)]
        else:
            sections=[[0,0,10*i,50,50] for i in range(len(rings))]
        self.s.op('截面放样 · '+name,{'type':'loft','sections':sections,'segments':segments,'count':1,
                     'cap':cap,'twist':0,'position':[BASE_X,0,0]})
        assert self.node_count()==node+1
        rows=native_rows(self.s,node); pts=rows['selected']
        assert len(pts)==len(rings)*segments, (name,len(pts),len(rings)*segments)
        moves=[]; used=set()
        for idx,p in pts:
            i=round(p[1]/.010)
            assert abs(p[1]-.010*i)<1e-5 and 0<=i<len(rings),(p,i)
            # Native template (x rounded centre, z=-sin(theta) radii).
            a,b=(sections[i][3]/1000,sections[i][4]/1000)
            theta=math.atan2(-p[2]/b,(p[0]-BASE_X)/a)
            j=round(theta/(2*math.pi)*segments)%segments
            assert (i,j) not in used;(used.add((i,j)))
            q=profile(rings[i],2*math.pi*j/segments)
            moves.append([idx,[round(x,9) for x in q]])
        dump(self.s.auth/f'native-logical-rows-{len(self.s.steps)+1:03}.json',rows)
        self.s.op('逐环塑形 · '+name,{'type':'vertexPatch','node':node,'primitive':0,'moves':moves})
        self.color(name,node,mat)
        return self.record(name,node,'loft sculpted profile',mat,profile=rings,cap=cap,segments=segments)
    def tube(self,name,points,radius,mat,segments=10,count=3,elliptic=None):
        node=self.node_count()
        sections=[]
        for i,p in enumerate(points):
            rr=elliptic[i] if elliptic else (radius,radius)
            sections.append([p[0]*1000,-p[2]*1000,p[1]*1000,rr[0]*1000,rr[1]*1000])
        self.s.op('曲线放样 · '+name,{'type':'loft','sections':sections,'segments':segments,'count':count,
                       'cap':True,'twist':0,'position':[0,0,0]})
        assert self.node_count()==node+1
        self.color(name,node,mat)
        return self.record(name,node,'native swept loft',mat,sections=sections,segments=segments,count=count)
    def cuff(self,name):
        p=(BASE_X,.1785,.040); node=self.node_count()
        self.s.op('新增圆环 · '+name,{'type':'addPrimitive','shape':'torus','position':[p[0],-p[2],p[1]],'scale':.06,'segments':40})
        rows=native_rows(self.s,node); pts,_,b,_=mesh_info(self.s.current,node)
        mid=[(lo+hi)/2 for lo,hi in b]; span=[hi-lo for lo,hi in b]
        rho=[math.hypot(q[0]-mid[0],q[2]-mid[2]) for q in pts]
        major=(max(rho)+min(rho))/2; tube=(max(rho)-min(rho))/2
        moves=[]
        for idx,q in rows['selected']:
            x,y,z=(q[k]-mid[k] for k in range(3)); rr=math.hypot(x,z)
            t=(rr-major)/tube
            q=(x/rr*(.0465+.0028*t),y/span[1]*.020,z/rr*(.0570+.0028*t))
            moves.append([idx,[round(v,9) for v in q]])
        dump(self.s.auth/f'native-logical-rows-{len(self.s.steps)+1:03}.json',rows)
        self.s.op('压圆鞋口的闭合软边 · '+name,{'type':'vertexPatch','node':node,'primitive':0,'moves':moves})
        self.color(name,node,'trim')
        return self.record(name,node,'closed padded torus trim','trim',center=list(p))
    def eye(self,name,p):
        # Torus's original axis +Y. Patch to face -Z, slightly up: eyelet
        # is surface-mounted decoration, not a claimed perforation through leather.
        node=self.node_count()
        self.s.op('新增圆环 · '+name,{'type':'addPrimitive','shape':'torus','position':[p[0],-p[2],p[1]],'scale':.009,'segments':24})
        rows=native_rows(self.s,node); pts,_,b,_=mesh_info(self.s.current,node)
        mid=[(lo+hi)/2 for lo,hi in b]; span=[hi-lo for lo,hi in b]
        rho=[math.hypot(q[0]-mid[0],q[2]-mid[2]) for q in pts]
        major=(max(rho)+min(rho))/2; tube=(max(rho)-min(rho))/2
        moves=[]
        for idx,q in rows['selected']:
            x,y,z=(q[k]-mid[k] for k in range(3)); rr=math.hypot(x,z)
            nr=.0048+(rr-major)*.00135/tube
            a=x*nr/rr;c=z*nr/rr; h=y/span[1]*.0027
            # basis u=(1,0,0), v=(0,.94,.34), n=(0,.34,-.94);
            # preserve orientation by mapping original +Z to +v.
            moves.append([idx,[round(a,9),round(c*.94+h*.34,9),round(c*.34-h*.94,9)]])
        dump(self.s.auth/f'native-logical-rows-{len(self.s.steps)+1:03}.json',rows)
        self.s.op('设定孔径、线径和朝向 · '+name,{'type':'vertexPatch','node':node,'primitive':0,'moves':moves})
        self.color(name,node,'brass')
        return self.record(name,node,'surface torus eyelet','brass',center=list(p))
    def duplicate(self,name,src,p):
        before=self.node_count(); a=self.by_node[src]; old=a['center']
        delta=[p[i]-old[i] for i in range(3)]
        self.s.op('复制眼扣定位 · '+name,{'type':'duplicateObjects','node':src,'nodes':[src],
                         'offset':[delta[0],-delta[2],delta[1]]})
        assert self.node_count()==before+1
        return self.record(name,before,'copied eyelet',a['material'],center=list(p),sourceNode=src)

    def duplicate_pair(self):
        before=self.node_count()
        src=list(range(before)); assert before==len(self.parts)
        self.s.op('整靴批量复制 · 对称中性鞋楦成双',{'type':'duplicateObjects','node':src[0],'nodes':src,'offset':[.176,0,0]})
        assert self.node_count()==before*2
        d,_=unpack(self.s.current)
        # Native duplicate operation retains exact geometry/appearance and
        # transforms. The result is independently paired by mesh/node order;
        # geometric identity is checked in qa_boots.py.
        for i in range(before):
            k=before+i; old=self.by_node[i]
            self.record('第二靴 · '+old['label'],k,'duplicated native component',
                        old['material'],sourceNode=i)

# Sole profiles: outsole, support pads, ivory welt and insole. No generic cube
# toe and no ornamental material pretending to be a hollow feature.
def sole_ring(y,rx=.056,zc=-.022,fr=.132,re=.120,foot=1):
    return (y,rx,zc,fr,re,foot,0)

def make(s):
    a=Boots(s)
    # Keep the original primary native white as a genuine inside sock liner;
    # other native colors are assigned to discrete meshes.
    a.rings('浅色鞋垫',[
          sole_ring(.038,.041,-.022,.106,.099),
          sole_ring(.040,.041,-.022,.106,.099)],None,32)
    # Ground-level forefoot and heel lug pads separated along the arch.
    a.rings('前掌橡胶外底',[
          sole_ring(.001,.048,-.063,.084,.074,.55),
          sole_ring(.003,.054,-.063,.087,.078,.55),
          sole_ring(.012,.055,-.063,.087,.078,.55)],'heel',32)
    a.rings('独立厚跟防滑底',[
          sole_ring(.001,.039,.056,.044,.041,.0),
          sole_ring(.004,.042,.056,.046,.044,.0),
          sole_ring(.014,.043,.056,.047,.046,.0)],'heel',32)
    # Full-foot load bearer joins both tread pads into a chunky boot profile.
    a.rings('连续深色支撑底',[
          sole_ring(.011,.053),sole_ring(.014,.057),sole_ring(.022,.057),
          sole_ring(.025,.054)],'mid')
    a.rings('浅色撞色沿条',[
          sole_ring(.024,.054),sole_ring(.025,.056),sole_ring(.029,.055),
          sole_ring(.030,.052)],'welt')
    a.rings('立体鞋面与真实内腔',UPPER,'leather',SEGS,True)
    # Thin contrasting padded cuff shell; top remains open. A dark rim is
    # actual exterior geometry, ending above the lighter leather.
    a.cuff('鞋口卷边压条')
    # Surface-mounted eyelets follow four height sections of the actual boot.
    # p obtained directly from authored upper profile at 0.33*halfwidth;
    # y/z move along the curved vamp rather than fixed front plane.
    def on_surface(i,side):
        theta=math.acos(.38*side)
        p=profile(UPPER[i],theta)
        return (p[0]+side*.001,p[1]+.0015,p[2]-.0032)
    eyes=[]
    # Use medium-height rows plus a lower row for the layered front lacing.
    for ri in [4,5,6,7]:
        eyes.append(tuple(on_surface(ri,side) for side in [-1,1]))
    first=a.eye('左列底部黄铜眼扣',eyes[0][0])
    for j,pair in enumerate(eyes):
        for k,p in enumerate(pair):
            if j==0 and k==0:continue
            a.duplicate('黄铜眼扣 %s-%s'%(j+1,k+1),first,p)
    # Two sculpted leather facing strips beneath the hardware. Sweep a
    # flattened cross section following the actual eyelet guide.
    for side in [0,1]:
        points=[(p[side][0],p[side][1],p[side][2]+.0018) for p in eyes]
        points=[(points[0][0],points[0][1]-.012,points[0][2]-.012)]+points+[(points[-1][0],points[-1][1]+.010,points[-1][2]+.001)]
        a.tube('鞋眼压皮 · '+str(side+1),points,.0015,'trim',segments=12,count=3,
                    elliptic=[(.009,.0020)]*len(points))
    # Each continuous lace crosses the tongue area and rises through four
    # actual eyelet positions. Midpoints are lifted ahead of the exterior
    # vamp, and alternate fore/aft depth over the crossing.
    for strand in [0,1]:
        pts=[]
        for j,pair in enumerate(eyes):
            k=(j+strand)%2;p=pair[k]
            p=(p[0],p[1]+.0008,p[2]-.0005)
            if pts:
                last=pts[-1]
                pts.append((BASE_X,(last[1]+p[1])/2,(last[2]+p[2])/2-.009-(.003 if strand else 0)))
            pts.append(p)
        a.tube('穿绕交叉鞋带 · '+str(strand+1),pts,.0017,'lace',12,3)
    # Upper bow loops/tails as restrained dusty red textile accent, actual
    # swept lofts rather than a flat icon. Clear bow silhouette without giant
    # ornament obscuring useful lace demonstration.
    cy=.174; cz=-.024
    for side in [-1,1]:
        points=[(BASE_X,cy,cz),
          (BASE_X+side*.013,cy+.007,cz-.003),
          (BASE_X+side*.033,cy+.009,cz-.009),
          (BASE_X+side*.027,cy+.001,cz-.013),
          (BASE_X+side*.012,cy-.001,cz-.008),
          (BASE_X+side*.003,cy-.002,cz-.003)]
        a.tube('系带蝴蝶结 · '+('左环' if side<0 else '右环'),points,.0022,'rose',12,3)
    for k,p in enumerate(eyes[-1]):
        a.tube('打结前的鞋带端 · '+str(k+1),
               [p,((BASE_X+p[0])/2,.175,-.023),(BASE_X,.174,-.025)],.0017,'lace',10,2)
    a.tube('蝴蝶结中心扣',[(BASE_X-.004,.174,-.028),(BASE_X+.004,.174,-.028)],.0035,'rose',12,2)
    # Heel pull tab, curved from exterior quarter over top. Tiny contrasting
    # stripe, not a large buckle or visual distraction.
    a.tube('后跟提环',[(BASE_X,.162,.094),(BASE_X,.183,.099),(BASE_X,.198,.095),
        (BASE_X,.198,.087),(BASE_X,.183,.085)],.0018,'trim',12,4,
        elliptic=[(.006,.002)]*5)
    # Reuse exact native finished shoe geometry as an editable second shoe.
    a.duplicate_pair()
    dump(s.out/'design.json',{'title':'N26 COCOA LACE 可可短靴','coordinates':'Y up / toe -Z / m',
       'palette':PALETTE,'upperProfile':UPPER,'parts':a.parts,'eyelets':eyes,
       'designLimits':['Native profile loft sculpting and actual closed-shell shoe hollow, no external imports.',
          'Each shoe has a centered symmetrical stylized last, pair translated, not fitted left/right anatomical mirror.',
          'Decorative surface eyelets and cord, no claimed perforation or independently wearable fit.',
          'Unbound footwear asset; no rigging, body collision or skinning claims.',
          'Native RGB materials/default PBR; no leather scans or physics.']})
    s.finish()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--runtime',type=Path,required=True)
    args=p.parse_args(); s=BootStudio(args.out.resolve(),args.runtime.resolve())
    try: make(s)
    finally: s.stop()
