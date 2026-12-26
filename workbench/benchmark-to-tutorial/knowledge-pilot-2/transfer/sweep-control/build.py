#!/usr/bin/env python3
"""Native capped loft, then analytical station-frame vertex reassignment."""
import sys,subprocess,math,json,traceback
from pathlib import Path
sys.path.insert(0,"/tmp/sweep-common")
from native_studio import Studio, unpack, dump, mesh_info
ROOT=Path(__file__).resolve().parent
RUNTIME=Path('/tmp/opus-shared/runtime/opt/arachne/resources')
S=[(0,0,0),(0,30,0),(10,60,4),(28,88,10),(50,108,22),(74,120,38),(94,127,58)]
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def add(a,b):return tuple(x+y for x,y in zip(a,b))
def mul(a,k):return tuple(x*k for x in a)
def sub(a,b):return add(a,mul(b,-1))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def unit(a):return mul(a,1/math.sqrt(dot(a,a)))
def transport(u,a,b):
    w=cross(a,b)
    return unit(add(add(u,cross(w,u)),mul(cross(w,cross(w,u)),1/(1+dot(a,b)))))
class NamedStudio(Studio):
    def api(self, method, path, data=None):
        if method=='POST' and path=='/api/projects':
            data={**data,'name':'Copper sweep handle'}
        return super().api(method,path,data)

def paint_export(s):
    # Supplemental physically metallic export, without touching the frozen geometry-only archive.
    r,t=s.call('material','slots','--project',s.pid); dump(s.out/'slots.json',r)
    r,t=s.call('material','fill','--project',s.pid,'--slot','Burnished Copper','--layer','Burnished copper surface','--color','#b87345','--metallic','0.92','--roughness','0.34','--if-revision',s.rev); dump(s.out/'paint-fill-receipt.json',{'result':r,'seconds':t})
    s.rev=r['revision']
    r,t=s.call('project','save','--project',s.pid,'--output',s.out/'copper.arcd'); dump(s.out/'copper-save-receipt.json',{'result':r,'seconds':t})
    r,t=s.call('export','glb','--project',s.pid,'--output',s.out/'copper.glb','--size',512,'--if-revision',s.rev,'--timeout',30);dump(s.out/'copper-export-receipt.json',{'result':r,'seconds':t})

def model(s):
    # Native requests use Blender-style [GLB X,-GLB Z,GLB Y] for loft guide. Vertices use GLB meters.
    s.op('16-sided capped native loft',dict(type='loft',sections=[[0,0,30*i,1.25*(12-i),.8*(12-i)] for i in range(7)],segments=16,count=1,twist=0,position=[0,0,0],cap=True))
    d,_=unpack(s.current)
    node,= [i for i,n in enumerate(d['nodes']) if 'mesh' in n]
    native=json.loads(subprocess.check_output([str(s.node),'/tmp/sweep-common/native_rows.mjs',str(s.c),str(s.cp/'001.glb'),str(node)],env=s.env,text=True))
    assert native['logicalCount']==112,native
    t=[unit(sub(S[min(i+1,6)],S[max(i-1,0)])) for i in range(7)]
    u=[(1.,0.,0.)]
    for i in range(1,7):u.append(transport(u[-1],t[i-1],t[i]))
    # GLB winding for positive angle is T×U; at station 0 this is -Z (same axis as Z).
    v=[cross(ti,ui) for ti,ui in zip(t,u)]
    moves=[]; unique=set()
    for idx,(x,y,z) in native['selected']:
        i=round(y/.03); assert abs(y-.03*i)<1e-7 and 0<=i<=6
        r=12-i; a=math.atan2(-z/(.8*r),x/(1.25*r)); k=round(a*16/math.tau)%16; a=math.tau*k/16
        assert (i,k) not in unique
        unique.add((i,k))
        p=add(S[i],add(mul(u[i],1.25*r*math.cos(a)),mul(v[i],.8*r*math.sin(a))))
        moves.append([idx,mul(p,.001)])
    assert len(unique)==112
    dump(s.out/'station-frames.json',dict(stations_mm=S,tangent=t,major_axis=u,winding_minor_axis=v,logical_rows=native))
    s.op('Transport the seven exact elliptical stations',dict(type='vertexPatch',node=node,primitive=0,moves=moves))
    s.op('Smooth native per-vertex normals',dict(type='weightedNormals',node=node,primitive=0))
    s.mat('handle',node,'Burnished Copper','#b87345')
    s.finish()
if __name__=='__main__':
    s=None
    try:
        s=NamedStudio(ROOT/(sys.argv[1] if len(sys.argv)>1 else 'run1'),RUNTIME);model(s)
        if '--paint' in sys.argv:paint_export(s)
    except Exception:
        traceback.print_exc(); raise
    finally:
        if s:s.stop()
