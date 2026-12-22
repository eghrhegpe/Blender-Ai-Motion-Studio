# 同一把斜背椅：复制、关联复制与双轴镜像

[chair.json](../chair.json) 当前正式路线用 X 镜像造出一排两腿，再以一次 Alt+D 关联复制另一排。旧教程误将镜像面随物体向 X 移动，且重复复制回后排；修复后 Blender 求值确认四角各一条腿。实验从同一坐面、靠背和带 Git 来源的 `legacy_legs.json` 历史腿部步骤派生独立复制及双轴镜像对照，不增加课程目录，也不覆盖已归档 V1。办公桌右侧是柜体而不是镜像腿，床头柜的抽屉通常需要独立位置；不能见到重复就统一镜像。

## 建模决策

- 普通 Shift+D：四个独立数据块，单件形变和位置可以各自调整。
- Alt+D 关联复制：共享一个网格数据块，仍有四个独立物体变换，适合四腿同形但位置需要独立调整的情况；历史实验仅用原生 Blender 作对照；当前正式路线已支持 `D` 的布尔 `linked` 字段。
- XY 镜像：一个可编辑源网格、一个原生镜像修改器、两平面派生四个腿部。适合形状及位置严格对称、要同步调整的家具。保持物体原点在 X/Y 中线交点，移动源网格而不是物体。
- 没有宣称任何路线全局最短；镜像比独立复制更适于对称持续编辑，但需要理解原点、局部轴和求值模型。

参考 Blender 手册：[Mirror Modifier](https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/mirror.html)、[Duplicate Linked](https://docs.blender.org/manual/en/latest/scene_layout/object/editing/duplicate_linked.html)。旧版 X-only 命令仍支持，新增显式轴集沿用同一 Blender 修改器，不另外实现几何镜像算法。

## 真实 Blender 4.3.2 实验

坐面和靠背保持旧课命令；四腿分别核对实际世界坐标顶点、中心 (±0.8, ±0.8, 0.5)、尺寸 0.2 × 0.2 × 1 m 和落地位置。两路线均为 37 个 DSL 步骤（不是 37 次真实按键）；新立方体进编辑模式之时 8 顶点已全选，省去一次冗余 ALL，实际源选择有断言。各自 preview 的暂停点从 146 降到 131（不是 GUI 手工耗时）。镜像版保持初始成品几何，另以独立脚本调整一条源腿，宽度从 0.2 至 0.24 m：

| 路线 | 腿部对象数 | 源网格数据块 | 一次源编辑传播 |
| --- | ---: | ---: | ---: |
| Shift+D 原课 | 4 | 4 | 1/4 |
| Alt+D 原生对照 | 4 | 1 | 4/4 |
| XY 镜像 | 1 | 1 | 4/4 |

两种同步方式的价值不同。不改变座面、靠背或腿中心；错原点和漏 Y 轴反例被现有章节门禁拒绝。

电影原有修改器中间帧近点运动未反射方向，会让镜像腿在编辑时反向形变。只对**单位物体变换、单个不合并 MIRROR、全源网格缩放、源点始终处于同一半空间**且反射回源后的角点对应吻合真实两端时插值；其余保持旧路径，不宣称解决所有修改器。实际 Blender 重新执行 25%、50%、75% 的部分缩放，与两路 Film 坐标比较，峰值误差由 42.426514 mm 降至 0.000063 mm；网页轨道 26 个中间采样一致。未测试非线性复杂修饰器或全流程 GUI 手动跟练；高密度网格中最近控制点认证的成本也未单独基准化。最终几何一致但预览阴影受对象分组影响，并非逐像素相同，不据此替换已发布 V1。

正式 X 镜像 + Alt+D 路线的两排对象共享一份网格，但有各自的修改器。原生 `.blend` 中可编辑一排源腿截面，再单独移动该排对象；前者传播到四腿而后者不移动另一排。当前课程快照和播放器仅动画化活动网格，因此关联后再编辑共享网格会明确失败，不宣称已支持同步动画。

## 复现（由原课动态派生）

```sh
python -m pip install --group runtime
python tests/test_chair_mirror.py --blender blender
mkdir /tmp/chair-mirror
python courses/chair/variants/mirror_route.py /tmp/chair-mirror/chair-mirror.json
blender -b --factory-startup --python-exit-code 1 --python engine/export.py -- /tmp/chair-mirror/chair-mirror.json
python engine/check.py /tmp/chair-mirror/chair-mirror.json
python engine/native_replay.py /tmp/chair-mirror/chair-mirror.json --out /tmp/chair-mirror/replay.py
blender -b --factory-startup --python-exit-code 1 --python /tmp/chair-mirror/replay.py -- --output /tmp/chair-mirror/native
```

输出路径须不存在。使用 `mirror_route.py --demo <新路径>` 可附加修改源腿的演示段。此实验不发布正式视频、不覆盖 V1。
