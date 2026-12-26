"""Static evidence for cup_top.py and literal dimension variants. No bpy import."""
import ast
import math


# Match the complete recipe so an extra selection, transform, etc. invalidates
# the inference. Only the five marked literals can change.
_RECIPE = """
import bmesh
import bpy

def session():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(bpy.context.object.data)
    top, = [face for face in bm.faces if face.normal.z > .999]
    top.select_set(True)
    bmesh.update_edit_mesh(bpy.context.object.data)
    bpy.ops.mesh.inset(thickness=inset, depth=0.0)
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={'value': (0, 0, -drop)})
    bpy.ops.object.mode_set(mode='OBJECT')
"""


def _match(pattern, node, dims):
    if isinstance(pattern, ast.Name) and pattern.id in ('vertices', 'radius', 'depth', 'inset', 'drop'):
        if (not isinstance(node, ast.Constant) or type(node.value) not in (float, int)
                or not 0 < node.value < math.inf):
            raise ValueError(f'{pattern.id} 须为有限正数字面量')
        dims[pattern.id] = node.value
    elif isinstance(pattern, ast.AST) and type(node) is type(pattern):
        for name, expected in ast.iter_fields(pattern):
            _match(expected, getattr(node, name), dims)
    elif isinstance(pattern, list) and isinstance(node, list) and len(pattern) == len(node):
        for expected, actual in zip(pattern, node):
            _match(expected, actual, dims)
    elif pattern != node or type(pattern) is not type(node):
        raise ValueError('未识别标准杯身操作或 +Z 顶面单选，跳过自动验收')


def extract(source: str):
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ValueError('杯身源码无法解析') from exc
    if ast.get_docstring(tree) is not None:
        tree.body.pop(0)
    dims = {}
    _match(ast.parse(_RECIPE), tree, dims)
    n = dims['vertices']
    if (type(n) is not int or not 3 <= n <= 10_000_000
            or dims['drop'] >= dims['depth']
            or dims['inset'] >= dims['radius'] * math.cos(math.pi / n)):
        raise ValueError('检查圆柱边数、杯壁与杯底余量')
    steps = tree.body[-1].body
    dims['lines'] = dict(cylinder=steps[2].lineno, selection=steps[7].lineno,
                         inset=steps[-3].lineno, extrude=steps[-2].lineno)
    return dims
