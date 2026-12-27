"""Extract and exercise both course checks inside Blender."""

import html
import math
import os
from pathlib import Path
import re
import sys

import bpy


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = ROOT / 'build' / 'source-comparison.html'
TOL = 0.001


def extract(source_id, source):
    page = source.read_text(encoding='utf-8')
    match = re.search(
        rf'<pre id="{re.escape(source_id)}">(.*?)</pre>', page, re.DOTALL
    )
    if not match:
        raise AssertionError(f'Missing #{source_id} in {source}')
    return html.unescape(match.group(1))


def load_check(source_id, source):
    name = f'extracted_{source_id}'
    namespace = {'__name__': name, '__file__': f'<{source_id}>', '__builtins__': __builtins__}
    code = compile(extract(source_id, source), f'<{source_id}>', 'exec')
    exec(code, namespace)
    check = namespace.get('check')
    if check is None:
        raise AssertionError(f'#{source_id} did not define check')
    return check


def reset():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)


def cube(name, size, location=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return obj


def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[-1] if objects else None


def expect(check, context, objects, text):
    select(objects)
    context.view_layer.update()
    result = check(context)
    if text not in result:
        raise AssertionError(f'Expected {text!r} in {result!r}')
    print(f'PASS  {result}')


def check_selection(check, objects):
    expect(check, bpy.context, [], '选中')
    expect(check, bpy.context, objects, '通过')
    bpy.ops.object.empty_add()
    expect(check, bpy.context, objects[:-1] + [bpy.context.object], '选中')


def seats(check):
    reset()
    objects = [
        cube(f'Seat {i}', (0.2, 0.2, 0.2), (x, y, i))
        for i, (x, y) in enumerate([(0, .55), (-.55, 0), (0, -.55), (.55, 0)])
    ]
    check_selection(check, objects)
    seat = objects[-1]
    seat.location.y = TOL / 2
    expect(check, bpy.context, objects, '通过')
    seat.location.y = TOL * 2
    expect(check, bpy.context, objects, '目标')
    seat.location = objects[0].location.copy()
    expect(check, bpy.context, objects, '重叠')


def blades(check):
    reset()
    objects = []
    for i in range(8):
        angle = i * math.tau / 8
        obj = cube(f'Blade {i}', (.78, .1, .2),
                   (1.59 * math.cos(angle), 1.59 * math.sin(angle), 0))
        obj.rotation_euler.z = angle
        objects.append(obj)
    check_selection(check, objects)
    blade = objects[0]
    blade.scale.x = 1.1
    expect(check, bpy.context, objects, '范围')
    blade.scale.x = 1
    blade.location.y = .02
    expect(check, bpy.context, objects, '偏离')
    blade.location.y = 0
    blade.rotation_euler.z = math.pi / 2
    expect(check, bpy.context, objects, '范围')
    blade.matrix_world = objects[1].matrix_world.copy()
    expect(check, bpy.context, objects, '共用')


def source_argument(argv=None):
    argv = sys.argv if argv is None else argv
    extra = argv[argv.index('--') + 1:] if '--' in argv else []
    if len(extra) > 1:
        raise RuntimeError('Expected at most one HTML path after Blender "--".')
    return Path(extra[0]).expanduser().resolve() if extra else DEFAULT_SOURCE


def main():
    if not bpy.app.background:
        raise RuntimeError('Run with Blender --background only. GUI scene was not changed.')
    source = source_argument()
    print(f'Blender {bpy.app.version_string}')
    print(f'Source {source}')
    seats(load_check('seat-check', source))
    blades(load_check('wheel-code', source))
    print('All extracted Blender checks passed.')
    receipt = os.environ.get('MOTION_STUDIO_CHECK_RECEIPT')
    if receipt:
        Path(receipt).expanduser().write_text('ok', encoding='utf-8')


if __name__ == '__main__':
    main()
