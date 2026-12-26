#!/usr/bin/env python3
"""World vertex AABBs from the SHA-bound Arachne registration GLB.

The original archive derivation verifies root-node identity and native TRS.
This module reads actual FLOAT/VEC3 POSITION bytes, not source dimensions,
GLB max/min guesses, or transformed local-box corners. Its precise world
vertex extrema match Three.js Box3.expandByObject(mesh, true).
"""
import hashlib
import math
import struct
from arachne_full import parse_glb,index_nodes,require

def _vector(value,n):
    require(isinstance(value,list) and len(value)==n and all(
        type(x) in (int,float) and math.isfinite(x) for x in value),'invalid GLB finite vector')
    return value

def verified_document(glb,proof):
    require(isinstance(glb,bytes) and hashlib.sha256(glb).hexdigest()==proof.get('glbSha256')
            and proof.get('allOriginalNodeMappingsVerified') is True,
            'GLB bytes do not match verified original mapping')
    doc,binary=parse_glb(glb)
    index_nodes(doc)
    _binary_payload(doc,binary)
    return doc,binary

def _binary_payload(doc,binary):
    require(len(binary)>=8,'missing GLB BIN chunk')
    length,kind=struct.unpack_from('<II',binary)
    require(kind==0x004E4942 and length==len(binary)-8 and length%4==0,'invalid GLB BIN chunk extent')
    buffers=doc.get('buffers',[])
    require(len(buffers)==1 and not buffers[0].get('uri'),'external/multiple GLB buffers unsupported')
    n=buffers[0]['byteLength']
    require(type(n) is int and 0<n<=length and length-n<=3,'GLB buffer length mismatch')
    return memoryview(binary)[8:8+n]

def _position_rows(doc,payload,index):
    accessors=doc['accessors'];views=doc['bufferViews']
    require(type(index) is int and 0<=index<len(accessors),'invalid POSITION index')
    a=accessors[index]
    require(a.get('componentType')==5126 and a.get('type')=='VEC3'
            and not a.get('normalized') and 'sparse' not in a,'unsupported POSITION encoding')
    vi=a.get('bufferView')
    require(type(vi) is int and 0<=vi<len(views),'missing POSITION bufferView')
    v=views[vi]
    count=a.get('count');vs=v.get('byteOffset',0);size=v.get('byteLength');ofs=a.get('byteOffset',0);stride=v.get('byteStride',12)
    require(v.get('buffer')==0 and all(type(k) is int for k in (count,vs,size,ofs,stride))
            and count>0 and vs>=0 and size>0 and ofs>=0 and 12<=stride<=252 and stride%4==0
            and (vs+ofs)%4==0 and vs+size<=len(payload)
            and ofs+(count-1)*stride+12<=size,'POSITION accessor exceeds bound GLB buffer')
    rows=[struct.unpack_from('<3f',payload,vs+ofs+i*stride) for i in range(count)]
    require(all(math.isfinite(x) for row in rows for x in row),'non-finite POSITION data')
    for key,fn in (('min',min),('max',max)):
        if key in a:
            declared=_vector(a[key],3)
            actual=[fn(row[i] for row in rows) for i in range(3)]
            require(all(abs(x-y)<=1e-7*max(1,abs(y)) for x,y in zip(actual,declared)),
                    'POSITION metadata disagrees with actual bytes')
    return rows

def node_world_bounds(doc,binary,node_index):
    nodes=doc['nodes'];meshes=doc['meshes']
    require(type(node_index) is int and 0<=node_index<len(nodes),'invalid GLB node index')
    n=nodes[node_index];roots=doc['scenes'][doc.get('scene',0)]['nodes']
    require(node_index in roots and not n.get('children') and 'matrix' not in n
            and not any(k in n for k in ('skin','weights')),'unsupported GLB node hierarchy/animation')
    mid=n.get('mesh')
    require(type(mid) is int and 0<=mid<len(meshes),'missing GLB node mesh')
    mesh=meshes[mid]
    require(not mesh.get('weights') and bool(mesh.get('primitives')),'unsupported/empty GLB mesh')
    t=_vector(n.get('translation',[0,0,0]),3)
    q=_vector(n.get('rotation',[0,0,0,1]),4)
    scale=_vector(n.get('scale',[1,1,1]),3)
    require(abs(sum(x*x for x in q)-1)<=1e-6 and all(x!=0 for x in scale),'invalid GLB native TRS')
    x,y,z,w=q
    r=((1-2*y*y-2*z*z,2*x*y-2*z*w,2*x*z+2*y*w),
       (2*x*y+2*z*w,1-2*x*x-2*z*z,2*y*z-2*x*w),
       (2*x*z-2*y*w,2*y*z+2*x*w,1-2*x*x-2*y*y))
    linear=[[r[i][j]*scale[j] for j in range(3)] for i in range(3)]
    payload=_binary_payload(doc,binary)
    low=[math.inf]*3;high=[-math.inf]*3
    for p in mesh['primitives']:
        require(p.get('mode',4)==4 and not p.get('targets'),'unsupported GLB primitive mode/morph')
        for row in _position_rows(doc,payload,p['attributes']['POSITION']):
            for i in range(3):
                v=t[i]+sum(linear[i][j]*row[j] for j in range(3))
                low[i]=min(low[i],v);high[i]=max(high[i],v)
    require(all(math.isfinite(v) for v in low+high),'empty world vertex bounds')
    return [low,high]

def step_world_bounds(doc,binary,step):
    """Rejoin exact verified source step to its named node and native mesh."""
    idx=step['node'];require(type(idx) is int and 0<=idx<len(doc['nodes']),'invalid source step node')
    n=doc['nodes'][idx];p=step['params'];name=step['name']
    require(n.get('name')==name==p.get('name'),'GLB node differs from verified source name')
    source=n.get('extras',{}).get('arachnePart',{})
    require(bool(source) and source.get('id')==hashlib.sha256(name.encode()).hexdigest()
            and all(source.get(k)==p.get(k) for k in ('shape','size','bevel','radius'))
            and n.get('translation')==p.get('position'),'GLB node source geometry metadata mismatch')
    teaching=step.get('teaching',{}).get('geometry')
    if teaching is not None:
        require(teaching.get('mesh')==n.get('mesh') and teaching.get('sourcePart')==source,
                'GLB node differs from archived teaching geometry')
    return node_world_bounds(doc,binary,idx)
