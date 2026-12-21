JK 百褶裙 · 管线可行性验证（Spike）
=====================================

问题：V11（陶瓷杯）那套「Blender 真实操作导出快照 → gpu 程序化渲染 → 右栏操作脚本」能不能直接套到角色服装（裙子）？
结论：前 3 阶段（圆环 / 均匀褶皱 / 裙摆展开，10 步）已验证可行，gpu.py 零改动。

文件
----
skirt.json   课程（3 章 10 步，只覆盖用户粘贴的第二、三课内容）
scene.py     课程解析（沿用 V11 的 S/starts/duration 结构）
export.py    Blender 5.2 无头脚本：在真实 bpy 上执行圆环→间隔弃选→S 0.85→E Z -0.4→S 1.65，逐步记录拓扑
gpu.py       原样拷贝自 V11（未改一行）
spike.py     用 gpu.py + PIL 渲染 6 张 1440×810 关键帧 + 拼图（不是成片，没有补间/音频/网页）
output/skirt/mesh.json, model.blend   导出结果
spike_out/   A~F 六张 PNG + spike.jpg + strip.jpg

复现（Windows + Blender 5.2 + 装了 numpy/moderngl/Pillow 的 Python 3.14）
----
set B=C:\Program Files\Blender Foundation\Blender 5.2\blender.exe
"%B%" -b --factory-startup -P export.py -- skirt.json
python spike.py

Blender 实测数值（export.py 打印）
----
CIR 32 0.16      : 32 verts / 32 edges / 0 faces, radius 0.16
CHECKER          : 选中 16 / 32（顶点模式，边选中 0）
SIN 0.85         : pivot (0,0,0)；半径 0.136 / 0.16（内 16 点内收 15%）
EXT Z -0.4       : 64 verts / 96 edges / 32 faces；z ∈ {-0.4, 0}；挤出后 Blender 只选中新圈（sel 32/32/0）
SOUT 1.65        : pivot (0,0,-0.4)；下摆半径 0.2244 / 0.264；顶圈不变 0.136 / 0.16；z ∈ {-0.4, 0}
模型回读           : model.blend 已存

坑（写 export.py 时踩到的）
----
1. 编辑模式 bmesh 直接写 v.select = False 不生效，要用 v.select_set()；
2. face.select_set(True) 会把它的 4 个顶点全部选中 —— 挤出后不能"把新面也选上"，否则会把旧圈拖进选区（第一版 S 1.65 把整条裙子放大成 z 0.13..-0.53）；
3. MeshLoopTriangle.normal 在 5.2 返回 list，不是 Vector，用 n[0],n[1],n[2]。