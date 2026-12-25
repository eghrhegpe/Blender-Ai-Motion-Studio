# arac 操作 → 课程步

目标是把「请求一个 py 或 .arcd，就得到一门可播的教程」这条路打通。这一层做的是
最核心的一步：把 Arachne 的操作翻译成课程按键，且保证每一步都保住顶点对应关系，
这样 `engine/film.py` 的 `_evaluate` 能插值，成片里才有操作过程而不是静帧轮播。

## 为什么必须翻译

`engine/film.py` 第 134 行：

```python
NO_MORPH_OPS = ('ARRAY','ADD','CYL','TOR','CIRC','CRAD','APPLY',
                'PLANE','FILL','DELETE_FACE','BRIDGE','PIVOT','MODAPPLY','SPIN')
```

Arachne 的 `loft` 相当于这里的 `ADD`/`CYL`：一次提交、整块重算，只能给静帧。
第 186 行则是插值分支，覆盖 `'I','E','BEVEL','G','S','R','PS','SOFT','TS','PG'`，
它拿 `rec['origins']`（操作前每个角点位置）与操作后位置按进度混合。

所以翻译的判据不是"命令名字像"，而是**每一步前后顶点数相同、位置一一对应**。
`CYL` 一次定下 64 边，之后每步只挤出或缩放，环内顶点数不再变化，正好落进插值分支。

## 现在覆盖什么

`loft_steps.loft_to_steps(op)` 只吃 `type == 'loft'`，输入是 Arachne 的 operation
（`authoring/op-XXX.json` 里的 `operation` 字段），形状是：

```json
{"type": "loft", "segments": 64,
 "sections": [[x, z, y, rx, rz], ...]}
```

`sections` 每行五个数，单位毫米，y 朝上，rx/rz 是椭圆两轴半径。翻译成：

| 步 | 命令 | 说明 |
| --- | --- | --- |
| 1 | `CYL <segments>` | 半径 1 的圆环，环内顶点数在这里定死 |
| 2 | `S <rx0>` | 缩到第一段半径 |
| 3 | `S Y <rz0/rx0>` | 压成椭圆（圆形截面时省略） |
| 每段 | `E Z <dy>` / `S <rx_i/rx_{i-1}>` / `S Y <椭圆比变化>` | 挤出，缩放，必要时再压椭圆 |

`S` 支持分轴是 `engine/command_catalog.py:68` 写明的：`S <轴|XY|XZ|YZ> <倍率>`。

## 对账结果

n29 百褶裙第一步 loft：11 段 × 64 边。翻译出 33 步，跑完：

```
VERTS 704 expected 704
FACES 640 quads 640
ring z=0.0000 rx=0.2500 ry=0.1770 n=64
...
ring z=0.3450 rx=0.1580 ry=0.0800 n=64
```

11 个环的 z 与 rx/ry 逐环等于 `sections` 的原值，顶点数等于 `segments × 段数`，
面数 640 全为四边——与 Arachne 自己 loft 出来的 640 个四边形一致。

跑的时候踩到两个坑，都记在脚本里：

- **挤出后的环还停在上一环位置**，`translate` 要给增量不是绝对高度，否则 8 次挤出会累计到地面（第一次跑出来是条拖地长裙）。
- **每次挤出会把上一环的圆环面留在原地**，`cap=false` 时要显式删掉这些 n-gon，否则多出 11 个 64 边的面（651 个面里 640 四边 + 11 个 n-gon）。

## vertexPatch 为什么翻不了（2026-12-26 实测）

褶皱是 n29 裙子的美感来源，它由 `vertexPatch` 完成：一次提交 704 个顶点的新位置。
原本以为可以归约成「选一批交替顶点 + 沿法向移动」，用两个检查点 GLB 对比后否掉了。

`analyze_vertex_patch.py` 跑 001.glb → 002.glb 的结果：

| 观察 | 数值 |
| --- | --- |
| 移动顶点 | 1,920 / 2,560（含 UV 拆点） |
| 每环唯一角点数 | 48（共 64 个角点，只有 48 个在动） |
| 向外 / 向内 | 8 / 40，不对称 |
| 径向位移 | 顶环 −17.7…+10.5 mm，底环 −11.7…+11.6 mm |
| 相邻角点间隔（单位 1/64 圈） | 顶环 0.72~2.82，底环 0.52~3.91 |

最后一行是要害：**同一环内 48 个移动点的角度分布不均匀，而且这个分布随高度改变**
（0.72 收缩到 0.52）。也就是说每一环参与移动的角点位置都不一样，不是「同一批顶点
被推得更深」，而是「每层换一批顶点」。固定选择 + 一个位移量表达不了它。

结论：`loft` 能翻成 33 步按键，`vertexPatch` 不能。而 n29 的褶正好是前者不含、
后者才有的东西。想按键化褶皱，只有三条路：

1. 在 Arachne 侧把褶做成带参数的径向波（相位、深度、高度梯度、滑移），这样它能像
   loft 一样翻成两三步；
2. 用网格变形器承载褶（Lattice / Curve 修改器），课程里讲修改器参数，不逐点讲；
3. 让课程接受「一步大位移」，但 `vertexPatch` 必须先进 `engine/film.py` 的插值名单，
   那是改播放契约，得先单独做实验再决定。

## 径向比例移动可以替代 vertexPatch 做褶（2026-12-26 实测）

上一节说 `vertexPatch` 翻不了按键，于是提出三条出路（改 Arachne、用修改器、改 film 插值名单）。
回头看 `engine/mesh_ops.py` 的 `PG`，三条都不必：它本来就不调 `bpy.ops`，而是自己用 KDTree
算平滑权重、再逐个顶点位移，方向写死在 `co[k] += delta * w`。把方向换成「从截面中心指向
该顶点的径向单位向量」只多四行，其余（选区、衰减、插值记录）全部复用。

`radial_fold_probe.py` 离线模拟了这条命令，用 n29 自己的 section 表建管（704 顶点 / 640 面，
全四边），两种做法都跑：

| 做法 | 按键步数 | 顶点 / 面 | 结果 |
| --- | --- | --- | --- |
| A 选 20 个峰点，一次径向外推 20 mm，衰减 12 mm | 1 | 704 / 640 全四边 | 20 条 V 形折痕，谷是平的 |
| B 再加一次谷内收 10 mm + Solidify 2.5 mm | 3 | 1408 / 1408 全四边 | 有明暗层次和布厚，接近成衣 |

放在 loft 的 33 步之后，整条裙子 = 36 步按键，全部落在 film 已支持的插值名单里
（`PG` 在第 186 行的名单上，`SOLID` 是静帧）。对比图：
`docs/media/evidence/skirt-art/radial-fold-vs-vertexpatch.webp`（A / B 与 n29 hero 并排）。

与 n29 的差别是褶密度：我按 20 条做，n29 的褶更密更窄（每环 48/64 点在动，约 32~40 条）。
密度是 `pleats` 参数，不影响结论。

两个坑写进脚本注释：其一，`bm.verts[i]` 是跨环的全局索引，必须按 `r * segments + i` 逐环展开，
否则每环峰位错开、褶变成螺旋；其二，`scripts/form_shots.py` 把 72 mm 相机放在 1.25 倍包围盒处，
0.345 m 的裙子会顶到镜头，评审渲染要按人体尺度放大（`--scale 5`）。

## 现在还不覆盖什么

- `vertexPatch`：褶皱是顶点位移，要翻译得先解决"选哪批顶点"。课程的选择只有模式 + `RAD`/循环那几种，按角度选 20 组交替顶点还没验证。
- `assignMaterial`：可以翻成 `MAT` 命令，但面组归属要先映射到课程的面选择，没做。
- 课程 JSON 生成器：现在只产出命令序列，还没拼成 `chapters/steps` 结构，也没跑 gate 和 film。

## 两个脚本

- `loft_steps.py`：纯函数，不依赖 bpy，给测试用。
- `build_loft_steps.py`：bpy 执行器，把序列真跑一遍并逐环报尺寸，用于对账。
- `skirt_steps.py`：手写的 19 步版（含褶），用来验证"含褶的裙子也能全用按键做出来"，是目标形态的样件，不是自动派生结果。

## 复现

```bash
python3 tests/test_arachne_course_loft_steps.py
blender -b --factory-startup -P workbench/arachne-course/build_loft_steps.py -- \
    --op /home/user/arachne-lab/work/pleated/authoring/op-001.json --out /tmp/loft-steps.blend
```