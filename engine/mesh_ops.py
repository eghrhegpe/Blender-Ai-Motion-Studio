"""Blender edit operations. All selectors are resolved on the active local mesh."""
import bpy, bmesh, math
from mathutils import Vector
from mathutils.kdtree import KDTree

def center(item):
    if isinstance(item,bmesh.types.BMVert):return item.co.copy()
    if isinstance(item,bmesh.types.BMEdge):return (item.verts[0].co+item.verts[1].co)/2
    return item.calc_center_median()

def bounds(bm):
    # One pass over the vertices avoids six Python generators per selector call.
    lo=[float('inf')]*3;hi=[float('-inf')]*3
    for v in bm.verts:
        c=v.co;x=c.x
        if x<lo[0]:lo[0]=x
        if x>hi[0]:hi[0]=x
        y=c.y
        if y<lo[1]:lo[1]=y
        if y>hi[1]:hi[1]=y
        z=c.z
        if z<lo[2]:lo[2]=z
        if z>hi[2]:hi[2]=z
    return lo,hi

def nearest(bm, items, step, box=None):
    # A hint in [-1,1] is relative to the local bounding box. Callers resolving
    # several targets on the same mesh pass the shared box.
    lo,hi=box if box is not None else bounds(bm)
    near=step['near'] or (0,0,0)
    px=lo[0]+(hi[0]-lo[0])*(near[0]+1)/2
    py=lo[1]+(hi[1]-lo[1])*(near[1]+1)/2
    pz=lo[2]+(hi[2]-lo[2])*(near[2]+1)/2
    if step['axis']:
        k='XYZ'.index(step['axis'])
        items=[e for e in items if abs((e.verts[1].co-e.verts[0].co).normalized()[k])>.999]
    best=None;bestd=0.0
    for item in items:
        if isinstance(item,bmesh.types.BMVert):
            c=item.co;dx=c.x-px;dy=c.y-py;dz=c.z-pz
        elif isinstance(item,bmesh.types.BMEdge):
            a,b=item.verts[0].co,item.verts[1].co
            dx=(a.x+b.x)/2-px;dy=(a.y+b.y)/2-py;dz=(a.z+b.z)/2-pz
        else:
            c=item.calc_center_median();dx=c.x-px;dy=c.y-py;dz=c.z-pz
        d=dx*dx+dy*dy+dz*dz
        if best is None or d<bestd:best=item;bestd=d
    if best is None:raise ValueError('min() iterable argument is empty')
    return best

def trace(seed,ring,boundary=False):
    # Ring cuts cross opposite sides of quads. Loops continue through regular vertices.
    # boundary=True 也沿开放边界（裙腰/裙摆的三价顶点）继续整圈，用于选中裙摆环线。
    found={seed}
    todo=[seed]
    while todo:
        edge=todo.pop()
        if ring:
            adjacent=[other for face in edge.link_faces if len(face.verts)==4
                      for other in face.edges if not set(other.verts).intersection(edge.verts)]
        elif boundary:
            adjacent=[]
            for v in edge.verts:
                cand=[other for other in v.link_edges
                      if other is not edge and not set(other.link_faces).intersection(edge.link_faces)]
                if len(cand)==1:adjacent+=cand
        else:
            adjacent=[other for v in edge.verts if len(v.link_edges)==4
                      for other in v.link_edges if not set(other.link_faces).intersection(edge.link_faces)]
        for other in adjacent:
            if other not in found:
                todo.append(other)
                found.add(other)
    if len(found)<2:raise ValueError('No continuous strip at the requested edge')
    return found

def cut(bm,seed,cuts=1):
    strip=trace(seed,True)
    segs=[(e.verts[0].co.copy(),e.verts[1].co.copy()) for e in strip]
    orig=[v.co.copy() for v in bm.verts]
    bmesh.ops.subdivide_edges(bm,edges=list(strip),cuts=cuts,use_grid_fill=True)
    # 给每个新顶点标记它所在的原始条带边；跨不同条带边的新边就是环切环线
    parent={}
    for v in bm.verts:
        if any((v.co-o).length<1e-6 for o in orig):continue
        best=None
        for si,(A,B) in enumerate(segs):
            d=B-A;t=(v.co-A).dot(d)/d.length_squared
            if -.01<=t<=1.01:
                dist=((A+d*t)-v.co).length
                if best is None or dist<best[0]:best=(dist,si)
        if best is None or best[0]>1e-5:raise ValueError('Cut vertex is off the ring strip')
        parent[v]=best[1]
    counts={si:0 for si in range(len(segs))}
    for si in parent.values():counts[si]+=1
    edges=[e for e in bm.edges if e.verts[0] in parent and e.verts[1] in parent and parent[e.verts[0]]!=parent[e.verts[1]]]
    if len(parent)!=len(strip)*cuts or any(n!=cuts for n in counts.values()) or not edges:
        raise ValueError(f'Ring cut failed on {len(strip)} input edges')
    return edges

def polar_angle(dx,dy):
    # 极角统一到 (-π, π]，±180° 附近的点归到 +π（排最后），避免浮点噪声翻转周期选择的相位
    a=math.atan2(dy,dx)
    if a<0 and abs(a+math.pi)<1e-3:return math.pi
    return a

def boundary_loops(bm):
    # 开放边界：按顶点贪心连成闭合或开放边界链（不依赖坐标）
    edges=[e for e in bm.edges if e.is_boundary]
    if not edges:raise ValueError('Mesh has no boundary edges')
    adj={e:[] for e in edges}
    for v in bm.verts:
        be=[e for e in v.link_edges if e.is_boundary]
        if len(be)>2:raise ValueError('Boundary branches at a vertex; cannot form boundary loops')
        if len(be)==2:
            adj[be[0]].append(be[1]);adj[be[1]].append(be[0])
    seen=set();loops=[]
    for e in edges:
        if e in seen:continue
        group=[];todo=[e];seen.add(e)
        while todo:
            cur=todo.pop();group.append(cur)
            for nxt in adj[cur]:
                if nxt not in seen:seen.add(nxt);todo.append(nxt)
        loops.append(group)
    return loops

def structural_edges(bm,where,every=1):
    # 结构选择器：用拓扑关系（而非 near 坐标）取边集
    if where=='boundary-all':return {e for e in bm.edges if e.is_boundary}
    if where in ('boundary-top','boundary-bottom'):
        loops=boundary_loops(bm)
        levels=[]
        for group in loops:
            zs=[v.co.z for e in group for v in e.verts]
            levels.append((sum(zs)/len(zs),group))
        target=(max if where=='boundary-top' else min)(levels,key=lambda item:item[0])
        if sum(1 for z,_ in levels if abs(z-target[0])<=1e-6)>1:
            raise ValueError('Boundary loops tie on Z; use near to disambiguate')
        return set(target[1])
    if where=='open-chains':
        # 开放边环链：在四边形网格里沿「与当前边不共面」的续边追踪；
        # 闭合的环（如圆周纬线）被排除，剩下的开放链按边界端极角排序，可再每 N 条取 1 条。
        def qfaces(x):return {f for f in x.link_faces if len(f.verts)==4}
        def step(e,v):
            cur=e;curv=v;path=[];seen={e}
            while True:
                shared=qfaces(cur)
                cand=[f for f in curv.link_edges if f is not cur and not (qfaces(f)&shared)]
                if not cand:return path,True
                if len(cand)>1:raise ValueError('open-chains needs a quad grid (branch at vertex)')
                nxt=cand[0]
                if nxt in seen:return path,False
                seen.add(nxt);path.append(nxt);curv=nxt.other_vert(curv);cur=nxt
        done=set();chains=[]
        for e in bm.edges:
            if e in done:continue
            p0,o0=step(e,e.verts[0]);p1,o1=step(e,e.verts[1])
            done.add(e);done.update(p0);done.update(p1)
            if o0 and o1:
                chains.append({e,*p0,*p1})
        if not chains:raise ValueError('No open edge-loop chains in this mesh')
        rim_pts={v for e in bm.edges if e.is_boundary for v in e.verts}
        c=sum((v.co for v in rim_pts),Vector())/len(rim_pts)
        def rim_angle(chain):
            # 一圈封闭、一圈开口的网格（雨伞）每条链只有一个边界端点；两端都开口的筒
            # （裙子）有两个，取环向平均角，一端封闭时的行为保持不变。
            ends={v for e in chain for v in e.verts if any(f.is_boundary for f in v.link_edges)}
            if not ends:raise ValueError('Open chain needs a boundary endpoint')
            angs=[polar_angle(v.co.x-c.x,v.co.y-c.y) for v in ends]
            if len(angs)==1:return angs[0]
            return math.atan2(sum(math.sin(a) for a in angs),sum(math.cos(a) for a in angs))
        chains.sort(key=rim_angle)
        every=int(every or 1)
        if every>1:
            if len(chains)%every:raise ValueError(f'every {every} needs a multiple of {every} open chains, got {len(chains)}')
            chains=chains[::every]
        return {e for chain in chains for e in chain}
    raise ValueError('Unknown structural selector: '+str(where))

def edit(ob,step,previous):
    op,args=step['op'],step['args']
    mesh=bpy.ops.mesh
    if op=='TAB':
        bpy.ops.object.mode_set(mode='EDIT')
        mesh.select_mode(type='VERT')
        mesh.select_all(action='SELECT')
    if op=='VMODE':mesh.select_mode(type='VERT')
    if op=='DESEL':mesh.select_all(action='DESELECT')
    if op=='ALL':
        mesh.select_mode(type='VERT')
        mesh.select_all(action='SELECT')
    bm=bmesh.from_edit_mesh(ob.data)
    world=ob.matrix_world
    focus=None
    if op in ('VERT','EDGE','FACE','CUT','LOOP','RING','PRE','CLEAR'):
        mesh.select_mode(type=op if op in ('VERT','FACE') else 'EDGE')
        mesh.select_all(action='DESELECT')
        bm=bmesh.from_edit_mesh(ob.data)
    if op in ('FLOOP','FADD'):
        mesh.select_mode(type='FACE')
        if op=='FLOOP':mesh.select_all(action='DESELECT')
        bm=bmesh.from_edit_mesh(ob.data)
    if op in ('VERT','EDGE','FACE','CUT','LOOP','RING'):
        if step.get('where'):
            chosen=structural_edges(bm,step['where'],step.get('every',1))
            mid=sum((center(e) for e in chosen),Vector())/len(chosen)
            pts=[center(e) for e in chosen]
            # 点击涟漪锚点：优先取朝向当前相机方位（view[0]）的真实边中点，无视角时取确定性最外端
            view=step.get('view')
            if view:
                az=math.radians(float(view[0]))
                best=max(pts,key=lambda p:(p.x*math.cos(az)+p.y*math.sin(az),p.z,p.x,p.y))
            else:
                best=max(pts,key=lambda p:((p-mid).length_squared,p.x,p.y,p.z))
            focus=world@best
        elif op=='FACE':
            bm.normal_update()
            normal=step['normal'] or '+Z'
            k='XYZ'.index(normal[-1])
            sign=-1 if normal.startswith('-') else 1
            thr=step.get('normal_tol',.999)
            faces=[f for f in bm.faces if f.normal[k]*sign>thr]
            if not faces:raise ValueError('No face matches normal filter')
            near=step['near']
            targets=near if near and isinstance(near[0],list) else [near]
            box=bounds(bm)
            picked=[]
            for t in targets:
                sub=dict(step);sub['near']=t
                f=nearest(bm,faces,sub,box) if t else max(faces,key=lambda f:sign*center(f)[k])
                if f not in picked:picked.append(f)
            bm.faces.active=picked[0]
            chosen=picked
            if near:
                # near is both the face selector and the click point on that face.
                lo,hi=box
                hint=Vector([lo[a]+(hi[a]-lo[a])*(targets[0][a]+1)/2 for a in range(3)])
                face=picked[0];n=face.normal
                p=hint-n*n.dot(hint-center(face))
                if all((l.link_loop_next.vert.co-l.vert.co).cross(p-l.vert.co).dot(n)>=-1e-6 for l in face.loops):
                    focus=world@p
                else:
                    focus=world@center(face)
            else:
                focus=world@center(picked[0])
        else:
            near=step['near']
            targets=near if near and isinstance(near[0],list) else [near]
            if len(targets)>1 and op not in ('VERT','EDGE'):raise ValueError('Multiple near targets need VERT or EDGE')
            picked=[];box=bounds(bm)
            for t in targets:
                sub=dict(step);sub['near']=t
                picked.append(nearest(bm,bm.verts if op=='VERT' else bm.edges,sub,box))
            item=picked[0]
            seed=world@center(item)
            chosen=cut(bm,item,step.get('cuts',1)) if op=='CUT' else trace(item,True) if op=='RING' else trace(item,False,step.get('boundary',False)) if op=='LOOP' else set(picked)
            focus=world@center(picked[0]) if len(picked)>1 else seed
        for elem in chosen:elem.select_set(True)
        bm.select_history.add(next(iter(chosen)))
    if op in ('FLOOP','FADD'):
        faces=list(bm.faces)
        item=nearest(bm,faces,step)
        band={item};todo=[item]
        while todo:
            f=todo.pop()
            for e in f.edges:
                if abs(e.verts[0].co.z-e.verts[1].co.z)>1e-9 and abs(e.verts[0].co.z-e.verts[1].co.z)>.5*(e.verts[0].co-e.verts[1].co).length:
                    for g in e.link_faces:
                        if g not in band:band.add(g);todo.append(g)
        for f in band:f.select_set(True)
        bm.faces.active=item
        focus=world@center(item)
    if op=='BOUNDARY':
        faces=[f for f in bm.faces if f.select]
        if len(faces)!=1:raise ValueError('BOUNDARY expects a single selected face')
        perimeter=list(faces[0].edges)
        focus=world@center(nearest(bm,perimeter,step))
        mesh.select_mode(type='EDGE')
        if set(e for e in bm.edges if e.select)!=set(perimeter):raise ValueError('Selection conversion failed')
    if op=='BEVEL':
        vertex=len(args)==3 and args[2]=='VERT'
        if max(abs(s-1) for s in ob.scale)>1e-5:raise ValueError('Use APPLY before bevel')
        if vertex:
            if not bpy.context.tool_settings.mesh_select_mode[0]:raise ValueError('Select vertex mode before BEVEL VERT')
            selected=[v for v in bm.verts if v.select]
            if not selected:raise ValueError('Select vertices before BEVEL VERT')
            focus=world@nearest(bm,selected,step).co
            before=len(bm.verts)
            mesh.bevel(offset=float(args[0]),segments=int(args[1]),profile=.5,affect='VERTICES')
            if len(bm.verts)<=before:raise ValueError('Vertex bevel produced no vertices')
        else:
            selected=[e for e in bm.edges if e.select]
            if not selected:raise ValueError('Select edges before BEVEL')
            focus=world@center(nearest(bm,selected,step)) if step['near'] or not previous.get('target') else Vector(previous['target'])
            before=len(bm.faces)
            mesh.bevel(offset=float(args[0]),segments=int(args[1]),profile=.5,affect='EDGES')
            if len(bm.faces)<=before:raise ValueError('Bevel produced no faces')
    if op=='SUBDIVIDE':
        if not bpy.context.tool_settings.mesh_select_mode[1]:raise ValueError('Select edge mode before SUBDIVIDE')
        picked=[e for e in bm.edges if e.select]
        if not picked:raise ValueError('Select edges before SUBDIVIDE')
        focus=world@center(picked[0])
        before=len(bm.verts)
        bmesh.update_edit_mesh(ob.data)
        mesh.subdivide(number_cuts=int(args[0]),smoothness=0.0)
        bm=bmesh.from_edit_mesh(ob.data)
        if len(bm.verts)<=before:raise ValueError('SUBDIVIDE produced no vertices')
    if op=='CLEAR' and previous.get('target'):focus=Vector(previous['target'])
    if op=='CHECKER':
        # 间隔式弃选：按绕中心的极角排序后每 n 个留 1 个（默认 n=2，交替保留）
        n=int(args[0]) if args else 2
        selected=[v for v in bm.verts if v.select]
        if len(selected)<n or len(selected)%n:raise ValueError(f'Select a multiple of {n} vertices before CHECKER')
        c=sum((v.co for v in selected),Vector())/len(selected)
        selected.sort(key=lambda v:polar_angle(v.co.x-c.x,v.co.y-c.y))
        stride=int(args[0]) if args else 2
        if args:
            # Explicit spacing only on a complete connected closed ring; never
            # infer a topology pattern from disconnected selections.
            chosen=set(selected)
            neighbors={v:{e.other_vert(v) for e in v.link_edges if e.other_vert(v) in chosen} for v in selected}
            if len(selected)%stride or any(len(x)!=2 for x in neighbors.values()):
                raise ValueError('CHECKER stride needs a closed ring with a divisible vertex count')
            seen=set();todo=[selected[0]]
            while todo:
                v=todo.pop()
                if v in seen:continue
                seen.add(v);todo.extend(neighbors[v]-seen)
            if seen!=chosen:raise ValueError('CHECKER stride needs one connected ring')
        keep=set(selected[::stride])
        for v in selected:v.select_set(v in keep)
        bm.select_flush_mode()
        focus=world@c
    if op=='DEL':
        mesh.select_mode(type='FACE')
        bm=bmesh.from_edit_mesh(ob.data)
        faces=[f for f in bm.faces if f.select]
        if not faces:raise ValueError('Select faces before DEL')
        focus=world@(sum((center(f) for f in faces),Vector())/len(faces))
        bmesh.update_edit_mesh(ob.data)
        mesh.delete(type='FACE')
        bm=bmesh.from_edit_mesh(ob.data)
    if op=='I':mesh.inset(thickness=float(args[0]),depth=0,use_even_offset=True)
    if op=='E':
        delta=Vector([float(args[1]) if k==args[0] else 0 for k in 'XYZ'])
        mesh.extrude_region_move(TRANSFORM_OT_translate={'value':tuple(delta)})
    if op=='SPIN':
        selected=[v for v in bm.verts if v.select]
        if not selected:raise ValueError('Select a profile ring before SPIN')
        focus=world@(sum((v.co for v in selected),Vector())/len(selected))
        axis=Vector([1.0 if k==args[5] else 0.0 for k in 'XYZ'])
        result=bpy.ops.mesh.spin(steps=int(args[1]),angle=math.radians(float(args[0])),
                                 center=tuple(float(x) for x in args[2:5]),axis=axis,
                                 dupli=False,use_auto_merge=False)
        if result!={'FINISHED'}:raise ValueError('Blender Spin did not finish')
    if op in ('G','S','R'):
        val=float(args[-1]);axis=args[0] if len(args)>1 else None
        pivot=bpy.context.scene.cursor.location.copy() if bpy.context.scene.tool_settings.transform_pivot_point=='CURSOR' else None
        over=dict(center_override=pivot) if pivot is not None else {}
        if op=='G':bpy.ops.transform.translate(value=[val if axis==k else 0 for k in 'XYZ'])
        elif op=='S':bpy.ops.transform.resize(value=[val if (axis is None or k in axis) else 1 for k in 'XYZ'],**over)
        # Explicit axis constraint keeps signed global rotation deterministic in background Blender.
        else:bpy.ops.transform.rotate(value=math.radians(val),orient_axis=axis,orient_type='GLOBAL',constraint_axis=tuple(k==axis for k in 'XYZ'),**over)
    if op=='DUPE':
        mesh.select_mode(type='EDGE')
        bm=bmesh.from_edit_mesh(ob.data)
        picked=[e for e in bm.edges if e.select]
        if not picked:raise ValueError('Select edges before DUPE')
        verts={v for e in picked for v in e.verts}
        res=bmesh.ops.duplicate(bm,geom=list(verts)+picked)
        new=[g for g in res['geom'] if isinstance(g,(bmesh.types.BMVert,bmesh.types.BMEdge))]
        for e in picked:e.select_set(False)
        for v in verts:v.select_set(False)
        for g in new:g.select_set(True)
        bm.select_flush_mode()
        focus=world@(sum((center(e) for e in picked),Vector())/len(picked))
    if op=='SEP':
        if ob.mode!='EDIT':raise ValueError('SEP needs Edit Mode')
        mesh.select_mode(type='EDGE')
        bm=bmesh.from_edit_mesh(ob.data)
        if not any(e.select for e in bm.edges):raise ValueError('Select edges before SEP')
        bmesh.update_edit_mesh(ob.data)
        mesh.separate(type='SELECTED')
        bm=bmesh.from_edit_mesh(ob.data)
        focus=None
    if op=='TS':
        picked=[v for v in bm.verts if v.select] or list({v for e in bm.edges if e.select for v in e.verts})
        if not picked:raise ValueError('Select vertices before TS')
        focus=world@(sum((v.co for v in picked),Vector())/len(picked))
        bmesh.update_edit_mesh(ob.data)
        bpy.ops.transform.tosphere(value=float(args[0]))
        bm=bmesh.from_edit_mesh(ob.data)
    if op=='CREASE':
        picked=[e for e in bm.edges if e.select]
        if not picked:raise ValueError('Select edges before CREASE')
        focus=world@(sum((center(e) for e in picked),Vector())/len(picked))
        bmesh.update_edit_mesh(ob.data)
        bpy.ops.transform.edge_crease(value=float(args[0]))
        bm=bmesh.from_edit_mesh(ob.data)
    if op=='PG':
        axis,delta,r=args[0],float(args[1]),float(args[2])
        k='XYZ'.index(axis)
        picked=[v for v in bm.verts if v.select] or list({v for e in bm.edges if e.select for v in e.verts})
        if not picked:raise ValueError('Select vertices before PG')
        pivot=sum((v.co for v in picked),Vector())/len(picked)
        tree=KDTree(len(picked))
        for j,v in enumerate(picked):tree.insert(v.co,j)
        tree.balance()
        moved={}
        for v in bm.verts:
            _,_,dist=tree.find(v.co)
            if dist<1e-9:w=1.
            elif dist>=r:continue
            else:
                x=dist/r;w=1-3*x*x+2*x*x*x
            if w>0:
                co=v.co.copy();co[k]+=delta*w;moved[v]=co
        for v,co in moved.items():v.co=co
        focus=world@pivot
    if op=='PGF':
        # 比例编辑法向推挤：与 PG 共用一套 KDTree + smoothstep 权重，只把位移方向从固定轴
        # 换成顶点法向。按键对应 Blender 原生 Shrink/Fatten（Alt+S）配比例编辑（O），
        # 所以用径向（没有原生按键）就无法在课程里复现同一动作。
        delta,r=float(args[0]),float(args[1])
        picked=[v for v in bm.verts if v.select] or list({v for e in bm.edges if e.select for v in e.verts})
        if not picked:raise ValueError('Select vertices before PGF')
        pivot=sum((v.co for v in picked),Vector())/len(picked)
        bm.normal_update()
        tree=KDTree(len(picked))
        for j,v in enumerate(picked):tree.insert(v.co,j)
        tree.balance()
        moved={}
        for v in bm.verts:
            _,_,dist=tree.find(v.co)
            if dist<1e-9:w=1.
            elif dist>=r:continue
            else:
                x=dist/r;w=1-3*x*x+2*x*x*x
            if w>0:
                n=v.normal.copy()
                if n.length<1e-9:continue
                co=v.co.copy();co+=n.normalized()*delta*w;moved[v]=co
        for v,co in moved.items():v.co=co
        focus=world@pivot
    if op=='PS':
        # 比例编辑（O）：选中部分按系数缩放，影响半径内其余顶点按平滑衰减跟随
        s,r=float(args[0]),float(args[1])
        picked=[v for v in bm.verts if v.select]
        if not picked:raise ValueError('Select vertices before PS')
        pivot=sum((v.co for v in picked),Vector())/len(picked)
        tree=KDTree(len(picked))
        for j,v in enumerate(picked):tree.insert(v.co,j)
        tree.balance()
        moved={}
        for v in bm.verts:
            _,_,dist=tree.find(v.co)
            if dist<1e-9:w=1.
            elif dist>=r:continue
            else:
                x=dist/r;w=1-3*x*x+2*x*x*x
            if w>0:moved[v]=v.co+(v.co-pivot)*(s-1)*w
        for v,co in moved.items():v.co=co
        focus=world@pivot
    if op=='SOFT':
        val=float(args[2]);axis=args[1];radius=float(args[3])
        if not any(v.select for v in bm.verts):raise ValueError('Select vertices before SOFT')
        bpy.ops.transform.resize(value=[val if axis==k else 1 for k in 'XYZ'],
            use_proportional_edit=True,proportional_edit_falloff='SMOOTH',proportional_size=radius)
    if op in ('ECREASE','VCREASE'):
        val=float(args[0] if args else 1)
        if op=='ECREASE':
            if not any(e.select for e in bm.edges):raise ValueError('Select edges before ECREASE')
            if not bm.edges.layers.float.get('crease_edge'):bm.edges.layers.float.new('crease_edge')
            bm=bmesh.from_edit_mesh(ob.data)
            layer=bm.edges.layers.float['crease_edge']
            for e in bm.edges:
                if e.select:e[layer]=val
            picked=[e for e in bm.edges if e.select]
        else:
            if not any(v.select for v in bm.verts):raise ValueError('Select vertices before VCREASE')
            if not bm.verts.layers.float.get('crease_vert'):bm.verts.layers.float.new('crease_vert')
            bm=bmesh.from_edit_mesh(ob.data)
            layer=bm.verts.layers.float['crease_vert']
            for v in bm.verts:
                if v.select:v[layer]=val
            picked=[v for v in bm.verts if v.select]
        focus=world@(sum((center(x) for x in picked),Vector())/len(picked))
    if op=='FILL':
        if ob.mode!='EDIT':raise ValueError('FILL needs Edit Mode')
        mesh.select_mode(type='EDGE')
        bm=bmesh.from_edit_mesh(ob.data)
        picked=[e for e in bm.edges if e.select]
        if not picked or any(not e.is_boundary for e in picked):raise ValueError('Select a closed boundary loop before FILL')
        verts={v for e in picked for v in e.verts}
        degree={v:0 for v in verts}
        for e in picked:
            for v in e.verts:degree[v]+=1
        seen=set();todo=[next(iter(verts))] if verts else []
        while todo:
            v=todo.pop()
            if v in seen:continue
            seen.add(v)
            for e in picked:
                if v in e.verts:
                    other=e.other_vert(v)
                    if other not in seen:todo.append(other)
        if len(picked)!=len(verts) or any(n!=2 for n in degree.values()) or len(seen)!=len(verts):
            raise ValueError('Select a closed boundary loop before FILL')
        focus=world@(sum((center(e) for e in picked),Vector())/len(picked))
        bm.select_flush_mode();bmesh.update_edit_mesh(ob.data)
        before=len(bm.faces)
        mesh.edge_face_add()
        bm=bmesh.from_edit_mesh(ob.data)
        if len(bm.faces)<=before:raise ValueError('FILL produced no face')
    if op=='DELETE_FACE':
        if ob.mode!='EDIT':raise ValueError('DELETE_FACE needs Edit Mode')
        mesh.select_mode(type='FACE')
        bm=bmesh.from_edit_mesh(ob.data)
        faces=[f for f in bm.faces if f.select]
        if not faces:raise ValueError('Select faces before DELETE_FACE')
        focus=world@(sum((center(f) for f in faces),Vector())/len(faces))
        ring=set(e for f in faces for e in f.edges)
        bmesh.ops.delete(bm,geom=faces,context='FACES_ONLY')
        # 多面选区：相邻面之间的公共边删除后不再属于任何面，会成为悬空边，必须一并清掉
        for e in list(ring):
            if not e.is_valid:
                ring.discard(e)
            elif not e.link_faces:
                ring.discard(e)
                bm.edges.remove(e)
        for e in bm.edges:e.select_set(e in ring)
        bm.select_flush_mode();bmesh.update_edit_mesh(ob.data)
        mesh.select_mode(type='EDGE')
    if op=='BRIDGE':
        if ob.mode!='EDIT':raise ValueError('BRIDGE needs Edit Mode')
        mesh.select_mode(type='EDGE')
        bm=bmesh.from_edit_mesh(ob.data)
        picked=[e for e in bm.edges if e.select]
        if not picked:raise ValueError('Select two closed boundary loops before BRIDGE')
        if any(not e.is_boundary for e in picked):raise ValueError('BRIDGE needs boundary edges only')
        loops=[];seen=set()
        for start in picked:
            if start in seen:continue
            group=[start];seen.add(start);todo=[start]
            while todo:
                e=todo.pop()
                for v in e.verts:
                    for nxt in v.link_edges:
                        if nxt.is_boundary and nxt.select and nxt not in seen:
                            seen.add(nxt);group.append(nxt);todo.append(nxt)
            loops.append(group)
        if len(loops)!=2:raise ValueError(f'BRIDGE needs exactly two boundary loops, got {len(loops)}')
        for loop in loops:
            if len(loop)!=len({v for e in loop for v in e.verts}):raise ValueError('Select closed boundary loops before BRIDGE')
        if len(loops[0])!=len(loops[1]):
            raise ValueError(f'BRIDGE loops must have equal edge counts, got {len(loops[0])} and {len(loops[1])}')
        focus=world@(sum((center(e) for e in picked),Vector())/len(picked))
        before=len(bm.faces)
        res=bmesh.ops.bridge_loops(bm,edges=picked)
        new=[f for f in res.get('faces',[]) if isinstance(f,bmesh.types.BMFace)]
        if len(new)!=len(loops[0]) or len(bm.faces)-before!=len(loops[0]):
            raise ValueError('BRIDGE did not create the expected faces')
        bm.normal_update()
        def conflicts():
            # 绕序冲突：相邻面同向遍历同一条边（翻转面或不可定向曲面都会触发）
            bm.verts.index_update();inc={}
            for f in bm.faces:
                vs=[v.index for v in f.verts]
                for i in range(len(vs)):
                    x,y=vs[i],vs[(i+1)%len(vs)]
                    inc.setdefault((x,y) if x<y else (y,x),[]).append(1 if x<y else -1)
            return sum(1 for d in inc.values() if len(d)==2 and d[0]==d[1])
        if conflicts():
            bmesh.ops.reverse_faces(bm,faces=new)
            bm.normal_update()
            if conflicts():
                raise ValueError('BRIDGE produced a non-orientable surface: turn the arm end back to face the wall before bridging')
        newset=set(new)
        newedges={e for f in newset for e in f.edges}
        newverts={v for f in newset for v in f.verts}
        for f in bm.faces:f.select_set(f in newset)
        for e in bm.edges:e.select_set(e in newedges)
        for v in bm.verts:v.select_set(v in newverts)
        bm.select_flush_mode();bmesh.update_edit_mesh(ob.data)
        mesh.select_mode(type='FACE')
    if op=='MAT':
        # 把选中的面指定到指定材质槽
        slot=int(args[0])
        faces=[f for f in bm.faces if f.select]
        if not faces:
            faces=[f for f in bm.faces if all(v.select for v in f.verts) and any(v.select for v in f.verts)]
        if not faces:raise ValueError('Select faces before MAT')
        for f in faces:f.material_index=slot
        focus=world@(sum((center(f) for f in faces),Vector())/len(faces))
    if op=='SPLIT':
        if ob.mode!='EDIT':raise ValueError('SPLIT needs Edit Mode')
        chosen={f for f in bm.faces if any(e.select for e in f.edges)}
        if not chosen:raise ValueError('Select the band loop before SPLIT')
        for f in bm.faces:f.select_set(f in chosen)
        for e in bm.edges:e.select_set(any(f in chosen for f in e.link_faces) and all(f in chosen for f in e.link_faces))
        for v in bm.verts:v.select_set(any(f in chosen for f in v.link_faces))
        mesh.select_mode(type='FACE')
        bmesh.update_edit_mesh(ob.data)
        mesh.separate(type='SELECTED')
        bpy.ops.object.mode_set(mode='OBJECT')
        me=ob.data
        verts=[world@v.co for v in me.vertices]
        return dict(mode='VERT',target=None,v=[list(v) for v in verts],
                    e=[[*e.vertices] for e in me.edges],f=[[*p.vertices] for p in me.polygons],sel=[[],[],[]])
    bm=bmesh.from_edit_mesh(ob.data)
    bm.normal_update()
    for seq in [bm.verts,bm.edges,bm.faces]:seq.index_update()
    bmesh.update_edit_mesh(ob.data)
    ob.update_from_editmode()
    verts=[world@v.co for v in bm.verts]
    mode=next(k for k,b in zip(('VERT','EDGE','FACE'),bpy.context.tool_settings.mesh_select_mode) if b)
    rec=dict(mode=mode,target=list(focus) if focus is not None else None,
             v=[list(v) for v in verts],e=[[v.index for v in e.verts] for e in bm.edges],
             f=[[v.index for v in f.verts] for f in bm.faces],
             sel=[[x.index for x in seq if x.select] for seq in (bm.verts,bm.edges,bm.faces)])
    if op in ('BEVEL','I','E','G','S','R','PS','SOFT','TS','PG','PGF'):
        if op in ('G','S','R','PS','SOFT','TS','PG','PGF') and previous and len(previous['v'])==len(verts):
            origins=[Vector(v) for v in previous['v']]
        else:
            tree=KDTree(len(previous['v']))
            for j,v in enumerate(previous['v']):tree.insert(Vector(v),j)
            tree.balance()
            origins=[tree.find(v)[0] for v in verts]
        if op=='E':
            origins=verts.copy()
            for j in rec['sel'][0]:origins[j]=verts[j]-delta
        rec['origins']=[list(v) for v in origins]
        ob.data.calc_loop_triangles()
        rec['triangles']=[j for tri in ob.data.loop_triangles for j in tri.vertices]
        if not rec['triangles'] and not rec['f']:
            # 线框网格没有面：export 以「每个顶点重复 3 次」的退化三角形写 mesh.json
            rec['triangles']=[j for j in range(len(verts)) for _ in range(3)]
    return rec
