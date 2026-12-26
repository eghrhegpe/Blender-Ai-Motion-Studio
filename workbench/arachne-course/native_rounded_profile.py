"""Reusable authoring sequence for a true native rounded planar profile.
Coordinates are read from each committed Arachne checkpoint; only official
mesh operations mutate the object. No imported or preassembled mesh.
"""
from pathlib import Path
import math,json,subprocess,sys
HELPER=Path(__file__).resolve().parents[2]/'courses/n31-native-pleated-shorts'
sys.path.insert(0,str(HELPER))
from native_studio import Studio,mesh_info,dump

class NamedNativeStudio(Studio):
    def __init__(self,out,runtime,name):
        self.project_name=name
        super().__init__(out,runtime)
    def api(self,method,path,data=None):
        if method=='POST' and path=='/api/projects':
            data={**data,'name':self.project_name}
        return super().api(method,path,data)
    def logical(self,node=0):
        result=json.loads(subprocess.check_output([str(self.node),str(HELPER/'native_rows.mjs'),str(self.c),str(self.cp/f'{len(self.steps):03}.glb'),str(node)],env=self.env,text=True))
        dump(self.auth/f'rows-{len(self.steps):03}-{node}.json',result)
        return result['selected']

def rounded_plane(s,width,depth,corner_mm,segments,scale,labels):
    """Return native planar profile axis indices; all dimensions in metres except radius."""
    s.op(labels[0],{'type':'addPrimitive','shape':'plane','position':[0,0,0],'scale':scale,'segments':32})
    _,_,bounds,_=mesh_info(s.current,0)
    spans=[hi-lo for lo,hi in bounds];axes=[i for i,x in enumerate(spans) if x>1e-8]
    assert axes==[0,2]
    moves=[]
    for i,q in s.logical():
        r=q[:]
        for k,w in zip(axes,[width,depth]):r[k]=(q[k]-sum(bounds[k])/2)*w/spans[k]
        moves.append([i,r])
    s.op(labels[1],{'type':'vertexPatch','node':0,'primitive':0,'moves':moves})
    for j,target in enumerate([[x*(width/2),0,z*(depth/2)] for x in [-1,1] for z in [-1,1]]):
        i,xyz=min(s.logical(),key=lambda v:math.dist(v[1],target));assert math.dist(xyz,target)<1e-6,(xyz,target)
        s.op(labels[2](j),{'type':'vertexBevel','node':0,'primitive':0,'vertices':[i],'mm':corner_mm,'segments':segments,'roundCorners':True})
    return axes
