# 开口薄壳理线槽实验

> 实验记录：15 步、4 章，隐藏研究微课。只验证指定中心线上的直线圆形净空，不是任意路径、弯曲、载荷或制造安全认证。

[课程源](cable-tray.json) · [专项验收](../../tests/test_cable_tray.py) · [命令参考](../../docs/COMMANDS.md)

平面起形，沿两条 Y 长边分别挤出侧壁，再用居中 SOLID 生成 1.5 mm 厚的封边薄壳。Y 长 180 mm，基准宽 10 mm，两壁高 12 mm；最窄槽口名义净宽 8.5 mm。控制网格仍是一张开口 U 面，不能用它的边数宣称实体厚度。

## 本轮发现

- 平面尺寸原来不能声明零跨度；现允许非负跨度且至少有一个正跨度。负值及全零仍被拒绝。
- 毫米级真实薄壳被旧 SAT 误报 4 对相交，放大后误报消失。归一化边方向和 SAT 轴，按世界长度比较分离容差，相对投影减少平移消差。真实正例在 ×0.1/1/10/1000 均为 0；过厚变形负例均保留 32 对。另有独立小三角形真假对照。
- 现有章节契约正常拒绝错误厚度、偏移及严重过厚。**但同一槽壁在二个截面之间局部内移 1.8 mm 后，仍通过全部普通门禁**（包围盒、拓扑、7 条射线）；真实圆形通道直径从 8.747 mm 降到 5.160 mm，Ø6 mm 线材不再能够沿给定轴通过。

## 净空探头

在指定 Y 旅行区间 −120..+120 mm（两端在全部受测网格之外），中心 X=0、Z=5.5 mm。将真实求值三角形投影到 XZ 平面，计算中心点到每个填充的投影三角形的最小距离；退化投影按边或点处理。此最小值是该整条直线的允许半径，不依赖有限截面取样。要求大于等于 4 mm，留出 Ø6 mm 线材周围的径向余量。

| 实际 Blender 对照 | 普通章节门禁 | 圆形净空半径 |
| --- | --- | --- |
| 正常 | 通过 | 4.37368 mm |
| 厚度 2.8 mm | 拒绝 | 3.83941 mm |
| 错误偏移 +1 | 拒绝 | 3.75802 mm |
| 厚度 12 mm | 拒绝 | 0.46083 mm |
| 同网格局部收窄 | 通过 | 2.58003 mm |
| 中心障碍 | 通过 | 0 mm |
| 偏轴小障碍（避开原有全部射线） | 通过 | 2.79999 mm |
| 圆柱路径之外的障碍 | 通过 | 4.37368 mm |

本课专项测试对正例要求真实净空通过，并验证这些命令级反例；它同时保留普通门禁盲区的对照，尚未增加通用章节 clearance 字段或把零规则 shadow 提升为阻断。后续[双耳同轴支座](../paired-support/README.md)已复用同一测量，抽取到 `engine/geometry_clearance.py`，仍保留专项验收而非全仓阻断。

## 复现

```sh
python -m pip install --group runtime
python -m unittest tests.test_geometry_math.TopologyScaleCases
python tests/test_cable_tray.py --blender blender
python studio.py preview cable-tray --blender blender
python engine/native_replay.py courses/cable-tray/cable-tray.json --out cable-tray-replay.py
blender -b --factory-startup --python-exit-code 1 --python cable-tray-replay.py -- --output cable-tray-native
```

两个回放输出路径必须不存在。原生回放使用独立 Blender 进程，核验求值网格而非 .blend 控制笼数量。仅验证 Linux Blender 4.3.2；未验证其他版本、实际安装与材料、手动 GUI、成片发布。
