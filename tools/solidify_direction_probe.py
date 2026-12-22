"""Read-only direction witness for a simple Blender Solidify stack.

blender -b model.blend -t 2 --python-exit-code 1 \
  -P tools/solidify_direction_probe.py

For each enabled Solidify, preserve preceding viewport modifiers and turn off
later ones (e.g. Bevel). Compare the evaluated upstream mesh with the two
Solidify layers in object-local units. Recognize Blender 4.3.2's layer order
only after validating every pair against its expected displacement vector.
The radial sample is relative to the object's origin and transformed local Z
axis; it is meaningful for centered axial objects only, not a universal
inside/outside test. Projection measures travel along a vertex normal, not
the geometrically shortest wall thickness. Never saves the input model.
"""
import json
import statistics

import bpy


def snapshot(obj):
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        return [(v.co.copy(), v.normal.copy()) for v in mesh.vertices]
    finally:
        evaluated.to_mesh_clear()


def probe(obj, index):
    stack = list(obj.modifiers)
    solid = stack[index]
    if (solid.solidify_mode != "EXTRUDE" or solid.use_even_offset
            or solid.use_quality_normals or solid.thickness_clamp != 0
            or solid.vertex_group or solid.use_rim_only
            or solid.use_flip_normals or solid.thickness <= 0):
        raise ValueError(f"{obj.name}/{solid.name}: unsupported Solidify mode/options")
    enabled = [m.show_viewport for m in stack]
    try:
        for later in stack[index:]:
            later.show_viewport = False
        before = snapshot(obj)
        solid.show_viewport = True
        after = snapshot(obj)
        n = len(before)
        if not n or len(after) != 2 * n:
            raise ValueError(f"{obj.name}/{solid.name}: expected two complete vertex layers")
        if any(abs(normal.length - 1) > 1e-5 for _, normal in before):
            raise ValueError(f"{obj.name}/{solid.name}: undefined/non-unit upstream normal")

        tolerance = 2e-6 * max(1.0, max(co.length for co, _ in before))
        expected = [solid.thickness * (solid.offset + sign) / 2 for sign in (1, -1)]
        layers = []
        for layer, target in enumerate(expected):
            signed, tangential = [], []
            for i, (co, normal) in enumerate(before):
                delta = after[layer*n+i][0] - co
                along = delta.dot(normal)
                signed.append(along)
                tangential.append((delta - along*normal).length)
            error = max(abs(value-target) for value in signed)
            tangent = max(tangential)
            if max(error, tangent) > tolerance:
                raise ValueError(f"{obj.name}/{solid.name}: cannot confirm layer {layer}: "
                                 f"normal error={error:g}, tangential error={tangent:g}")
            layers.append(dict(min=min(signed), median=statistics.median(signed), max=max(signed),
                               max_normal_error=error, max_tangential_error=tangent))

        # Optional geometric interpretation of a side sample on a rotational
        # mesh (origin + transformed local Z axis), never label it automatically.
        world = obj.matrix_world
        axis = world.to_3x3().col[2].normalized()
        def radial(vector):
            return vector - axis * vector.dot(axis)
        candidates = [i for i, (co, normal) in enumerate(before)
                      if abs(normal.z) < .65 and co.xy.length > 1e-6]
        witness = None
        if candidates:
            i = max(candidates, key=lambda j: before[j][0].z)
            position, normal = before[i]
            normalworld = (world.to_3x3().inverted().transposed() @ normal).normalized()
            samples = [world @ co for co in (position, after[i][0], after[n+i][0])]
            distances = [radial(p-world.translation) for p in samples]
            witness = dict(upstream_world=list(samples[0]),
                           normal_radial_dot=normalworld.dot(distances[0].normalized()),
                           radial_distances_world=[d.length for d in distances])

        return dict(object=obj.name, stack=[m.type for m in stack], modifier_index=index,
                    offset=solid.offset, thickness_local=solid.thickness, paired_vertices=n,
                    layers_local=layers, radial_sample=witness)
    finally:
        for modifier, show in zip(stack, enabled):
            modifier.show_viewport = show
        bpy.context.view_layer.update()


def main():
    rows = []
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH" and obj.visible_get():
            for i, modifier in enumerate(obj.modifiers):
                if modifier.type == "SOLIDIFY" and modifier.show_viewport:
                    rows.append(probe(obj, i))
    if not rows:
        raise ValueError("no enabled Solidify modifiers on visible mesh objects")
    print(json.dumps(dict(blender=bpy.app.version_string, results=rows), ensure_ascii=False))


if __name__ == "__main__":
    main()
