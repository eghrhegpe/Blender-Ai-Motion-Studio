# 矿坑单件 cmd 课（实验）

把矿坑纪录片的三个单件（rock / tower / slab）用 cmd 课重做一遍，
验证「程序化建模过程能翻译成人能照着做的 Blender 按键」这条能力。
课程源不写按键，按键由 `engine` 从建模动词推导（见 `lesson.meta.json`）。

## 为什么这样做

纪录片（`courses/quarry-procedural/`）记录的是 bmesh 调用，`events.json`
只有 `name/addedFaces/movedFaces`，没有按键也没有提示，所以前 5 秒的单件
特写没法当教程看。这次不写翻译器、不新增 DSL，直接按同样的建模意图写
cmd 课，再用几何对账证明两者是同一个东西。

## 三个参数的来源

`native/make_heavy_film.py` 不在任何 ref 里，机器上也找不到，所以参考件不是
跑原脚本得到的，而是按课程脚本里写死的调用重建：

```
create_cube(size=1.0) / create_cone(segments=9, radius1=r, radius2=r*0.72, depth)
  -> bevel_all(0.02 或 0.008, segments=2)
  -> inset_top(0.16, depth=-0.05)
```

`ref_rebuild.py` 跑这段重建，`gen_course.py` 用同一个 `random.Random(11)`
重算缩放与旋转（三个件的参数都写死在里面），`compare.py` 拿两边最终网格对账。

## 顺序是有讲究的

`ADD -> S 0.5 -> BEVEL -> FACE +Z -> I 0.16 -> G Z -0.05 -> S X/Y/Z <目标> -> EXIT`

倒角必须在目标尺寸之前做：`engine/mesh_ops.py` 对 `ob.scale != 1` 直接报
`Use APPLY before bevel`，而先 apply 再倒角等于换成绝对值，形状会不一样。

另外编辑模式 `S <轴> <倍率>` 的默认轴心是选中范围外框中心，九边柱在 Y 上
不对称，缩放会顺带平移。课程里先 `PIVOT CURSOR`（3D 游标在原点）再缩放。

## 对账结果

`topology.json` 最后一步 vs 重建参考：

| 件 | 顶点/边/面 | bbox 差 | Hausdorff | 边长最大相对差 |
| --- | --- | --- | --- | --- |
| rock | 60/116/58 一致 | 4e-5 m | 2.99e-5 m | 3.0e-4 |
| tower | 135/261/128 一致 | 2e-5 m | 1.46e-5 m | 4.2e-4 |
| slab | 60/116/58 一致 | 3e-5 m | 2.51e-5 m | 3.5e-4 |

## 复现

```sh
# 1. 重建参考几何
blender -b -P workbench/quarry-detail-cmd/ref_rebuild.py -- /tmp/ref.json
# 2. 生成课程源（参数由 random.Random(11) 决定）
python3 workbench/quarry-detail-cmd/gen_course.py courses/exp-quarry-detail/exp-quarry-detail.json
# 3. 构建（4525 帧，约 153 s）
blender -b -P studio.py -- build exp-quarry-detail --encode fast
# 4. 对账
python3 workbench/quarry-detail-cmd/compare.py /tmp/ref.json \
  build/exp-quarry-detail/output/exp-quarry-detail/topology.json \
  build/exp-quarry-detail/output/exp-quarry-detail/lesson.meta.json
```

## 已知问题

- 参考件自己的塔架内插是外翻的（`I 0.16` 大于顶面半径 0.048），cmd 侧复现出
  同样的外翻结构，说明纪录片那一步本身有问题，不是翻译差异。
- 内插下沉只能 `I` 后接 `G Z`：`engine/mesh_ops.py` 把 `mesh.inset` 的 `depth`
  写死 0。
- 这门课仍是 `status: experiment` + `hidden`，没进 `courses/manifest.json`，
  也没有 Release 成片，所以不会出现在站点目录里。
