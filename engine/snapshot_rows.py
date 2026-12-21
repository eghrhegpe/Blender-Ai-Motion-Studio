"""Build rendered triangle rows from a Blender evaluated mesh snapshot."""


def render_rows(mesh, points):
    """Keep the exporter row order, reusing coordinates already read for wire."""
    if not mesh.loop_triangles:
        # Loose vertices still enter the renderer as degenerate triangles.
        return [[*p, 0., 0., 1., 0] for p in points for _ in range(3)]
    rows = []
    append = rows.append
    vertices, polygons = mesh.vertices, mesh.polygons
    normals = {}
    for triangle in mesh.loop_triangles:
        material = polygons[triangle.polygon_index].material_index
        if triangle.use_smooth:
            for k in triangle.vertices:
                normal = normals.get(k)
                if normal is None:
                    normal = normals[k] = tuple(vertices[k].normal)
                append([*points[k], *normal, material])
        else:
            normal = tuple(triangle.normal)
            for k in triangle.vertices:
                append([*points[k], *normal, material])
    return rows
