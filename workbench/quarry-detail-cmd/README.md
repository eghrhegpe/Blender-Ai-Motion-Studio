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

## 统一成片：一件到一片

`gen_unified_course.py` 把整条链放回一次构建里：原型 → 原型库 → 阵列 → 环形，38 步、
4 章，133.7 s 成片。批量阶段不再是另一支片子拼进来，而是同一门课里的两笔阵列，
所以相机、灯光、背景、GUI 和 HUD 天然是同一套。

```
PICK Rock  ->  ARRAY X 8 0.34  ->  ARRAY Y 6 0.34     48 件，两键
PICK Tower ->  ARRAY RADIAL Z 12 30                   12 件，一键围成圈
```

`PICK` 是既有动词（物体模式切换活动物体），没有它批量阶段只能作用于最后创建的对象，
教学顺序就得跟创建顺序绑死。章节顺序也据此排：先讲两件原型，再回头批量。

## 塔架内插改为按顶面比例

`inset_rule.py` 是唯一来源：边框宽度 = 内切圆半径的 32%，下沉 = 边框的 0.3125。
1 m 坯体的顶面内切圆是 0.5 m，0.32 × 0.5 = 0.16 m，所以石头的数值一个都没变；
塔架顶面内切圆只有 45 mm，原来的绝对 0.16 m 超过两倍，环必然外翻。

```
绝对 0.16 m  ->  顶面附近最大半径 0.1222 m（外接圆半径 0.0566 m，翻出去 2.2 倍）
按比例 14.5 mm ->  顶面附近最大半径 0.0555 m（在外接圆以内）
```

## 对账脚本现在会失败退出

`compare.py` 之前只打印不判定。现在：计数不一致、Hausdorff 超过 0.1 mm、边长或面积
相对差超过 2e-3 且绝对差超过阈值，任一成立就 `exit 1`。面积改用 Newell 法，凹多边形
（内插环正是凹的）不再被扇形三角高估。

反例验证：拿修复前的塔架参考去比，计数 135/261/128 完全一致，Hausdorff 8.1e-2 m，
退出码 1 —— 计数相同但几何差 8 cm，说明只数面说明不了等价。

## 已知问题

- 参考件自己的塔架内插是外翻的（`I 0.16` 大于顶面半径 0.048），cmd 侧复现出
  同样的外翻结构，说明纪录片那一步本身有问题，不是翻译差异。
- 内插下沉只能 `I` 后接 `G Z`：`engine/mesh_ops.py` 把 `mesh.inset` 的 `depth`
  写死 0。倾斜面、曲面和多面区域上 `I`+`G Z` 与原生 depth 是否等价，还没有实验。
- `ARRAY` 每发一次就新建一个修改器，只能加轴不能改数量；「同一轴上一件件长出来」
  这种节奏目前做不到，得靠多轴叠加。
- 这门课仍是 `status: experiment` + `hidden`，没进 `courses/manifest.json`，
  也没有 Release 成片，所以不会出现在站点目录里。
