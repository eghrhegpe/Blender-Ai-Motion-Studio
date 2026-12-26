"""Background Blender exercise checks. Never save the opened file."""
import argparse
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def ring(radius):
    for i in range(8):
        angle = i * math.pi / 4
        yield radius * math.cos(angle), radius * math.sin(angle)


def probe(obj, start, dz, limit):
    hit, point, _, _ = obj.ray_cast(start, (0, 0, dz), distance=limit)
    return round(point.z, 5) if hit else None


def cup():
    obj = bpy.context.active_object
    if not obj or obj.type != 'MESH':
        return ['请激活杯身网格后保存']
    body = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    errors = []
    for label, points, dz, target, hint in [
        ('杯腔', [(0, 0), *ring(.4), *ring(.45)], -1, -.28, '检查是否只选顶面内插，再向下挤出 0.68 m'),
        ('杯沿', list(ring(.48)), -1, .4, '检查内插厚度 0.04 m'),
        ('外底', [(0, 0), *ring(.4)], 1, -.4, '检查底面是否保留')]:
        for x, y in points:
            z = probe(body, (x, y, -dz), dz, 2)
            if z is None or abs(z - target) > .001:
                errors.append(f'{label} ({x:.3f},{y:.3f}) 首交 Z={z}，目标 {target} m。{hint}')
                break
    for height in (-.2, 0, .3):
        for x, y in ring(1):
            hit, point, _, _ = body.ray_cast((0, 0, height), (x, y, 0), distance=.6)
            if not hit or abs(math.hypot(point.x, point.y) - .46) > .001:
                errors.append(f'杯内壁 Z={height} m 处未找到预期半径 0.46 m 的侧壁。检查挤出连接')
                return errors
    return errors


def valve():
    body = bpy.data.objects['JX-03'].evaluated_get(bpy.context.evaluated_depsgraph_get())
    errors = []
    for x in (-6, 138):
        for y in (-4, 90):
            for radius in (0, 3.3, 4):
                points = ring(radius) if radius else [(0, 0)]
                for dx, dy in points:
                    z = probe(body, (x+dx, y+dy, -1), 1, 14)
                    if radius < 3.5 and z is not None:
                        errors.append(f'安装孔 ({x},{y}) 半径 {radius} mm 处被挡，Z={z}。检查 Ø7 布尔切除深度及位置')
                        break
                    if radius > 3.5 and (z is None or abs(z) > .01):
                        errors.append(f'安装孔 ({x},{y}) 外圈缺料。检查孔径及法兰底面')
                        break
                else:
                    continue
                break
    z = probe(body, (6, 20, 80), -1, 90)
    if z is None or abs(z - 62) > .01:
        errors.append(f'盲孔 (6,20) 首交 Z={z}，检查孔底是否保留在 62 mm')
    return errors


def case():
    objects = bpy.data.objects
    root = objects['NAGI | move case']
    pivot = Vector((0, 40, 16))
    offset = Vector((0, -38, 18.5)) - pivot
    angles = {1: 0, 25: 65, 41: 105, 51: 105, 91: 0}
    errors = []
    for frame in range(1, 92):
        bpy.context.scene.frame_set(frame)
        inverse = root.matrix_world.inverted()

        def center(name):
            obj = objects[name]
            return inverse @ obj.matrix_world @ (sum(map(Vector, obj.bound_box), Vector()) / 8)

        for suffix, x in [('.001', -62), ('.004', 62)]:
            drift = (center('Knuckle'+suffix) - Vector((x, 40, 16))).length
            if drift > .05:
                return [f'第 {frame} 帧轴套{suffix} 偏移 {drift:.2f} mm。检查父级和 X 轴心']
        if frame in angles:
            angle = angles[frame]
            expected = pivot + Matrix.Rotation(-math.radians(angle), 3, 'X') @ offset
            error = (center('Thumb pull') - expected).length
            if error > .05:
                errors.append(f'第 {frame} 帧拉片偏差 {error:.2f} mm。检查盒盖 −X 方向 {angle}° 关键帧与拉片父级')
    return errors


checks = dict(cup=cup, valve=valve, case=case)


def run(name):
    bpy.context.view_layer.update()
    errors = checks[name]()
    print(name, ' / '.join(errors) or '通过')
    return errors


def load(path):
    bpy.ops.wm.open_mainfile(filepath=str(path.resolve()), load_ui=False, use_scripts=False)


def demo():
    import check_edit
    check_edit.cup(True)
    assert not run('cup')
    check_edit.cup(False)
    assert run('cup')[0].startswith('杯腔')
    load(HERE.parent / 'benchmark-to-tutorial/mechanical/valve.blend')
    assert not run('valve')
    bpy.data.objects['JX-03'].modifiers['Mount'].show_viewport = False
    errors = run('valve')
    assert len(errors) == 1 and '被挡' in errors[0]
    load(HERE.parent / 'pencil-case/Nagi.blend')
    assert not run('case')
    lid = bpy.data.objects['Lid | X axis']
    action = lid.animation_data.action
    lid.animation_data_clear()
    lid.rotation_euler.x = 0
    assert len(run('case')) == 3
    lid.animation_data_create().action = action
    lid.location.y += 1
    assert '轴套' in run('case')[0]


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('exercise', choices=checks)
    parser.add_argument('blend', type=Path)
    if '--' in sys.argv:
        args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
        load(args.blend)
        if run(args.exercise):
            raise RuntimeError('请按上述测量结果复查作品')
    else:
        demo()
