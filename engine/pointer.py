"""Project mesh targets with the same camera used for the lesson."""
from bisect import bisect_right
import numpy as np
from PIL import ImageDraw
from film import layout, data, overlay, starts, duration, ease, font
import director
from timeline import S, events, counts, starts12, state

def viewtime(i,f,q):
    op=S[i]['op']
    if op in ('TAB','EXIT','PRE','CLEAR','VERT','EDGE','FACE','LOOP','RING','FLOOP','FADD','DUPE','SEP','CUT'):
        q=1.99*ease(f/min(36,counts[i]-1))
    if S[i]['view']:q=max(q,.4*ease(f/30))
    return starts[i]+duration(op)*q/2

def target(i,f):
    op=S[i]['op']
    _,q=state(i,f)
    rows=data(starts[i]+duration(op)*q/2)[2]
    right,up,eye,zoom,close,origin,vec=layout(viewtime(i,f,q),rows)
    rec=overlay.topo[i];v=rec['target']
    # Click inside the visible part of the face, not on its centre: after the
    # camera turns, a centre that is on an edge or behind geometry would teach
    # the wrong spot.
    if rec.get('triangles') and rec.get('sel') and rec['sel'][2]:
        verts=np.asarray(rec['v'],dtype=float)
        tris=director.scene_triangles(i)
        if tris is None:
            # Outside a build there is no scene cache; the object itself is the
            # best available occluder set.
            tris=verts[np.asarray(rec['triangles'],dtype=int).reshape(-1,3)]
        extent=float(np.linalg.norm(np.ptp(verts[:,:3],axis=0)))
        click=director.safe_point(rec,eye,tris,max(1e-6,1e-5*extent))
        if click is not None:v=click
    return np.array(origin)+vec(*v)

path={}
clicks={}
def point(f,p,kind=''):
    path[f]=np.array(p,dtype=float)
    if kind: clicks[f]=kind

for i,row in enumerate(events):
    op=S[i]['op']
    base=starts12[i]
    a=base+row[0].frame
    b=base+row[-1].frame
    if op in ('CYL','TOR','ADD','CIRC','PLANE'):
        x=110 if op=='TOR' else 279
        point(a,(x+32,281))
        point(base+row[1].frame,(x+153,341))
        point(b-7,(x+312,345))
        point(b,path[b-7],'L')
        point(b+32,(729,526))
    if op in ('VERT','EDGE','FACE','CUT','LOOP','RING','FLOOP','FADD'):
        hit=base+row[1].frame if op=='CUT' else b
        p=target(i,hit-base)
        point(a-5 if op=='CUT' else hit-9,p)
        point(hit,p,'L')
        if op=='CUT':point(b,p,'R')
    if op=='FACE':point(b+35,(574,541))
    if op=='APPLY':
        point(a,(372,294))
        point(b-6,(481,390))
        point(b,path[b-6],'L')
        point(b+30,(739,392))
    if op=='BEVEL':
        point(a,path[max(path)])
        point(base+row[1].frame,(572,328),'wheel')
        point(b+31,(575,568))
    if op=='RAD':
        point(a,(440,344))
        point(base+row[1].frame,(265,700),'L')
        point(b,(265,700))
        point(b+35,(822,353))
    if op=='CRAD':
        point(a,(440,344))
        point(base+row[1].frame,(217,670),'L')
        point(b,(217,670))
        point(b+35,(822,353))
times=sorted(path)

def position(t):
    j=bisect_right(times,t)
    if j==0:return path[times[0]]
    if j==len(times):return path[times[-1]]
    a,b=times[j-1:j+1]
    u=ease(1-(b-t)/min(31,b-a))
    p=path[a]*(1-u)+path[b]*u
    return p+[0,-min(31,np.linalg.norm(path[a]-path[b])*.09)*4*u*(1-u)]

def pointer(im,i,f):
    t=starts12[i]+f
    x,y=position(t)
    d=ImageDraw.Draw(im,'RGBA')
    for age in range(8,0,-1):
        u,v=position(t-age)
        if abs(u-x)+abs(v-y)>12:
            d.ellipse((u-3,v-3,u+3,v+3),fill=(163,239,226,170-age*18))
    for hit,kind in clicks.items():
        age=t-hit
        if not 0<=age<20:continue
        u,v=path[hit]
        c=(128,219,255) if kind=='R' else (255,182,88)
        r=11+23*ease(age/20)
        d.ellipse((u-r,v-r,u+r,v+r),outline=(*c,255-age*11),width=3)
        if kind=='wheel':
            d.rounded_rectangle((u-93,v+35,u+9,v+75),8,fill='#14252c')
            d.text((u-42,v+54),'滚至 '+S[i]['args'][1]+' 段',font=font(18),fill='#ffbf75',anchor='mm')
        else:
            d.rounded_rectangle((u+25,v+18,u+58,v+65),15,fill='#14252c',outline='white',width=2)
            left=u+29 if kind=='L' else u+43
            d.rounded_rectangle((left,v+22,left+11,v+39),5,fill=c)
    badge={'LOOP':'Alt','FLOOP':'Alt','RING':'Ctrl Alt','FADD':'Shift Alt'}.get(S[i]['op'])
    if badge and 12<=f<=events[i][0].frame+4:
        w=50 if len(badge)<=4 else 84
        d.rounded_rectangle((x-w-7,y+18,x-7,y+50),6,fill='#ffb460')
        d.text((x-(w+14)//2,y+34),badge,font=font(18),anchor='mm',fill='#121d23')
    d.polygon([(x,y),(x+3,y+27),(x+9,y+21),(x+16,y+32),(x+22,y+28),(x+15,y+18),(x+24,y+17)],fill='white',outline='#14161b',width=2)
