"""Opt-in, live edit-mode evidence. Object mesh data can be stale during edits."""
import bmesh
import bpy

OPS = {"mesh.bevel", "mesh.inset", "mesh.extrude_region_move",
       "transform.resize", "transform.translate", "transform.rotate"}


def snapshot(op):
    if op not in OPS or bpy.context.mode != 'EDIT_MESH':
        return None
    meshes = []
    boundary = False
    selection = [0, 0, 0]
    for ob in bpy.context.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(ob.data)
        boundary |= any(e.is_boundary for e in bm.edges)
        ids = {v: i for i, v in enumerate(bm.verts)}
        coords = tuple(tuple(v.co) for v in bm.verts)
        edges = tuple(tuple(ids[v] for v in e.verts) for e in bm.edges)
        faces = tuple(tuple(ids[v] for v in f.verts) for f in bm.faces)
        meshes.append((ob.data.name, coords, edges, faces))
        for i, seq in enumerate((bm.verts, bm.edges, bm.faces)):
            selection[i] += sum(e.select and not e.hide for e in seq)
    return sorted(meshes), selection, boundary


def compare(before, after):
    if not before or not after:
        return None
    def counts(meshes):
        return [sum(len(m[i]) for m in meshes) for i in (1, 2, 3)]
    return dict(selected=before[1], boundary=before[2], before=counts(before[0]), after=counts(after[0]),
                changed=before[0] != after[0])
