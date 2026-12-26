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


def cup(source=None):
    import cup_dimensions
    spec = cup_dimensions.extract((source or HERE / 'cup_top.py').read_text(encoding='utf8'))
    print(source or 'cup_top.py', '教学推导', spec['lines'])
    half = spec['depth'] / 2
    drop, inset = spec['drop'], spec['inset']
    radius, n = spec['radius'], spec['vertices']
    # Sample side midpoints. Blender's inset offsets edges, not vertices.
    wall = radius * math.cos(math.pi / n) - inset
    count = min(n, 8)
    angles = [(2 * (i*n//count) + 1) * math.pi / n for i in range(count)]
    directions = [(math.sin(a), math.cos(a)) for a in angles]

    def samples(r):
        return [(r*x, r*y) for x, y in directions]

    obj = bpy.context.active_object
    if not obj or obj.type != 'MESH':
        return ['请激活杯身网格后保存']
    body = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    errors = []
    for label, points, dz, target, hint in [
        ('杯腔', [(0, 0), *samples(wall*.85), *samples(wall*.98)], -1, half-drop,
         f'检查是否只选顶面内插，再向下挤出 {drop:g} m'),
        ('杯沿', samples(wall+inset/2), -1, half, f'检查内插厚度 {inset:g} m'),
        ('外底', [(0, 0), *samples(wall*.85)], 1, -half, '检查底面是否保留')]:
        for x, y in points:
            z = probe(body, (x, y, -dz*2*half), dz, 4*half)
            if z is None or abs(z - target) > .001:
                errors.append(f'{label} ({x:.3f},{y:.3f}) 首交 Z={z}，目标 {target} m。{hint}')
                break
    for fraction in (.1, .5, .9):
        height = half - drop * fraction
        for x, y in directions:
            hit, point, _, _ = body.ray_cast((0, 0, height), (x, y, 0), distance=radius*1.2)
            if not hit or abs(math.hypot(point.x, point.y) - wall) > .001:
                errors.append(f'杯内壁 Z={height} m 处未找到预期边心距 {wall:.5f} m 的侧壁。检查挤出连接')
                return errors
    return errors


def valve():
    body = bpy.data.objects['JX-03'].evaluated_get(bpy.context.evaluated_depsgraph_get())
    errors = []
    import valve_probes
    source = HERE.parent / 'benchmark-to-tutorial/mechanical/build.py'
    rows = valve_probes.extract(source.read_text(encoding='utf8'))
    print('build.py 源码射线', len(rows))
    for label, origin, direction, expected, tolerance, line in rows:
        hit, location, _, _ = body.ray_cast(origin, direction)
        distance = (location - Vector(origin)).length if hit else None
        if expected is None:
            if hit:
                errors.append(f'build.py L{line} {label} 被挡，首交距离 {distance:.3f} mm。检查通孔')
                continue
        elif not hit or abs(distance - expected) >= tolerance:
            actual = f'{distance:.3f} mm' if hit else '未命中'
            errors.append(f'build.py L{line} {label} 首交 {actual}，预期 {expected:.3f} mm')
        # Additional teaching checks for flange clearance.
        if label.startswith('Mount '):
            x, y, _ = origin
            for radius in (3.3, 4):
                for dx, dy in ring(radius):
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


def run(name, source=None):
    bpy.context.view_layer.update()
    errors = cup(source) if source else checks[name]()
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
    mods = bpy.data.objects['JX-03'].modifiers
    mods['Transfer'].show_viewport = False
    assert any('Transfer to right wall' in e for e in run('valve'))
    mods['Transfer'].show_viewport = True
    mods['Mount'].show_viewport = False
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
    parser.add_argument('--cup-source', type=Path, help='杯身练习的参考源码，仅静态读取')
    if '--' in sys.argv:
        args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
        if args.cup_source and args.exercise != "cup":
            parser.error("--cup-source 仅适用于 cup")
        load(args.blend)
        if run(args.exercise, args.cup_source):
            raise RuntimeError('请按上述测量结果复查作品')
    else:
        demo()
