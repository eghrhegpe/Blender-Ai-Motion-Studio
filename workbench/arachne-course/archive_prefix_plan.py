#!/usr/bin/env python3
"""Experimental flat-root archive-only teaching plan with rigid matrix frames.
Reuse existing transaction projection, visibility and V8 compositing helpers.
No author receipts, historic timestamps or human shortcut claims.
"""
import copy,hashlib,json,math,re,struct,sys,zipfile
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
import arachne_transaction_visual as v


TEACHING_HOLD={'retopology':30,'loft':30,'addPrimitive':24,'vertexPatch':36,
               'vertexBevel':36,'extrude':42,'inset':42,'deleteElements':42,
               'subdivideEdges':42,'bridgeEdges':42,'solidify':42,
               'extrudeEdges':42,'triangulateFaces':42,'weightedNormals':24,
               'assignMaterial':18,'matrixFrame':48,'duplicateObjects':24,'autoBevel':36}


def glb_document(b):
    v.require(b[:4]==b'glTF' and struct.unpack_from('<I',b,8)[0]==len(b),'invalid GLB')
    size,kind=struct.unpack_from('<II',b,12)
    v.require(kind==0x4e4f534a,'missing GLB JSON')
    return json.loads(b[20:20+size]),b[20+size:]


def matrix(nd):
    v.require(not any(k in nd for k in ('translation','scale','rotation','children')),'flat matrix-only root required')
    m=np.array(nd.get('matrix',np.eye(4).ravel(order='F')),dtype=float).reshape(4,4,order='F')
    v.require(np.isfinite(m).all() and np.allclose(m[3],[0,0,0,1],atol=1e-9,rtol=0) and np.allclose(m[:3,:3].T@m[:3,:3],np.eye(3),atol=1e-8,rtol=0) and abs(np.linalg.det(m[:3,:3])-1)<1e-8,'non-rigid matrix')
    return m


def geometry_matrix(nd):
    # Native addPrimitive stores its placement as translation, not a matrix.
    # This is only a projection adapter; the stored-frame verifier stays strict.
    if 'translation' not in nd:
        return matrix(nd)
    v.require(not any(k in nd for k in ('matrix','scale','rotation','children')),'mixed or non-rigid primitive placement')
    t=np.asarray(nd['translation'],dtype=float)
    v.require(t.shape==(3,) and np.isfinite(t).all(),'invalid primitive translation')
    m=np.eye(4);m[:3,3]=t
    return m


def verify_matrix_frame(previous,current,changes):
    """Independent JSON/BIN comparison, no topology or material reauthoring."""
    before,bin1=glb_document(previous);after,bin2=glb_document(current)
    v.require(bin1==bin2,'stored frame changed geometry bytes')
    expect=copy.deepcopy(before);seen=set();angles=[];translations=[]
    for change in changes:
        v.require(set(change)=={'node','matrix'},'unsupported stored frame')
        i=change['node'];v.require(type(i) is int and 0<=i<len(expect['nodes']) and i not in seen,'invalid or duplicate transform node');seen.add(i)
        nd=expect['nodes'][i];old=matrix(nd);nd['matrix']=change['matrix'];new=matrix(nd)
        delta=new@np.linalg.inv(old);a=math.degrees(math.acos(float(np.clip((np.trace(delta[:3,:3])-1)/2,-1,1))))
        if a>1e-5:angles.append(round(a,6))
        else:translations.append(round(float(np.linalg.norm(delta[:3,3])*1000),6))
    v.require(expect==after,'stored frame changed nonmatrix data')
    return sorted(seen),sorted(set(angles)),sorted(set(translations))


def corner_anchor(faces,owners,opaque,double,project,alpha,node,edges):
    """First visible surface immediately inside a verified new boundary edge.
    No nearest object-centre fallback: each sample is at most four pixels
    inward from its actual edge midpoint, with a native alpha check.
    """
    edges=np.asarray(edges,dtype=float);v.require(edges.ndim==3 and edges.shape[1:]==(2,3) and np.isfinite(edges).all(),'invalid corner edges')
    projected=project(faces);a,b,c=projected.transpose(1,0,2);ab,ac=b-a,c-a
    det=ab[:,0]*ac[:,1]-ab[:,1]*ac[:,0];area=np.abs(det);valid=(area>1e-9)
    front=double|(det<0);take=owners==node;safe=np.where(valid,det,1)
    for pair in edges:
        endpoint=[np.all(np.isclose(faces,q,atol=1e-9,rtol=0),axis=2).any(axis=1) for q in pair]
        matches=np.flatnonzero(take&endpoint[0]&endpoint[1])
        v.require(len(matches)==1,'corner edge must be a unique actual boundary triangle')
        j=matches[0]
        if not (opaque[j] and front[j]):continue
        mid=project(pair).mean(axis=0);inside=projected[j].mean(axis=0);delta=inside[:2]-mid[:2];dist=np.linalg.norm(delta)
        if dist<=1e-9:continue
        for d in (1.2,2.0,3.0,4.0):
            q=mid[:2]+delta*min(d/dist,.8)
            px,py=map(math.floor,q);x,y=px+.5,py+.5
            if not (2<=px<alpha.shape[1]-2 and 2<=py<alpha.shape[0]-2 and alpha[py,px]>=250):continue
            dx,dy=x-a[:,0],y-a[:,1]
            u=(dx*ac[:,1]-dy*ac[:,0])/safe;w=(ab[:,0]*dy-ab[:,1]*dx)/safe
            hits=valid&(u>=-1e-7)&(w>=-1e-7)&(u+w<=1.0000001)
            if not hits[j]:continue
            depth=a[:,2]+ab[:,2]*u+ac[:,2]*w;nearest=hits&(depth>=np.max(depth[hits])-1e-7)
            if nearest[j] and np.all(take[nearest]&opaque[nearest]):
                return [float(x),float(y)]
    return None


def verify_corner_delta(before_faces,before_owners,faces,owners,feature):
    node=feature['node']
    def positions(ff,oo):
        return set(map(tuple,ff[oo==node].reshape(-1,3)))
    pre,post=positions(before_faces,before_owners),positions(faces,owners)
    expected_source={tuple(feature['sourceWorld'])}
    expected_new=set(map(tuple,feature['generatedWorld']))
    # Compare independently computed world coordinates with a sub-nanometre
    # tolerance for IEEE arithmetic order across JS and NumPy. In each
    # actual mesh pair, set subtraction itself remains exact.
    def same(a,b):
        if len(a)!=len(b):return False
        if not a:return True
        return all(sum(np.allclose(x,y,atol=1e-9,rtol=0) for y in b)==1 for x in a) and all(sum(np.allclose(x,y,atol=1e-9,rtol=0) for x in a)==1 for y in b)
    v.require(same(pre-post,expected_source) and same(post-pre,expected_new),'corner vertex change differs from archived geometry')


def corner_detail(s,c,root,faces,owners,opaque,double,project,alpha,W,H,before_faces,before_owners):
    feature=s.get('cornerFeature') or {}
    captured=c.get('cornerDetail')
    if feature.get('status')!='verified':
        v.require(captured is None,'unverified corner capture')
        return None
    v.require(s['operation']['type']=='vertexBevel' and feature['beforeSha256']==s['before'] and feature['afterSha256']==s['sha256'],'corner proof not bound to state')
    v.require(captured and captured['inputSha256']==s['sha256'] and captured['restoredSha256']==c['nativeCaptureSha256'] and captured['worldBounds']==feature['worldBounds'],'corner capture not bound to native state')
    png=v.safe_file(root/'native',captured['file']);v.require(v.sha(png)==captured['sha256'],'corner capture SHA mismatch')
    points=np.asarray(feature['generatedWorld'],dtype=float)
    node=feature['node'];v.require(len(points)>=2 and points.shape==(len(points),3) and np.isfinite(points).all() and node==s['operation']['node'],'invalid corner vertices')
    v.require(before_faces is not None and before_owners is not None,'missing before-state geometry')
    verify_corner_delta(before_faces,before_owners,faces,owners,feature)
    edges=feature['arcWorldEdges']
    anchor=corner_anchor(faces,owners,opaque,double,project,alpha,node,edges)
    project_detail,_,_=v.projection(captured['camera'],W,H)
    with Image.open(png) as im:
        v.require(im.mode=='RGBA' and im.size==(W,H),'detail capture extent')
        da=np.asarray(im.getchannel('A'))
    detail_anchor=corner_anchor(faces,owners,opaque,double,project_detail,da,node,edges)
    if anchor is None or detail_anchor is None:return None
    def rect(p):
        xy=p(points)[:,:2];return [float(xy[:,0].min()),float(xy[:,1].min()),float(xy[:,0].max()),float(xy[:,1].max())]
    cr,dr=rect(project),rect(project_detail)
    if not all(0<=r[0]<r[2]<=W and 0<=r[1]<r[3]<=H for r in (cr,dr)):return None
    return {'png':str(png),'sha256':captured['sha256'],'contextPoint':anchor,'contextRect':cr,'detailRect':dr,'caption':f"圆角 · {feature['widthMm']:g} mm / {feature['segmentCount']} 段",'detailPoint':detail_anchor,'source':'原生重放生成边 · 第二相机'}


def topology_operation_semantic(op, before_doc, after_doc):
    """Typed mesh instructions from the embedded recipe and exact endpoint topology.
    This pilot supports selected topology operations on retained, single-primitive nodes;
    it does not derive a GUI shortcut or invent historic selection events.
    """
    typ=op['type'];node=op['node']
    v.require(type(node) is int and node>=0 and (not op.get('nodes') or op['nodes']==[node]),'single target topology pilot required')
    def inventory(doc):
        v.require(node<len(doc.get('nodes',[])),'topology target absent')
        nd=doc['nodes'][node];v.require(type(nd.get('mesh')) is int and nd['mesh']>=0 and nd['mesh']<len(doc.get('meshes',[])),'retained topology mesh required')
        pp=doc['meshes'][nd['mesh']]['primitives'];v.require(len(pp)==1,'single primitive topology pilot required')
        pr=pp[0];a=doc['accessors'][pr['attributes']['POSITION']];ix=doc['accessors'][pr['indices']]
        faces=pr.get('extras',{}).get('arachneFaceGroups');vertices=a.get('extras',{}).get('arachneVertexGroups')
        v.require(type(ix['count']) is int and ix['count']>0 and ix['count']%3==0 and type(a['count']) is int and a['count']>0,'invalid topology accessor inventory')
        v.require(isinstance(faces,list) and len(faces)==ix['count']//3 and all(type(x) is int and x>=0 for x in faces) and isinstance(vertices,list) and len(vertices)==a['count'] and all(type(x) is int and x>=0 for x in vertices),'authored topology groups required')
        return faces,vertices,len(set(faces)),len(set(vertices)),ix['count']//3
    bf,bv,bfaces,bverts,btris=inventory(before_doc)
    af,av,afaces,averts,atris=inventory(after_doc)
    name=op['nodeName'];metrics={'beforeFaces':bfaces,'afterFaces':afaces,'beforeVertices':bverts,'afterVertices':averts,'beforeTriangles':btris,'afterTriangles':atris}
    if typ in ('deleteElements','subdivideEdges','bridgeEdges','extrudeEdges','triangulateFaces'):
        parts=op.get('parts')
        v.require(isinstance(parts,list) and len(parts)==1 and parts[0].get('primitive')==0,'single primitive selection required')
        selected=parts[0].get('selected')
        v.require(isinstance(selected,list) and len(selected)>0 and all(type(x) is int and x>=0 for x in selected),'invalid topology selection rows')
    if typ=='deleteElements':
        v.require(op.get('mode')=='face' and all(x<len(bf) for x in selected),'only actual face deletion rows supported')
        removed=len({bf[x] for x in selected})
        v.require(bfaces-afaces==removed and btris>atris,'face deletion count differs from exact prefix topology')
        title='删除面 · '+name;cue=f'原生面选区 {removed} 面';detail=f'逻辑面 {bfaces} → {afaces}';metrics['removedLogicalFaces']=removed
    elif typ in ('subdivideEdges','bridgeEdges','extrudeEdges'):
        v.require(len(selected)%2==0 and all(x<len(bv) for x in selected),'invalid edge row pairs')
        pairs=[tuple(sorted((bv[x],bv[y]))) for x,y in zip(selected[::2],selected[1::2])]
        v.require(all(x!=y for x,y in pairs) and len(set(pairs))==len(pairs),'degenerate or repeated edge selection')
        edges=len(pairs);metrics['selectedLogicalEdges']=edges
        if typ=='subdivideEdges':
            count=op.get('count')
            v.require(type(count) is int and 1<=count<=64 and averts-bverts==edges*count and atris>btris,'edge subdivision count differs from exact prefix topology')
            title='细分边 · '+name;cue=f'{edges} 条选边 · 每边 {count} 刀';detail=f'实际新增 {averts-bverts} 个逻辑顶点';metrics['introducedVertices']=averts-bverts
        elif typ=='extrudeEdges':
            offset=op.get('offset')
            v.require(isinstance(offset,list) and len(offset)==3 and all(type(x) in (int,float) and math.isfinite(x) for x in offset) and any(x!=0 for x in offset) and op.get('geometricEdges') is True,'invalid native edge extrusion offset')
            added_vertices=len({x for pair in pairs for x in pair})
            v.require(afaces-bfaces==edges and atris-btris==2*edges and averts-bverts==added_vertices,'edge extrusion topology differs from exact prefix')
            title='边挤出 · '+name;cue=f'{edges} 条选边 · 原生位移'
            detail='输入偏移 '+ ' / '.join(f'{x*1000:+.1f}' for x in offset)+' mm'
            metrics.update(introducedFaces=edges,introducedVertices=added_vertices,requestedOffsetM=offset)
        else:
            segments=op.get('segments');twist=op.get('twist')
            v.require(type(segments) is int and 1<=segments<=64 and type(twist) is int and abs(twist)<=4096 and afaces>bfaces and atris>btris,'invalid bridge parameters or missing face growth')
            title='桥接边 · '+name;cue=f'{edges} 条选边 · {segments} 段'+(f' · 扭转 {twist}' if twist else '')
            detail=f'实际新增 {afaces-bfaces} 个逻辑面';metrics['introducedFaces']=afaces-bfaces
    elif typ=='triangulateFaces':
        v.require(len(selected)==len(set(selected)) and all(x<len(bf) for x in selected),'invalid triangulation selection rows')
        targets={bf[x] for x in selected};counts=Counter(bf)
        v.require(all(counts[x]>1 for x in targets),'triangulation requires nontriangle authored faces')
        delta=sum(counts[x]-1 for x in targets)
        expected=Counter([n for group,n in counts.items() if group not in targets]+[1]*sum(counts[x] for x in targets))
        v.require(atris==btris and averts==bverts and afaces-bfaces==delta and Counter(Counter(af).values())==expected,'triangulation group partition inventory differs')
        title='三角化选面 · '+name;cue=f'原生选区 {len(targets)} 个逻辑面'
        detail=f'逻辑面 {bfaces} → {afaces} · 三角面不变'
        metrics.update(selectedLogicalFaces=len(targets),introducedFaces=delta)
    elif typ=='solidify':
        mm=op.get('mm');direction=op.get('direction');rim=op.get('rim')
        v.require(op.get('primitive',0)==0 and type(mm) in (float,int) and math.isfinite(mm) and mm>0 and direction in ('in','out','both') and type(rim) is bool and afaces>bfaces and averts>bverts,'invalid solidify parameters or missing topology growth')
        title='实体化 · '+name;cue=f'输入厚度 {mm:g} mm · '+{'in':'向内','out':'向外','both':'双向'}[direction]+(' · 封边' if rim else ' · 不封边')
        detail=f'逻辑面 {bfaces} → {afaces}';metrics['direction']=direction;metrics['rim']=rim
    else:raise ValueError('unsupported topology teaching operation '+typ)
    return title,cue,detail,metrics


def verify_material_surface(before_faces,before_owners,after_faces,after_owners):
    # A split material may reorder primitives and cyclically rotate face
    # indices. Keep actual oriented world triangle positions and ownership.
    def signature(faces,owners):
        return Counter(
            (int(owner),min(tuple(tri[i:]+tri[:i]) for i in range(3)))
            for triangle,owner in zip(faces,owners) for tri in [list(map(tuple,triangle))])
    v.require(signature(before_faces,before_owners)==signature(after_faces,after_owners),'material operation changed oriented surface geometry')


def verify_triangulated_partition(op,before_doc,after_doc,before_faces,before_owners,after_faces,after_owners):
    # Compare selected logical face membership by true oriented world triangle
    # keys, not group IDs or triangle order (both may be renumbered).
    verify_material_surface(before_faces,before_owners,after_faces,after_owners)
    node=op['node']
    def grouped(doc,faces,owners):
        prim=doc['meshes'][doc['nodes'][node]['mesh']]['primitives'][0]
        groups=prim['extras']['arachneFaceGroups'];triangles=faces[owners==node]
        v.require(len(groups)==len(triangles),'logical face group/geometry mismatch')
        out={}
        for group,triangle in zip(groups,triangles):
            tri=list(map(tuple,triangle));key=min(tuple(tri[i:]+tri[:i]) for i in range(3))
            out.setdefault(group,[]).append(key)
        return groups,out
    ids,before=grouped(before_doc,before_faces,before_owners)
    _,after=grouped(after_doc,after_faces,after_owners)
    selected={ids[i] for i in op['parts'][0]['selected']}
    expected=Counter()
    for g,keys in before.items():
        if g in selected:
            expected.update((key,) for key in keys)
        else:
            expected.update([tuple(sorted(keys))])
    actual=Counter(tuple(sorted(keys)) for keys in after.values())
    v.require(actual==expected,'triangulation changed an unselected face or failed to split selected face')


def object_mesh_binding(doc,binary,node):
    """Compare actual vertex/index attribute rows and material bindings, not names."""
    nd=doc['nodes'][node];primitives=doc['meshes'][nd['mesh']]['primitives']
    dtypes={5120:'i1',5121:'u1',5122:'<i2',5123:'<u2',5125:'<u4',5126:'<f4'}
    dimensions={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}
    # glb_document returns remaining GLB bytes including the BIN chunk header.
    payload=binary[8:]
    def accessor(i):
        a=doc['accessors'][i];view=doc['bufferViews'][a['bufferView']]
        v.require(not a.get('sparse') and view.get('buffer',0)==0 and a['type'] in dimensions and a['componentType'] in dtypes,'unsupported native attribute')
        dt=np.dtype(dtypes[a['componentType']]);c=dimensions[a['type']]
        x=np.ndarray((a['count'],c),dtype=dt,buffer=payload,offset=view.get('byteOffset',0)+a.get('byteOffset',0),strides=(view.get('byteStride',dt.itemsize*c),dt.itemsize))
        return (a['type'],a['componentType'],a['count'],bool(a.get('normalized')),x.tobytes())
    return [(pr.get('mode',4),pr.get('material'),accessor(pr['indices']),
             [(name,accessor(i)) for name,i in sorted(pr['attributes'].items())]) for pr in primitives]


def verified_duplicate(op,previous,current):
    before,bb=glb_document(previous);after,ab=glb_document(current)
    old=len(before['nodes']);sources=op.get('nodes') or [op['node']]
    v.require(sources and len(set(sources))==len(sources) and all(type(x) is int and 0<=x<old for x in sources),'invalid duplicate source nodes')
    v.require(len(after['nodes'])==old+len(sources) and before['materials']==after['materials'],'duplicate object/material count mismatch')
    offset=np.asarray(op['offset'],dtype=float);v.require(offset.shape==(3,) and np.isfinite(offset).all(),'invalid duplicate offset')
    for i in range(old):
        v.require(before['nodes'][i]==after['nodes'][i] and object_mesh_binding(before,bb,i)==object_mesh_binding(after,ab,i),'duplicate modified original object')
    created=list(range(old,len(after['nodes'])))
    for src,dst in zip(sources,created):
        lhs=geometry_matrix(before['nodes'][src]).copy();lhs[:3,3]+=np.array([offset[0],offset[2],-offset[1]])
        rhs=geometry_matrix(after['nodes'][dst])
        v.require(np.allclose(lhs,rhs,rtol=0,atol=1e-8) and object_mesh_binding(before,bb,src)==object_mesh_binding(after,ab,dst),'duplicate actual geometry/material/offset mismatch')
    return set(created),sources,{'createdNodes':created,'sourceNodes':sources,'offsetM':offset.tolist(),'copiedMeshAttributesExact':True}


def verified_auto_bevel(op,previous,current,before_faces,before_owners,faces,owners):
    before,bb=glb_document(previous);after,ab=glb_document(current);n=op['node'];j=op['primitive']
    v.require(type(n) is int and type(j) is int and len(before['nodes'])==len(after['nodes']) and 0<=n<len(before['nodes']),'auto bevel node count mismatch')
    pp=before['meshes'][before['nodes'][n]['mesh']]['primitives'];ap=after['meshes'][after['nodes'][n]['mesh']]['primitives']
    v.require(op.get('uniqueMaterial') is False and before['materials']==after['materials'] and 0<=j<len(pp) and len(ap)==len(pp) and pp[j].get('material')==ap[j].get('material') and np.array_equal(geometry_matrix(before['nodes'][n]),geometry_matrix(after['nodes'][n])),'auto bevel target transform/primitive mismatch')
    for i in range(len(before['nodes'])):
        if i!=n:v.require(before['nodes'][i]==after['nodes'][i] and object_mesh_binding(before,bb,i)==object_mesh_binding(after,ab,i),'auto bevel changed unrelated node')
    ob,oa=object_mesh_binding(before,bb,n),object_mesh_binding(after,ab,n)
    v.require(all(x==y for k,(x,y) in enumerate(zip(ob,oa)) if k!=j),'auto bevel changed unrelated primitive')
    a,b=int((before_owners==n).sum()),int((owners==n).sum())
    width=op.get('mm');segments=op.get('segments')
    v.require(type(width) in (int,float) and math.isfinite(width) and width>0 and type(segments) is int and segments>=1 and b>a and ob[j]!=oa[j],'auto bevel actual topology or requested width invalid')
    return {'beforeTriangles':a,'afterTriangles':b,'requestedWidthMm':width,'segments':segments,
            'scope':'native recipe input width is not evaluated edge width; bystander geometry exact'}


def verified_weighted_normals(op,previous,current):
    """Bind a genuine normal-only change, allowing native corner/ID reordering.

    Vertex row order can change when the native writer recomputes normals.
    Compare oriented triangle POSITION/UV corner identity and logical vertex
    memberships instead of mistaking accessor ordering for changed geometry.
    This adapter intentionally covers only the reviewed single UV channel.
    """
    before,bb=glb_document(previous);after,ab=glb_document(current)
    n,j=op['node'],op['primitive']
    v.require(type(n) is int and type(j) is int and op.get('uniqueMaterial') is False
              and before['nodes']==after['nodes'] and before['materials']==after['materials']
              and 0<=n<len(before['nodes']),'weighted normals changed objects/materials')
    def prims(doc,node):
        return doc['meshes'][doc['nodes'][node]['mesh']]['primitives']
    def tags(doc,pr):
        return (pr.get('extras'),doc['accessors'][pr['indices']].get('extras'),
                [(name,doc['accessors'][i].get('extras')) for name,i in sorted(pr['attributes'].items())])
    for k in range(len(before['nodes'])):
        x=object_mesh_binding(before,bb,k);y=object_mesh_binding(after,ab,k)
        px,py=prims(before,k),prims(after,k)
        v.require(len(x)==len(y),'weighted normals primitive count changed')
        for l,(p,q) in enumerate(zip(px,py,strict=True)):
            if (k,l)!=(n,j):
                v.require(x[l]==y[l] and tags(before,p)==tags(after,q),
                          'weighted normals changed unrelated primitive')
    px,py=prims(before,n),prims(after,n)
    v.require(0<=j<len(px) and px[j].get('extras')==py[j].get('extras'),
              'weighted normal face groups changed')
    def signature(doc,binary):
        p=prims(doc,n)[j]
        mode,material,idx,attributes=object_mesh_binding(doc,binary,n)[j];attrs=dict(attributes)
        v.require(mode==4 and set(attrs)=={'POSITION','NORMAL','TEXCOORD_0'},
                  'unsupported weighted normal target channels')
        def arr(record,kind,allowed):
            typ,ctype,count,normalized,raw=record
            v.require(typ==kind and ctype in allowed and not normalized,'weighted normal accessor layout')
            x=np.frombuffer(raw,dtype=np.dtype({5126:'<f4',5125:'<u4',5123:'<u2',5121:'u1'}[ctype])).reshape(count,{'SCALAR':1,'VEC2':2,'VEC3':3}[kind])
            v.require(np.isfinite(x).all(),'nonfinite weighted normal accessor')
            return x
        pos=arr(attrs['POSITION'],'VEC3',{5126});uv=arr(attrs['TEXCOORD_0'],'VEC2',{5126})
        norm=arr(attrs['NORMAL'],'VEC3',{5126});ix=arr(idx,'SCALAR',{5121,5123,5125}).ravel()
        v.require(len(ix)>0 and len(ix)%3==0 and len(pos)==len(uv)==len(norm) and ix.max()<len(pos)
                  and np.allclose(np.linalg.norm(norm,axis=1),1.,rtol=0,atol=1e-5),
                  'invalid weighted normal geometry')
        fg=p.get('extras',{}).get('arachneFaceGroups')
        vg=doc['accessors'][p['attributes']['POSITION']].get('extras',{}).get('arachneVertexGroups')
        v.require(isinstance(fg,list) and isinstance(vg,list) and len(fg)==len(ix)//3
                  and len(vg)==len(pos) and all(type(x) is int and x>=0 for x in fg+vg),
                  'invalid weighted normal groups')
        triangles=Counter();groups={};normals=Counter()
        for k,row in enumerate(ix.reshape(-1,3)):
            t=[tuple(pos[i])+tuple(uv[i]) for i in row]
            v.require(len(set(t))==3,'degenerate weighted normal corner identity')
            start=min(range(3),key=lambda x:tuple(t[x:]+t[:x]))
            tri=(fg[k],tuple(t[start:]+t[:start]));triangles[tri]+=1
            # Canonical cyclic triangle orientation retains winding and exact
            # corner identity even if its native accessor row IDs are reused.
            corners=list(row[start:])+list(row[:start])
            for q,i in enumerate(corners):
                key=(tri,q);groups.setdefault(vg[i],[]).append(key)
                normals[(key,tuple(norm[i]))]+=1
        v.require(len(triangles)==len(ix)//3,'ambiguous duplicate weighted normal triangles')
        return material,triangles,Counter(tuple(sorted(g)) for g in groups.values()),normals
    bm,bt,bg,bn=signature(before,bb);am,at,ag,an=signature(after,ab)
    changed=sum(bn.values())-sum((bn&an).values())
    v.require(bm==am and bt==at and bg==ag and sum(bn.values())==sum(an.values()) and changed>0,
              'weighted normals changed topology/UV or no normals changed')
    return {'beforeTriangles':sum(bt.values()),'afterTriangles':sum(at.values()),
            'logicalVertices':sum(bg.values()),'changedNormalCorners':changed,
            'orientedPositionUVExact':True,'logicalVertexPartitionExact':True,
            'scope':'normal-only corner attributes; no historic GUI claim'}


def verify_existing_material_faces(op, before, after, active, before_binary, after_binary):
    """Bind selected triangle index records to unchanged typed vertex channels.

    The official material-only split shares the original POSITION/NORMAL/UV
    accessors, creates index streams, and may renumber logical face groups.
    Compare cyclic oriented index records plus all original vertex channel
    bytes. Every other triangle retains its exact material index; the complete
    material table and every object transform must remain identical.
    """
    v.require(active and (not op.get('parts') or active=={op['node']})
              and op.get('source') is None and before['materials']==after['materials']
              and len(before['nodes'])==len(after['nodes']),
              'invalid per-face material target or material table')
    selected={}
    target=op.get('node')
    pp=before['meshes'][before['nodes'][target]['mesh']]['primitives'] if op.get('parts') else []
    for part in op.get('parts',[]):
        j,rows=part.get('primitive'),part.get('selected')
        v.require(type(j) is int and 0<=j<len(pp) and j not in selected
                  and isinstance(rows,list) and rows and all(type(i) is int for i in rows)
                  and len(set(rows))==len(rows)
                  and all(0<=i<before['accessors'][pp[j]['indices']]['count']//3 for i in rows),
                  'invalid material triangle selection rows')
        chosen=set(rows)
        groups=pp[j].get('extras',{}).get('arachneFaceGroups')
        if groups is not None:
            v.require(isinstance(groups,list)
                      and len(groups)==before['accessors'][pp[j]['indices']]['count']//3
                      and all(type(g) is int and g>=0 for g in groups),
                      'invalid logical face groups')
            picked={groups[i] for i in chosen}
            v.require(chosen=={i for i,g in enumerate(groups) if g in picked},
                      'partial selection does not contain complete logical faces')
        selected[j]=chosen
    intended=next(i for i,m in enumerate(before['materials']) if m.get('name')==op['name'])
    for old,new in zip(before['nodes'],after['nodes']):
        v.require({k:x for k,x in old.items() if k!='mesh'}==
                  {k:x for k,x in new.items() if k!='mesh'},'material assignment changed object')
    def inventory(doc,binary,rewrite):
        result=Counter();known={};partitions=Counter()
        for node,nd in enumerate(doc['nodes']):
            for j,(mode,mi,index,attrs) in enumerate(object_mesh_binding(doc,binary,node)):
                kind,ctype,count,normalized,raw=index
                v.require(mode==4 and type(mi) is int and 0<=mi<len(doc['materials'])
                          and kind=='SCALAR' and ctype in (5121,5123,5125)
                          and not normalized and count>0 and count%3==0 and attrs,
                          'material face inventory differs')
                ix=np.frombuffer(raw,dtype={5121:'u1',5123:'<u2',5125:'<u4'}[ctype])
                v.require(all(a[1][2]>int(ix.max()) for a in attrs),'material index outside vertex channels')
                primitive=doc['meshes'][nd['mesh']]['primitives'][j]
                attribute_binding=(tuple(attrs),tuple((name,json.dumps(
                    doc['accessors'][i].get('extras',{}),sort_keys=True,separators=(',',':'),allow_nan=False))
                    for name,i in sorted(primitive['attributes'].items())))
                groups=primitive.get('extras',{}).get('arachneFaceGroups')
                if groups is not None:
                    v.require(isinstance(groups,list) and len(groups)==count//3
                              and all(type(g) is int and g>=0 for g in groups),'invalid logical face groups')
                memberships={}
                for i,triangle in enumerate(ix.reshape(-1,3)):
                    tri=tuple(int(x) for x in triangle)
                    identity=(node,attribute_binding,min(tri[k:]+tri[:k] for k in range(3)))
                    chosen=intended if rewrite and node in active and (not op.get('parts') or i in selected.get(j,())) else mi
                    v.require(identity not in known or known[identity]==chosen,
                              'ambiguous coincident material face binding')
                    known[identity]=chosen
                    result[identity,chosen]+=1
                    # Face identifiers can be renumbered within a split
                    # primitive, but their triangle-membership partition cannot.
                    memberships.setdefault((groups[i] if groups is not None else i,chosen),[]).append(identity)
                for key,members in memberships.items():
                    partitions[groups is not None,key[1],tuple(sorted(members))]+=1
        return result,partitions
    v.require(inventory(before,before_binary,True)==inventory(after,after_binary,False),
              'actual per-face material binding differs from selection')


def existing_material_color(op, before, after, active, *, face_binary=None):
    """Derive a display swatch from a verified existing material assignment.

    The native request intentionally carries a name, not a color. The old
    material must survive unchanged and the destination primitives must really
    reference it. The sRGB hex describes actual PBR data, not a typed input.
    """
    v.require(op.get('mode')=='existing' and 'color' not in op
              and isinstance(op.get('name'),str) and op['name'] and active,
              'existing material selection needs independent per-face binding')
    def unique(doc):
        matches=[(i,m) for i,m in enumerate(doc.get('materials',[])) if m.get('name')==op['name']]
        v.require(len(matches)==1,'material name absent or ambiguous')
        return matches[0]
    _,old=unique(before);index,actual=unique(after)
    v.require(old==actual,'existing material properties changed')
    v.require(op.get('source') is None,'existing source material filter is unsupported')
    if face_binary is not None:
        verify_existing_material_faces(op,before,after,active,*face_binary)
    else:
        v.require(not op.get('parts'),'existing material selection needs independent per-face binding')
        for node in active:
            primitives=after['meshes'][after['nodes'][node]['mesh']]['primitives']
            assigned=[p.get('material')==index for p in primitives]
            v.require(bool(assigned) and all(assigned),
                      'existing material not assigned to target')
    rgba=actual.get('pbrMetallicRoughness',{}).get('baseColorFactor',[1,1,1,1])
    v.require(isinstance(rgba,list) and len(rgba)==4 and
              all(type(x) in (int,float) and math.isfinite(x) and 0<=x<=1 for x in rgba),
              'invalid actual material color')
    def srgb(x):
        return round(255*(12.92*x if x<=.0031308 else 1.055*x**(1/2.4)-.055))
    return '#'+''.join(f'{srgb(x):02X}' for x in rgba[:3])


def paired_end_redistribution(before, before_owners, after, after_owners, active):
    """Conservative world-coordinate description, not material sliding.

    Only same ordered triangle records, one target, unchanged bystanders,
    one long axis, both end regions and an unchanged middle are supported.
    A pure translation or any changed width/height falls back to vertexPatch.
    """
    tol=1e-8
    if before is None or after.shape!=before.shape or len(active)!=1 or not np.array_equal(before_owners,after_owners):return None
    own=after_owners==next(iter(active))
    if not own.any() or not np.array_equal(before[~own],after[~own]):return None
    a=before[own].reshape(-1,3);b=after[own].reshape(-1,3)
    delta=b-a;old_span=np.ptp(a,axis=0);axis=int(np.argmax(old_span))
    if old_span[axis]<=tol or np.any(np.abs(np.delete(delta,axis,axis=1))>tol):return None
    along=a[:,axis];other=b[:,axis];changes=delta[:,axis]
    move=np.abs(changes)>tol;remain=~move
    if not move.any() or not remain.any():return None
    lo,hi=along.min(),along.max();nlo,nhi=other.min(),other.max()
    shift=nlo-lo
    if abs(shift)<=tol or abs((nhi-hi)-shift)>tol or abs((nhi-nlo)-(hi-lo))>tol:return None
    keep_lo,keep_hi=along[remain].min(),along[remain].max()
    if keep_hi-keep_lo<.1*(hi-lo) or not keep_lo<((lo+hi)/2)<keep_hi:return None
    left=move&(along<keep_lo-tol);right=move&(along>keep_hi+tol)
    if not left.any() or not right.any() or np.any(move&~(left|right)):return None
    if np.any(changes[move]*shift<=0) or np.any(np.abs(changes[move])>abs(shift)+tol):return None
    # Verify measured extrema themselves move; this is an endpoint geometry
    # statement only, not the trajectory or total centreline length.
    if np.any(np.abs(changes[np.abs(along-lo)<=tol]-shift)>tol) or np.any(np.abs(changes[np.abs(along-hi)<=tol]-shift)>tol):return None
    return {'kind':'paired-end-redistribution','worldAxis':'XYZ'[axis],
            'endShiftMm':float(shift*1000),'axisSpanBeforeMm':float((hi-lo)*1000),
            'axisSpanAfterMm':float((nhi-nlo)*1000),'unchangedMiddleMm':[float(keep_lo*1000),float(keep_hi*1000)],
            'basis':'same ordered world triangle records, one axis; no material motion claim'}


def build(archive,root,title):
    archive,root=Path(archive).resolve(),Path(root).resolve()
    with zipfile.ZipFile(archive) as z:
        v.require(len(set(z.namelist()))==len(z.namelist()) and z.testzip() is None,'invalid archive')
        raw=z.read('registration/model.glb')
    final=hashlib.sha256(raw).hexdigest();doc,_=glb_document(raw)
    recipe=doc['asset']['extras']['arachneHardSurface'];steps=recipe['steps'];frames=recipe.get('frames',[])
    rp=root/'replay.json';cp=root/'native/capture.json';replay,capture=v.load(rp),v.load(cp)
    v.require('sampleIndices' not in capture and 'focusBounds' not in capture,'selected-state experimental proof cannot serve as a full formal archive plan')
    v.require(replay['finalByteExact'] and capture['status']=='passed' and replay['sourceGLBSha256']==capture['sourceGLBSha256']==final and len(replay['rows'])==len(capture['rows'])==len(steps)+len(frames)>0,'archive replay/capture mismatch')
    v.require(v.sha(root/'states'/replay['rows'][-1]['file'])==final,'final state not identical to archive')
    W,H=capture['width'],capture['height'];rows=[];cursor=0;recipe_cursor=0;frame_cursor=0;prev_bytes=None;prev_faces=None;prev_owners=None;phase=0;previous_category=None
    for i,(s,c) in enumerate(zip(replay['rows'],capture['rows']),1):
        glb=v.safe_file(root/'states',s['file']);png=v.safe_file(root/'native',c['file']);b=glb.read_bytes()
        v.require(i==s['index']==c['index'] and v.sha(glb)==s['sha256']==c['inputSha256'] and v.sha(png)==c['nativeCaptureSha256'],'prefix/capture hash mismatch')
        if i>1:v.require(s['before']==replay['rows'][i-2]['sha256'],'broken prefix sequence')
        d,_=glb_document(b);nodes=[];count=0
        v.require(set(d['scenes'][d.get('scene',0)]['nodes'])==set(range(len(d['nodes']))),'flat roots required')
        for n,nd in enumerate(d['nodes']):
            m=geometry_matrix(nd);ps=[]
            for p in d['meshes'][nd['mesh']]['primitives']:
                t=d['accessors'][p['indices']]['count']//3;count+=t;ps.append({'triangleCount':t})
            nodes.append({'node':n,'mesh':nd['mesh'],'worldMatrix':m.ravel(order='F').tolist(),'primitives':ps})
        primitive_count=sum(len(n['primitives']) for n in nodes)
        v.require(count==c['triangleCount'] and len(nodes)==s['nodes'] and primitive_count==c['meshCount'],'actual viewport object/primitive/triangle inventory mismatch')
        faces,owners,opaque,double=v.geometry(b,{'axis':'glTF right-handed Y up','nodes':nodes,'triangleCount':count});project,right,up=v.projection(c['camera'],W,H)
        with Image.open(png) as im:
            v.require(im.mode=='RGBA' and im.size==(W,H),'capture extent mismatch');alpha=np.asarray(im.getchannel('A'));bbox=im.getchannel('A').getbbox()
        v.require(bbox is not None and bbox[0]>1 and bbox[1]>1 and bbox[2]<W-1 and bbox[3]<H-1,'clipped native capture')
        op=s['operation'];typ=op['type'];angles=[];translations=[]
        if typ=='matrixFrame':
            v.require(frame_cursor<len(frames) and frames[frame_cursor]['at']==recipe_cursor==s['recipeAnchor'] and frames[frame_cursor]['changes']==op['changes'] and s['committedMeshOperation'] is False and prev_bytes is not None,'stored frame not bound to embedded recipe')
            active,angles,translations=verify_matrix_frame(prev_bytes,b,op['changes']);active=set(active);frame_cursor+=1
        else:
            v.require(recipe_cursor<len(steps) and op==steps[recipe_cursor] and s.get('recipeStep',recipe_cursor+1)==recipe_cursor+1,'operation not bound to embedded recipe');recipe_cursor+=1
            active=set(op.get('nodes') or [op['node']])
        duplicate_sources=[];duplicate_metrics=None
        if typ=='duplicateObjects':
            v.require(prev_bytes is not None,'duplicate has no prior checkpoint')
            active,duplicate_sources,duplicate_metrics=verified_duplicate(op,prev_bytes,b)
        v.require(active<=set(range(len(nodes))),'invalid target');part=faces[np.isin(owners,list(active))];span=np.ptp(part.reshape(-1,3),axis=0)*1000
        projected=project(faces);anchor=v.visible_anchor(projected,owners,opaque,double,active,alpha)
        q=projected[np.isin(owners,list(active))].reshape(-1,3);targetRect=[float(q[:,0].min()),float(q[:,1].min()),float(q[:,0].max()),float(q[:,1].max())]
        measured=None;detail='';native_corner=None;topology_metrics=None
        if typ=='retopology':
            title_op='构造网格 · '+op['nodeName'];cue=f"{len(op['points'])} 顶点 · {len(op['quads'])} 四边面";measured=[float(span[k]/1000) for k in [0,2,1]];hold=TEACHING_HOLD[typ];category='form'
        elif typ=='loft':
            title_op='截面放样 · '+op['nodeName'];cue=f"{len(op['sections'])} 截面 · {op['segments']} 分段";measured=[float(span[k]/1000) for k in [0,2,1]];hold=TEACHING_HOLD[typ];category='form'
        elif typ=='addPrimitive':
            shape=op['shape'];title_op='添加基础形体 · '+op['nodeName'];cue='原生形体 '+shape;measured=[float(span[k]/1000) for k in [0,2,1]];hold=TEACHING_HOLD[typ];category='form'
        elif typ=='vertexPatch':
            title_op='调整顶点 · '+op['nodeName'];cue=f"{len(op['moves'])} 个顶点位置";measured=[float(span[k]/1000) for k in [0,2,1]];hold=TEACHING_HOLD[typ];category='shape'
            position_metrics=paired_end_redistribution(prev_faces,prev_owners,faces,owners,active)
            if position_metrics:
                title_op='两端长度重分配'
                cue=f"端点 {position_metrics['endShiftMm']:+.1f} mm · 跨度不变"
                topology_metrics=position_metrics
        elif typ=='duplicateObjects':
            title_op='复制并移动';cue=f"{len(active)} 个部件";detail='偏移 '+ ' / '.join(f'{x*1000:+.1f}' for x in duplicate_metrics['offsetM'])+' mm';topology_metrics=duplicate_metrics;hold=TEACHING_HOLD[typ];category='array'
        elif typ=='autoBevel':
            v.require(prev_bytes is not None,'bevel has no prior checkpoint')
            topology_metrics=verified_auto_bevel(op,prev_bytes,b,prev_faces,prev_owners,faces,owners)
            title_op='自动倒角 · '+op['nodeName'];cue=f"宽度请求 {op['mm']:g} mm · {op['segments']} 段";detail=f"三角面 {topology_metrics['beforeTriangles']} → {topology_metrics['afterTriangles']}";hold=TEACHING_HOLD[typ];category='corner'
        elif typ=='weightedNormals':
            v.require(prev_bytes is not None,'weighted normals has no prior checkpoint')
            topology_metrics=verified_weighted_normals(op,prev_bytes,b)
            title_op='加权法线 · '+op['nodeName'];cue='平滑明暗 · 不改形状'
            detail=f"实际改变 {topology_metrics['changedNormalCorners']} 个角点法线";hold=TEACHING_HOLD[typ];category='surface'
        elif typ=='vertexBevel':
            title_op='顶点倒角 · '+op['nodeName'];cue=f"{op['mm']:g} mm · {op.get('segments',1) if op.get('roundCorners') else 1} 段";hold=TEACHING_HOLD[typ];category='corner'
            native_corner=corner_detail(s,c,root,faces,owners,opaque,double,project,alpha,W,H,prev_faces,prev_owners)
            anchor=native_corner['contextPoint'] if native_corner else None
        elif typ in ('extrude','inset'):
            title_op=('挤出' if typ=='extrude' else '内插')+' · '+op['nodeName'];cue=f"{op['mm']:+g} mm";hold=TEACHING_HOLD[typ];category='surface'
        elif typ in ('deleteElements','subdivideEdges','bridgeEdges','solidify','extrudeEdges','triangulateFaces'):
            v.require(prev_bytes is not None,'missing prior topology checkpoint')
            before_doc,_=glb_document(prev_bytes)
            title_op,cue,detail,topology_metrics=topology_operation_semantic(op,before_doc,d)
            if typ=='triangulateFaces':
                verify_triangulated_partition(op,before_doc,d,prev_faces,prev_owners,faces,owners)
                topology_metrics['selectedPartitionExact']=True
            hold=TEACHING_HOLD[typ];category='surface'
        elif typ=='assignMaterial':
            title_op='设置材质 · '+op['name'];hold=TEACHING_HOLD[typ];category='material'
            existing=op.get('mode')=='existing' and 'color' not in op
            if existing:
                v.require(prev_bytes is not None,'missing existing material source state')
                before_doc,before_binary=glb_document(prev_bytes)
                _,after_binary=glb_document(b)
                color=existing_material_color(op,before_doc,d,active,
                    face_binary=(before_binary,after_binary))
            else:color=op['color']
            if op.get('parts'):
                v.require(prev_bytes is not None and active=={op['node']},'partial material target not bound to previous prefix')
                before_doc,_=glb_document(prev_bytes)
                pp=before_doc['meshes'][before_doc['nodes'][op['node']]['mesh']]['primitives'];seen=set();selected_triangles=0
                for selection in op['parts']:
                    j=selection.get('primitive');sel=selection.get('selected')
                    v.require(type(j) is int and 0<=j<len(pp) and j not in seen and isinstance(sel,list) and len(sel)>0 and len(set(sel))==len(sel) and all(type(x) is int and 0<=x<before_doc['accessors'][pp[j]['indices']]['count']//3 for x in sel),'invalid material triangle selection rows')
                    seen.add(j);selected_triangles+=len(sel)
                v.require(len(prev_faces)==count,'material assignment changed actual scene triangle inventory')
                verify_material_surface(prev_faces,prev_owners,faces,owners)
                title_op='局部赋材'
                cue=f"选区 {selected_triangles} 条三角记录 · {color}"
                topology_metrics={'selectedTriangleRows':selected_triangles,'beforePrimitives':len(pp),'afterPrimitives':len(nodes[op['node']]['primitives']),'materialName':op['name'],'orientedSurfaceExact':True}
            else:cue=f"{len(active)} 个部件 · {color}"
            if existing:cue="复用材质 · "+cue
        elif typ=='matrixFrame':
            title_op='存档刚体变换';parts=[f'{len(active)} 个部件'];
            if angles:parts.append('转角 '+ '/'.join(f'{a:g}°' for a in angles))
            if translations:parts.append('平移 '+ '/'.join(f'{a:g}mm' for a in translations))
            cue=' · '.join(parts);hold=TEACHING_HOLD[typ];category='matrix'
        else:raise ValueError('unverified operation in pilot '+typ)
        if measured:detail='尺寸 '+' × '.join(f'{span[k]:.1f}' for k in [0,2,1])+' mm'
        if capture.get('profile','cardcase')=='cardcase':phase=1 if i<=4 else 2 if i<=9 else 3
        elif category!=previous_category:phase+=1
        previous_category=category
        axes={a:[float(right@x),-float(up@x)] for a,x in zip('XYZ',np.asarray([[1,0,0],[0,0,-1],[0,1,0]]))}
        rows.append({'state':i,'eventIndex':i-1,'phase':phase,'sourceLine':None,'nativeType':typ,'nativeAlphaBounds':bbox,'png':str(png),'nativeCaptureSha256':c['nativeCaptureSha256'],'checkpointSha256':s['sha256'],'sourceFrame':cursor,'hold':hold,'anchors':{'active':anchor,'source':v.visible_anchor(projected,owners,opaque,double,set(duplicate_sources),alpha) if duplicate_sources else None},'activeNodes':sorted(active),'sourceNodes':duplicate_sources,'targetRect':targetRect,'sourceObjectName':op['nodeName'],'nativePrimitiveShape':op['shape'] if typ=='addPrimitive' else None,'nativeCornerDetail':native_corner,'nativeTopologyMetrics':topology_metrics,'measuredSizeM':measured,'axisDirections':axes,'grid':[],'recipeStep':recipe_cursor if typ!='matrixFrame' else None,'matrixFrameAt':recipe_cursor if typ=='matrixFrame' else None,'committedMeshOperation':typ!='matrixFrame','matrixAnglesDegrees':angles,'matrixTranslationsMm':translations,'op':{'title':title_op,'status':'工程配方复现 · 非录屏','keys':[],'cue':cue,'detail':detail,'annotation':detail}});cursor+=hold;prev_bytes=b;prev_faces=faces;prev_owners=owners
    v.require(recipe_cursor==len(steps) and frame_cursor==len(frames),'incomplete embedded recipe')
    chapters=[]
    for r in rows:
        if not chapters or chapters[-1]['phase']!=r['phase']:chapters.append({'phase':r['phase'],'sourceFrame':r['sourceFrame'],'label':f'{r["phase"]:02}'})
    return {'schema':'bams-native-archive-prefix-v1','status':'passed','scope':'exact archive-only recipe prefix and stored rigid frame; newly derived teaching duration, no historical GUI or authoring receipts','title':title,'width':W,'height':H,'fps':24,'sourceFrames':cursor,'sourceArchiveSha256':v.sha(archive),'sourceGLBSha256':final,'replayReportSha256':v.sha(rp),'nativeReportSha256':v.sha(cp),'v8GitBlob':v.V8_BLOB,'recipeOperations':len(steps),'storedMatrixFrames':len(frames),'finalMeshObjectCount':len(nodes),'finalPrimitiveCount':primitive_count,'chapters':chapters,'rows':rows}

SOURCE_EVENT_LABEL_POLICY='source-event-label-v1'


def source_event_label(event):
    """Short literal source-event name, not a newly inferred modelling claim."""
    name,line=event.get('name'),event.get('line')
    v.require(isinstance(name,str) and name.strip() and type(line) is int and line>0,
              'bound source event name/line missing')
    parts=[x.strip() for x in re.split(r'\s+·\s+|[：:]', ' '.join(name.split())) if x.strip()]
    generic={'原生放样','截面放样','调整顶点','顶点调整','设置材质','局部赋材'}
    text=parts[1] if len(parts)>1 and parts[0] in generic else (parts[0] if parts else ' '.join(name.split()))
    label=text if len(text)<=12 else text[:11]+'…'
    return {'name':name,'line':line,'label':'源：'+label}


def bind_source_timing(plan,course,film,*,source_semantics=False,recovered_native_evidence=None):
    """Use the original verified procedural clock iff every state is sampled.

    This remains an archive-derived render. It neither claims that the new
    captures are the original pixels nor treats a sampled interval as a new
    historical checkpoint. Sparse-event courses must keep their distinct clock.
    """
    from film_timing_query import project_procedural_bound
    from engine.procedural_contract import load_bound
    course=Path(course).resolve();film=Path(film).resolve()
    bound=load_bound(course,media_path=film,require_media=True)
    timing=project_procedural_bound(bound)
    events=bound['events'];rows=plan['rows']
    source=bound['course']['evidence']
    payload=v.load(course.parent/'events.json')
    evidence=payload.get('nativeEvidence',{})
    recovery_sha=None
    if recovered_native_evidence is not None:
        from recover_native_source import recover_evidence
        v.require('nativeEvidence' not in payload,'recovery cannot override registered native evidence')
        evidence,_,recovery_sha=recover_evidence(course,Path(recovered_native_evidence))
    v.require(not plan.get('sourceTiming',{}).get('historicalRecoveryManifestSha256') or
              plan['sourceTiming']['historicalRecoveryManifestSha256']==recovery_sha,'source recovery manifest differs')
    v.require(bound['media_verified'] and bound['media_metrics_verified']
              and timing['fps']==plan['fps']==24 and timing['allSourceStepsSampled']
              and plan['storedMatrixFrames']==0 and plan['recipeOperations']==len(rows)==len(events)==len(timing['steps'])
              and evidence.get('archiveSha256')==plan['sourceArchiveSha256']==payload.get('sourceArchiveSha256')
              and evidence.get('registeredGlbSha256')==plan['sourceGLBSha256']
              and evidence.get('allCheckpointsByteExact') is True,'original native source clock is not fully bound')
    policy=plan.get('sourceTiming',{}).get('semanticPolicy')
    v.require(policy in (None,SOURCE_EVENT_LABEL_POLICY),'unknown source event label policy')
    use_labels=source_semantics or policy==SOURCE_EVENT_LABEL_POLICY
    v.require(use_labels or all('sourceEvent' not in row for row in rows),
              'source event label requires explicit source timing policy')
    result=copy.deepcopy(plan)
    result['sourceFrames']=timing['encodedFrameCount']
    for i,(row,event,span) in enumerate(zip(result['rows'],events,timing['steps'])):
        v.require(span['step']==event['index']==row['eventIndex']==i and row['state']==event.get('nativeStateIndex')==event.get('nativeRevision')==i+1
                  and row['committedMeshOperation'] is True
                  and row['nativeType']==event.get('nativeType')
                  and row['checkpointSha256']==event.get('checkpointSha256')
                  and span['sampleFrames']==[span['startFrame']]
                  and (i>0 or span['startFrame']==0),'original sampled event identity differs')
        row['sourceFrame']=span['startFrame']
        row['hold']=span['endFrame']-span['startFrame']
        if use_labels:row['sourceEvent']=source_event_label(event)
    result['chapters']=[]
    for i,ch in enumerate(bound['course']['chapters'],1):
        start,end=ch['steps']
        for row in result['rows'][start:end+1]:row['phase']=i
        result['chapters'].append({'phase':i,'sourceFrame':result['rows'][start]['sourceFrame'],'label':f'{i:02}'})
    result['sourceTiming']={'sourceCourseSha256':v.sha(course),'sourceEventsSha256':source['events']['sha256'],
                            'sourceTimelineSha256':source['timeline']['sha256'],'sourceFilmSha256':source['film']['sha256'],
                            'sourceFrames':timing['encodedFrameCount'],'sampledStates':len(events)}
    if recovery_sha:result['sourceTiming']['historicalRecoveryManifestSha256']=recovery_sha
    if use_labels:result['sourceTiming']['semanticPolicy']=SOURCE_EVENT_LABEL_POLICY
    return result


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path);parser.add_argument('root',type=Path)
    parser.add_argument('title');parser.add_argument('out',type=Path)
    parser.add_argument('--reference-archive',type=Path)
    parser.add_argument('--verify-reference-pacing',action='store_true')
    parser.add_argument('--source-course',type=Path);parser.add_argument('--source-film',type=Path)
    parser.add_argument('--verify-source-timing',action='store_true')
    parser.add_argument('--recovered-native-evidence',type=Path)
    a=parser.parse_args()
    v.require(a.recovered_native_evidence is None or (a.source_course is not None and a.source_film is not None),'recovered native evidence requires source timing')
    v.require(bool(a.source_course)==bool(a.source_film) and not (a.source_course and a.reference_archive),'source timing and reference pacing are distinct clocks')
    if a.verify_source_timing:
        v.require(a.source_course is not None,'source course/movie required')
        plan=v.load(a.out)
        v.require('sourceTiming' in plan and bind_source_timing(plan,a.source_course,a.source_film,recovered_native_evidence=a.recovered_native_evidence)==plan,'source timing differs from bound course')
        print('verified original sampled source clock')
    elif a.verify_reference_pacing:
        from archive_prefix_pacing import verify_reference_timing
        v.require(a.reference_archive is not None,'reference archive required for pacing verification')
        verify_reference_timing(a.archive,a.reference_archive,a.root if a.root.is_file() else a.root/'replay.json',v.load(a.out))
        print('verified reference prefix and teaching clocks')
    else:
        p=build(a.archive,a.root,a.title)
        if a.source_course is not None:p=bind_source_timing(p,a.source_course,a.source_film,source_semantics=True,recovered_native_evidence=a.recovered_native_evidence)
        if a.reference_archive is not None:
            from archive_prefix_pacing import prove_reference_prefix,with_reference_timing
            p=with_reference_timing(p,prove_reference_prefix(a.archive,a.reference_archive,a.root/'replay.json'))
        with a.out.open('x',encoding='utf-8') as f:json.dump(p,f,ensure_ascii=False,indent=2)
        print('steps',len(p['rows']),'anchors',sum(r['anchors']['active'] is not None for r in p['rows']),'seconds',p['sourceFrames']/24)
