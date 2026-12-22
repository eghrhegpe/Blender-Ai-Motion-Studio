"""Independent pose quality for this frozen fitted skirt, not physical garment QA."""
from math import atan2, cos, degrees, radians, sin
from mathutils import Vector
import bpy

from fit_verify import MAIN, WAIST, capture as capture_fit

# Exploratory visual budget, not calibrated material failure limits.
WARN = dict(edge_stretch=1.25, edge_compress=.75, area_expand=1.45,
            area_compress=.65, meridian_twist_deg=25.)
POS_EPS = 2e-6
FABRICATION = {"SUBSURF", "SOLIDIFY", "BEVEL"}
DEFORM = {"ARMATURE", "CAST", "CURVE", "DISPLACE", "HOOK", "LAPLACIANDEFORM",
          "LATTICE", "MESH_DEFORM", "SHRINKWRAP", "SIMPLE_DEFORM", "SMOOTH",
          "CORRECTIVE_SMOOTH", "SURFACE_DEFORM", "WARP", "WAVE", "NODES"}


def _cage(obj):
    mods = list(obj.modifiers)
    saved = [m.show_viewport for m in mods]
    first = next((i for i, m in enumerate(mods) if m.type in FABRICATION), len(mods))
    late = [m.name for m in mods[first:] if m.show_viewport and m.type in DEFORM]
    try:
        for m in mods[first:]:
            m.show_viewport = False
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(dg)
        mesh = ev.to_mesh()
        try:
            faces = [list(p.vertices) for p in mesh.polygons]
            points = [list(ev.matrix_world @ v.co) for v in mesh.vertices]
            edges = [list(sorted(e.vertices)) for e in mesh.edges]
            materials = [m.name if m else None for m in mesh.materials]
            polygon_slots = [materials[p.material_index] if materials else None
                             for p in mesh.polygons]
            return dict(points=points, edges=sorted(edges), faces=faces,
                        material_faces=polygon_slots, late_deform=late)
        finally:
            ev.to_mesh_clear()
    finally:
        for m, enabled in zip(mods, saved, strict=True):
            m.show_viewport = enabled
        bpy.context.view_layer.update()


def capture():
    fit = capture_fit()
    cages = {name: _cage(bpy.context.scene.objects[name]) for name in (MAIN, WAIST)}
    parts = {}
    for name, cage in cages.items():
        source = fit[name]
        parts[name] = dict(cage, top=source["top"], bottom=source["bottom"],
                           crease=source["crease"], world_layer_m=source["world_pair_separation_m"],
                           fabrication=[m for m in source["modifiers"] if m[0] in FABRICATION],
                           pairs=source["solid"]["paired_vertices"])
    return dict(parts=parts, material_props=fit["materials"], shared_navy=fit["shared_navy"])


def _percentile(values, fraction):
    ordered = sorted(values)
    return ordered[round((len(ordered)-1)*fraction)] if ordered else None


def _ratio(old, current, eps):
    if any(x <= eps for x in old):
        raise ValueError("degenerate standing edge/triangle in quality baseline")
    values = [y/x for x,y in zip(old, current, strict=True)]
    return dict(min=min(values), p05=_percentile(values, .05),
                p95=_percentile(values, .95), max=max(values))


def _phase(points, indices, center):
    # Original angular order follows vertex identity, so a rotating pleat train
    # cannot pass simply by re-sorting the posed vertices and counting extrema.
    rs = [(points[i]-center).xy.length for i in indices]
    n = len(rs)
    return [1 if r > max(rs[k-1], rs[(k+1)%n]) + POS_EPS else
            -1 if r < min(rs[k-1], rs[(k+1)%n]) - POS_EPS else 0
            for k,r in enumerate(rs)]


def phase_signature(baseline):
    """World azimuth of the neutral hem crests, by original control-point identity."""
    part = baseline["parts"][MAIN]
    points = [Vector(p) for p in part["points"]]
    center = sum((points[i] for i in part["top"]), Vector((0, 0, 0))) / len(part["top"])
    ids = sorted(part["bottom"], key=lambda i: atan2(points[i].y-center.y, points[i].x-center.x))
    phases = _phase(points, ids, center)
    return [round(degrees(atan2(points[i].y-center.y, points[i].x-center.x)), 3)
            for i, phase in zip(ids, phases, strict=True) if phase == 1]


def _area(points, face):
    # Frozen vertex fan measures the same cage triangles in both snapshots;
    # not the topology of the final evaluated surface.
    a = points[face[0]]
    return [(points[i]-a).cross(points[j]-a).length/2
            for i,j in zip(face[1:-1],face[2:])]


def measure(baseline):
    now = capture()
    present, flags, readings = {}, {}, {}
    flags["material_props_preserved"] = (now["shared_navy"] and
        now["material_props"] == baseline["material_props"])
    for key, cur in now["parts"].items():
        old = baseline["parts"][key]
        flags[f"{key}_cage_correspondence"] = (cur["faces"] == old["faces"] and
            cur["edges"] == old["edges"] and len(cur["points"]) == len(old["points"])
            and not cur["late_deform"])
        flags[f"{key}_materials_crease_fabrication"] = all(cur[k] == old[k] for k in
            ("material_faces","crease","fabrication","pairs"))
        readings[f"{key}_world_layer_pair_m"] = cur["world_layer_m"]
        thick = .002 if key == MAIN else .004
        flags[f"{key}_solidify_layer_pair_preserved"] = all(abs(t-thick)<=POS_EPS
            for t in cur["world_layer_m"])
        present[key] = ([Vector(p) for p in old["points"]], [Vector(p) for p in cur["points"]])
    if not all(flags[f"{name}_cage_correspondence"] for name in (MAIN,WAIST)):
        return dict(invariants=flags, readings=readings, warnings=["cage_correspondence"],
                    invariant_pass=False, limits=WARN)
    old, cur = present[MAIN]
    old_w, cur_w = present[WAIST]
    top = baseline["parts"][MAIN]["top"]
    base = baseline["parts"][WAIST]["bottom"]
    center = sum((old[i] for i in top), Vector((0,0,0))) / len(top)
    mapping = {i: [j for j in base if (old[i]-old_w[j]).length<=POS_EPS] for i in top}
    if any(len(matches)!=1 for matches in mapping.values()) or len({js[0] for js in mapping.values()})!=32:
        raise ValueError("standing fitted seam must have a unique 32-point correspondence")
    seam_gap = max((cur[i]-cur_w[js[0]]).length for i,js in mapping.items())
    waist_moved = max((a-b).length for a,b in zip(old_w,cur_w,strict=True))
    top_moved = max((old[i]-cur[i]).length for i in top)
    readings.update(seam_gap_m=seam_gap, waistband_max_motion_m=waist_moved,
                    body_top_max_motion_m=top_moved,
                    body_max_motion_m=max((p-q).length for p,q in zip(old,cur,strict=True)),
                    body_moved_vertices=sum((p-q).length>POS_EPS for p,q in zip(old,cur,strict=True)))
    flags["waist_anchors_and_interface"] = max(seam_gap,waist_moved,top_moved)<=POS_EPS
    part = baseline["parts"][MAIN]
    edges = part["edges"]
    faces = part["faces"]
    edge = _ratio([(old[i]-old[j]).length for i,j in edges],
                  [(cur[i]-cur[j]).length for i,j in edges],1e-9)
    area = _ratio([a for f in faces for a in _area(old,f)],
                  [a for f in faces for a in _area(cur,f)],1e-12)
    hem_ids = sorted(part["bottom"],key=lambda i: atan2(old[i].y-center.y,old[i].x-center.x))
    now_center = sum((cur[i] for i in hem_ids), Vector((0,0,0))) / len(hem_ids)
    old_center = sum((old[i] for i in hem_ids), Vector((0,0,0))) / len(hem_ids)
    old_phase = _phase(old,hem_ids,old_center)
    new_phase = _phase(cur,hem_ids,now_center)
    rotations = []
    for i in hem_ids:
        a,b = old[i]-center, cur[i]-center
        rotations.append(abs(degrees(atan2(a.x*b.y-a.y*b.x,a.x*b.x+a.y*b.y))))
    twist_max = max(rotations)
    readings.update(edge_length_ratio=edge, triangle_area_ratio=area,
                    hem_azimuth_drift_deg=dict(max=twist_max,p95=_percentile(rotations,.95)),
                    hem_phase=dict(standing_peaks=old_phase.count(1),standing_troughs=old_phase.count(-1),
                                   posed_peaks=new_phase.count(1),posed_troughs=new_phase.count(-1),
                                   changed_columns=sum(a!=b for a,b in zip(old_phase,new_phase,strict=True))))
    warnings=[]
    if edge["max"]>WARN["edge_stretch"] or edge["min"]<WARN["edge_compress"]:
        warnings.append("edge_strain")
    if area["max"]>WARN["area_expand"] or area["min"]<WARN["area_compress"]:
        warnings.append("triangle_area_strain")
    if twist_max>WARN["meridian_twist_deg"]:
        warnings.append("hem_azimuth_drift")
    if old_phase!=new_phase:
        warnings.append("hem_pleat_phase")
    return dict(invariants=flags,readings=readings,warnings=warnings,
                invariant_pass=all(flags.values()),limits=WARN)


def twist_negative():
    """Standalone standing fitted scene only: clear yet visibly corkscrewed lower skirt."""
    obj=bpy.context.scene.objects[MAIN]
    if obj.data.shape_keys or any(m.type in DEFORM for m in obj.modifiers):
        raise ValueError("open fresh standing fitted reference without a pose stack")
    world=obj.matrix_world.copy()
    inverse=world.inverted()
    for v in obj.data.vertices:
        p=world@v.co
        f=max(0.,min(1.,(-p.z-.30)/.125))
        theta=radians(90.)*f*f*(3-2*f)
        c,s=cos(theta),sin(theta)
        v.co=inverse@Vector((p.x*c-p.y*s,p.x*s+p.y*c,p.z))
    obj.data.update()
    bpy.context.view_layer.update()
