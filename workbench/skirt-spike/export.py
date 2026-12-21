import sys, bpy, json, bmesh, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from scene import *
bpy.ops.wm.read_factory_settings(use_empty=True)
ops = bpy.ops
topology = {}
states = []
ob = None
VIEWS = []

def snap(tag=''):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    eo = ob.evaluated_get(dg); me = eo.to_mesh(); me.calc_loop_triangles()
    P = []
    for t in me.loop_triangles:
        for k in t.vertices:
            v = me.vertices[k]; co = ob.matrix_world @ v.co
            n = list(v.normal) if t.use_smooth else list(t.normal)
            P.append([co.x, co.y, co.z, n[0], n[1], n[2]])
    eo.to_mesh_clear()
    states.append(dict(tag=tag, tris=P))
    print('  snap', tag, 'tris', len(P) // 3, flush=True)

def record(i, mode, view):
    bm = bmesh.from_edit_mesh(ob.data)
    for seq in (bm.verts, bm.edges, bm.faces): seq.index_update()
    rec = dict(v=[[v.co.x, v.co.y, v.co.z] for v in bm.verts],
               e=[[v.index for v in e.verts] for e in bm.edges],
               f=[[v.index for v in f.verts] for f in bm.faces],
               sel=[[x.index for x in seq if x.select] for seq in (bm.verts, bm.edges, bm.faces)],
               mode=mode, view=view)
    topology[str(i)] = rec
    print(' ', S[i]['op'], 'v/e/f', len(rec['v']), len(rec['e']), len(rec['f']),
          'sel', [len(x) for x in rec['sel']], 'mode', mode, 'view', view, flush=True)

def edit_mesh(): return bmesh.from_edit_mesh(ob.data)
def commit(bm):
    bm.normal_update(); bmesh.update_edit_mesh(ob.data)

def selected_verts_scale(bm, val):
    vs = [v for v in bm.verts if v.select]
    c = sum((v.co for v in vs), vs[0].co * 0) / len(vs)
    for v in vs:
        v.co = c + (v.co - c) * val
    return c, len(vs)

view = 'PERSP'
for i, st in enumerate(S):
    op = st['op']; args = st['args']
    if op == 'CIR':
        bpy.ops.mesh.primitive_circle_add(vertices=int(args[0]), radius=float(args[1]),
                                          fill_type='NOTHING', location=(0, 0, 0))
        ob = bpy.context.object; ob.name = st['name'] or '裙子'
        print('circle verts', len(ob.data.vertices), 'radius', round(max(v.co.x for v in ob.data.vertices), 4), flush=True)
    elif op in ('TOP', 'FRONT'):
        view = 'TOP' if op == 'TOP' else 'FRONT'
    elif op == 'TAB':
        ops.object.mode_set(mode='EDIT'); ops.mesh.select_mode(type='VERT'); ops.mesh.select_all(action='SELECT')
    elif op == 'VERT':
        ops.mesh.select_mode(type='VERT')
    elif op == 'CHECKER':
        bm = edit_mesh()
        ring = sorted([v for v in bm.verts if v.select], key=lambda v: math.atan2(v.co.y, v.co.x))
        for k, v in enumerate(ring):
            v.select_set(k % 2 == 0)
        bm.select_flush_mode(); commit(bm)
        print('  checker kept', sum(v.select for v in bm.verts), 'of', len(bm.verts), flush=True)
    elif op in ('SIN', 'SOUT'):
        bm = edit_mesh(); c, n = selected_verts_scale(bm, float(args[0])); commit(bm)
        r = [math.hypot(v.co.x, v.co.y) for v in bm.verts]
        print('  %s x%s on %d verts, pivot %s, radius min/max %.4f / %.4f, z %.3f..%.3f' %
              (op, args[0], n, [round(x, 4) for x in c], min(r), max(r), min(v.co.z for v in bm.verts), max(v.co.z for v in bm.verts)), flush=True)
    elif op == 'ALL':
        bm = edit_mesh()
        for v in bm.verts: v.select_set(True)
        bm.select_flush_mode(); commit(bm)
    elif op == 'EXT':
        bm = edit_mesh()
        geom = bmesh.ops.extrude_edge_only(bm, edges=[e for e in bm.edges if e.select])
        nv = [g for g in geom['geom'] if isinstance(g, bmesh.types.BMVert)]
        ne = [g for g in geom['geom'] if isinstance(g, bmesh.types.BMEdge)]
        nf = [g for g in geom['geom'] if isinstance(g, bmesh.types.BMFace)]
        bm.verts.ensure_lookup_table(); bm.edges.ensure_lookup_table(); bm.faces.ensure_lookup_table()
        nvs = set(nv)
        for v in bm.verts: v.select_set(v in nvs)
        for e in bm.edges: e.select_set(False)
        for f in bm.faces: f.select_set(False)
        bm.verts.ensure_lookup_table()
        for v in bm.verts: v.select_set(v in nvs)
        bm.select_flush_mode()
        val = float(args[1]); dv = [val if a == args[0] else 0.0 for a in 'XYZ']
        for v in nv:
            v.co.x += dv[0]; v.co.y += dv[1]; v.co.z += dv[2]
        commit(bm)
        print('  after select flush: v/e/f sel',
              sum(v.select for v in bm.verts), sum(e.select for e in bm.edges), sum(f.select for f in bm.faces), flush=True)
        print('  extrude new verts', len(nv), 'new faces', len(nf), 'z levels', sorted(set(round(v.co.z, 3) for v in bm.verts)), flush=True)
    else:
        raise SystemExit('unknown op ' + op)
    snap(f'{i}:{op}')
    if ob.mode == 'EDIT':
        bm = edit_mesh()
        mode = 'VERT' if bpy.context.tool_settings.mesh_select_mode[0] else 'EDGE'
        record(i, mode, view)
bpy.context.view_layer.update()
(out / 'mesh.json').write_text(json.dumps(dict(states=states, topo=topology)), encoding='utf8')
ops.wm.save_as_mainfile(filepath=str(out / 'model.blend'))
print('saved', out, flush=True)