# Sock/Boot C 路工程可靠性报告

> 实验记录（2026-12-23）· 基线 `origin/master` `5a1e5df`；分支 `exp/sock-c`。后续 E5-D 在 `f010aad` 追加了姿态优化权重与靴筒泛化，结论以该文为准。

分支：`exp/sock-c`（基于 `origin/master` `5a1e5df`）。  
数据：`/home/user/sockboots-data/anny-reference/anny_reference.npz`（只读，不入库）。  
本报告只覆盖 C 路：Cursor Pivot、UV、骨权重/动态穿模、负控、门禁口径。A/B 路课程 JSON 与其他 worktree 未修改。

## 1. 结论摘要

1. **Cursor Pivot 几何主路径当前不是未定位的根因**：顶层 `cursor`、`PIVOT CURSOR`、对象/编辑模式 `G/S/R`、`PIVOT MEDIAN` 恢复均有精确世界坐标回归。新增测试中 preview 与 native replay 最坏误差均为 **1.49e-7 m**，低于 `1e-6 m`。
2. 实际修复的是一个**教学预览缺陷**：`film.guide_center()` 原来只给 `R/S` 使用 cursor pivot，`G` 的轴引导线会退回包围盒中心。修复后 `G/R/S` 都在活动 cursor 上画引导。`overlay.py` 只为编辑模式 `R` 建弧形旋转计划是正确的：`G` 是平移，`S` 是仿射缩放，通用线性插值不会产生旋转弧误差。
3. **UV 不建议现在进引擎**：Blender 原生 smart project 可跑通，但当前评估网格的 UV 岛数等于面数，确定性接缝展开在袜面/鞋底/靴面遇到 solver failure，硬表面件还出现接缝镜像 UV。需要先定义拓扑/接缝契约和 texel-density 门禁；本轮只留引擎外探针。
4. **骨权重实验能检出退化，但没有证明 E3 一定优于 E2**：E0 硬铰链在踝部/脚趾姿态出现最大 **26.6 mm** 穿入；E1 最近面重心插值显著压低内层高风险，但 E2/E3 的局部平滑在部分姿态反而增加内点/相交。绝对鞋袜相交数受 Anny 与合成靴基线的对齐差异影响，不能当作量产 clearance 通过证据。
5. 四类负控均按预期被拒绝/检出：权重全丢与服装静止均有大量三角相交和穿入；正确外移正控为 0；开口/翻面壳的体积内点判定返回 `unknown_rejected`，不允许误判通过。
6. `python3 run_tests.py --fast` 实测 **923 tests, OK, 231.597s**。fast 门不跑 Blender；Blender 顺序由 runner 的 `(order-is-none, order, module)` 排序，当前 `test_cursor_pivot_exact.py` order=26，`test_circle_vertices.py` 与 `test_course.py` 同为 order=27，按文件名字典序 `circle < course`，`test_course.py` 是 Blender 套件最后一项。
7. `f0d2dcd` 提交信息写 `test_circle_vertices.py (blender order=28)`，但文件第一行实际为 `# test-suite: blender order=27`；这是提交信息与代码/门禁口径不一致，当前 master 仍保留该差异。

---

## 2. Cursor Pivot 根因、修复与负控

### 2.1 复现路径

课程 JSON：

```json
{
  "cursor": [0.3, 0.4, 0.5],
  "chapters": [
    {"steps": [
      {"cmd": "ADD", "object": "..."},
      {"cmd": "G X 0.1"},
      {"cmd": "PIVOT CURSOR"},
      {"cmd": "G Y 0.2"}
    ]}
  ]
}
```

覆盖：

- 对象模式：`G Y`、`S X`、`R Z`；
- 编辑模式：`TAB`、`ALL` 后 `G/S/R`，再 `EXIT`；
- `PIVOT MEDIAN` 恢复后再执行 `R/S`；
- preview exporter：`engine/export.py`；
- native replay：`engine/native_replay.py` 生成并执行独立回放脚本。

### 2.2 代码证据与根因判定

- `engine/export.py` 在课程开始时写入 `bpy.context.scene.cursor.location = L["cursor"]`；`PIVOT CURSOR` 设置 `tool_settings.transform_pivot_point='CURSOR'`，`PIVOT MEDIAN` 恢复为 `MEDIAN_POINT`。
- 对象模式 `S/R` 显式传 `center_override=scene.cursor.location`；编辑模式 `S/R` 同样使用 cursor/median 中心。
- `bpy.ops.transform.translate` 的 Blender 5.2 参数表中**没有** `center_override`。G 是平移，旋转中心不改变平移结果，因此不给 G 传 cursor override 不是几何 bug。
- `PIVOT` 是场景级工具状态，不属于顶点拓扑；`PIVOT MEDIAN` 后应继续使用 Blender 选择中点。拓扑快照复制时剔除 `origins/triangles` 不影响后续 `edit()` 从相邻帧顶点计算 origin。
- `overlay.cursor_pivots` 对 `PIVOT` 步骤本身保存旧值是合理的：pivot 在该步骤执行后才切换；后续 G/R/S 步骤取到新 cursor。
- 真正的预览缺陷在 `engine/film.py:guide_center()`：

```python
# 修复前
if pivot is not None and S[i]['op'] in ('R','S'):
    return pivot
```

G 的坐标轴引导因此回退到包围盒中心，而不是当前 cursor。实际顶点变换不受影响，但教学动画/截图会显示错误的 G 轴位置，这可能是此前“Cursor Pivot 绕行”的视觉根因之一。

最小修复：

```python
# engine/film.py
if pivot is not None and S[i]['op'] in ('G','R','S'):
    return pivot
```

没有改命令解析、课程 schema、pivot 状态机或拓扑继承。

### 2.3 修复前失败与修复后通过

新增 `tests/test_cursor_pivot_exact.py`，order=26。它解析最终 `mesh.json` 与 object snapshot，用课程步骤在 Python 中独立计算世界坐标，再做最近点集合对称距离比较。

修复前，G 引导断言失败：

```text
AssertionError: G guide does not use active cursor:
[[3, [0.0, 0.0, 0.0], [0.3, 0.4, 0.5]], ...]
```

修复后：

```text
cursor pivot exact OK: preview worst=1.49e-07 m,
native worst=1.49e-07 m, G cursor guides consistent
```

既有回归：

- `tests/test_primitives_stress.py`：通过；
- `tests/test_course.py`：`Isolated build, page, package, overwrite, stale source, lock and failed build checks passed`；
- `tests/test_folding_stand.py`：`Film + web position path: 10 frame samples and cursor guide OK`，`Folding stand: verified 3 poses and 3 command-level negative controls`。

### 2.4 设计缺口决议

若后续袜子课程需要“沿脚踝轴旋转”而不是通用 cursor pivot，不应在引擎里写鞋袜专用逻辑。更合适的通用能力是：

- 课程级/步骤级 `PIVOT CURSOR` 已足够用于固定世界轴；
- 关节轴旋转可由骨骼/约束或通用 `ROTATE AXIS` 动词表达；
- 当前 E0 硬铰链探针只用于对照，不应被误认为引擎已经支持关节旋转。

---

## 3. UV 检查与引擎进入判断

### 3.1 复跑方式

先重新生成当前产物（`build/` 不入库）：

```bash
python3 engine/native_replay.py courses/sock-loop/sock-loop.json \
  --out build/sock-loop-native/replay.py
/home/user/bin/blender -b --factory-startup -t 2 \
  --python build/sock-loop-native/replay.py -- \
  --output build/sock-loop-native/out

python3 engine/native_replay.py courses/boot-sole/boot-sole.json \
  --out build/boot-sole-native/replay.py
/home/user/bin/blender -b --factory-startup -t 2 \
  --python build/boot-sole-native/replay.py -- \
  --output build/boot-sole-native/out
```

UV 探针：

```bash
/home/user/bin/blender -b build/sock-loop-native/out/model.blend \
  --python courses/sock-loop/tools/uv_experiment.py -- \
  --out build/uv/sock.json --resolution 2048

/home/user/bin/blender -b build/boot-sole-native/out/model.blend \
  --python courses/sock-loop/tools/uv_experiment.py -- \
  --out build/uv/boot.json --resolution 2048
```

指标定义：

- island：按共享 UV 边连接的多边形分量；
- overlap：512×512 UV 覆盖计数中 `count>=2` 的像素 / 已覆盖像素；
- flip：UV 有向面积为负的三角形占比；
- stretch：每个三角形 UV 边缘 Jacobian 的最大/最小奇异值之比；
- texel density：`2048 * sqrt(UV面积/3D面积)`，单位 px/m；同时给面积加权中位数和总体值。

### 3.2 实测表

| 对象 | 方法 | Islands | UV 重叠面积比 | UV 翻面率 | Stretch p95 | Texel 密度中位 px/m | 总体 px/m |
|---|---:|---:|---:|---:|---:|---:|---:|
| Sock_R | smart project | 3456 | 0.0063% | 0.0% | 1.404 | 1801 | 1781 |
| Sock_R | 后中缝+脚底缝 | solver failure | — | — | — | — | — |
| Boot_Sole | smart project | 82 | 0.0079% | 0.0% | 1.530 | 5583 | 5425 |
| Boot_Sole | 鞋底/后跟/脚背缝 | solver failure | — | — | — | — | — |
| Boot_Upper | smart project | 3200 | 0.0062% | 0.0% | 1.361 | 2458 | 2407 |
| Boot_Upper | 鞋底/后跟/脚背缝 | solver failure | — | — | — | — | — |
| Boot_Heel | smart project | 196 | 0.0755% | 0.0% | 1.449 | 10570 | 10784 |
| Boot_Heel | 几何缝展开 | 196 | 0.1774% | 50.0% | 3.542 | 7667 | 7186 |
| Boot_Buckle | smart project | 108 | 0.0108% | 0.0% | 1.193 | 34225 | 35127 |
| Boot_Buckle | 几何缝展开 | 108 | 0.0439% | 50.0% | 4.791 | 33803 | 25360 |

`Unwrap failed to solve ... edge seams may need to be added` 表示本轮启发式接缝没有形成可解的完整接缝图，不是 UV 指标为 0 的通过项。Heel/Buckle 的 50% 负面积来自接缝展开器产生的镜像/翻转 UV 岛；smart project 对照下为 0%。

### 3.3 是否进入引擎

**本轮不加入通用 UV 引擎动词。**

原因：

1. 当前产物的 UV 连续性、接缝闭合、硬表面多部件和法线/面朝向还没有统一拓扑契约；直接加 `UV UNWRAP` 会把课程专用启发式固化进引擎。
2. 接缝方案在袜面/鞋底/靴面失败，在小硬件件上产生翻转岛，说明需要先做 seam graph 质量门禁和失败回退。
3. 2K 密度在靴底/鞋跟/扣件上明显过高（数万 px/m），而袜面约 1.8k px/m；若未来做自动 atlas，应同时按部件面积、特写需求和 2K 总预算分配，不能只按单一分辨率展开。

建议的最小后续引擎能力（不在本轮实施）：

- 通用 `UV SEAM` / `UV UNWRAP` 动词，不写鞋袜规则；
- 展开后输出 islands、overlap、flip、stretch、texel density；
- 接缝不闭合、flip 超阈值或重叠超阈值时返回可操作错误，而不是静默生成坏 UV。

---

## 4. 骨权重、变形与三层精确穿模

### 4.1 数据与壳

使用 `neutral` 体型的 13,718 顶点、13,710 四边面、104 骨、原始权重和 rest/pose 矩阵。坐标对齐：

```text
Rz(180°) + translation(-0.0916, +0.0259, +0.8266) m
```

原始左腿空间坐标经变换后位于 +X，脚尖朝 -Y，脚底约 z=0；脚踝/foot 骨头映射到约 `(0.085, 0.022, 0.078)`。未做缩放，因此 Anny 真实脚型与合成靴基线仍有尺寸/轮廓差异。

袜壳选择原始左腿 `x<0`、变换后 `x>0.045`、`-0.03<z<0.435` 的面：

- 1,251 个顶点、1,231 个四边面；
- 内层沿顶点法线外偏 **0.8 mm**；
- 外层外偏 **3.0 mm**；
- 袜口为开放边界，壳自身体积分类显式返回 `unknown_rejected`。

权重方案：

- **E0 硬铰链**：`z < 踝高` 的顶点绕 ankle X 轴刚体旋转；无权重。
- **E1 最近面重心插值**：最近 Anny 三角面的三个顶点权重按重心坐标插值，最多保留 4 影响并归一化。实测每个壳顶点非零权重，重心最大值均值为 1.0。
- **E2 局部平滑**：3 次 Laplacian 邻域平均，alpha=0.45，每次 top4 归一化。
- **E3 关节带校正平滑**：在 E2 基础上，对膝/踝/趾附近半径 55–75 mm 的关节带再做 2 次 alpha=0.8 的强平滑。它是关节感知权重平滑，不是双四元数蒙皮或真实布料模拟。

原生 Blender 5.2 Armature + vertex group + Armature modifier 用于 E1–E3；E0 直接写刚体变换。靴子同时评测：

- `rigid_foot`：全部靴子顶点绑定 `foot.L`；
- `weight_transfer`：靴子顶点最近 Anny 面插值权重。

### 4.2 精确相交与统计口径

- 宽相：`mathutils.bvhtree.BVHTree.overlap`；
- 精确谓词：`engine.geometry_math.triangles_intersect(..., eps=1e-9)`；
- 自相交过滤共享顶点的邻接三角对；
- 人体/靴体的内点：封闭体 BVH 三方向 ray parity，最近距离给穿入深度；
- 袜子分内/外层；靴子按“朝向脚轴/踝-趾线段的法线”粗分 `inner/outer/unknown`；
- 边长拉伸：当前边长 / rest 边长。

### 4.3 静态姿态汇总（7 姿态 × 4 方案 × 2 层）

下表为每个方案在全部姿态中的最大值；“人体相交”“靴相交”均为单个对象/层的三角对峰值，不是所有靴部件之和。

| 层 | 方案 | 人体-袜相交对 | 人体内点峰值 | 最大穿入深度 | 受影响顶点占比 | 边长拉伸峰值 | 靴相交对峰值 | 靴内点峰值 | 靴穿入深度峰值 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 内 | E0 | 540 | 140 | 26.32 mm | 17.99% | 3.052 | 1198 | 248 | 11.14 mm |
| 内 | E1 | 134 | 13 | 0.80 mm | 5.52% | 2.007 | 1078 | 485 | 11.03 mm |
| 内 | E2 | 284 | 33 | 2.47 mm | 9.43% | 2.408 | 1087 | 486 | 11.03 mm |
| 内 | E3 | 348 | 54 | 2.86 mm | 11.43% | 2.336 | 1085 | 484 | 11.03 mm |
| 外 | E0 | 829 | 154 | 26.59 mm | 22.70% | 3.113 | 1271 | 254 | 9.91 mm |
| 外 | E1 | 652 | 95 | 3.00 mm | 21.90% | 3.168 | 1190 | 424 | 10.06 mm |
| 外 | E2 | 652 | 95 | 3.00 mm | 21.90% | 2.981 | 1189 | 428 | 10.06 mm |
| 外 | E3 | 646 | 95 | 3.00 mm | 21.90% | 3.138 | 1201 | 429 | 10.06 mm |

所有静态姿态、靴部件和两种靴子绑定累计的靴侧三角对：

| 袜层 | 方案 | 靴 outer | 靴 inner | 靴 unknown |
|---|---|---:|---:|---:|
| 内 | E0 | 7947 | 7134 | 432 |
| 内 | E1 | 10561 | 9515 | 692 |
| 内 | E2 | 10614 | 9547 | 667 |
| 内 | E3 | 10583 | 9567 | 671 |
| 外 | E0 | 9299 | 7499 | 376 |
| 外 | E1 | 12414 | 9935 | 582 |
| 外 | E2 | 12405 | 9953 | 585 |
| 外 | E3 | 12394 | 9998 | 586 |

`unknown` 主要来自鞋底/鞋跟等法线与脚轴近似垂直或开放/多部件区域；它没有被计入“已判定外层”。

### 4.4 外袜逐姿态峰值（人体相交 / 单靴对象相交）

| 姿态 | E0 | E1 | E2 | E3 |
|---|---:|---:|---:|---:|
| neutral | 570 / 1180 | 570 / 1180 | 570 / 1180 | 570 / 1180 |
| ankle +30° | 613 / 1103 | 570 / 1171 | 570 / 1189 | 570 / 1201 |
| ankle -30° | 652 / 1270 | 572 / 1190 | 572 / 1172 | 572 / 1173 |
| tiptoe | 655 / 1271 | 570 / 1188 | 570 / 1172 | 570 / 1171 |
| stride | 226 / 218 | 572 / 1173 | 586 / 1179 | 596 / 1187 |
| squat | 0 / 0 | 572 / 1170 | 593 / 1186 | 591 / 1198 |
| toe bend | 829 / 1262 | 652 / 1179 | 652 / 1177 | 646 / 1177 |

E0 在 `toe_bend` 中只转脚骨、不转脚趾，而人体脚趾已经弯曲，因此出现最大穿入；这正是硬铰链基线的预期失败模式。`squat` 的 E0 数值降为 0 是因为髋/膝/踝姿态把刚体脚与袜壳带离当前人体采样区域，不代表 E0 变形更合理。

### 4.5 靴子绑定对照与靴子自交

靴子绑定峰值：

| 绑定 | E0 最大靴相交 | E1 最大靴相交 | E2 最大靴相交 | E3 最大靴相交 |
|---|---:|---:|---:|---:|
| rigid_foot | 1180（neutral/Boot_Upper） | 1180 | 1180 | 1180 |
| weight_transfer | 1271（tiptoe/Boot_Upper） | 1190（ankle -30°） | 1189（ankle +30°） | 1201（ankle +30°） |

靴子自身非相邻三角对（所有姿态、两种绑定的最大值）：

| 部件 | rigid_foot | weight_transfer |
|---|---:|---:|
| Boot_Sole | 52（25 个受影响三角） | 52（21 个受影响三角） |
| Boot_Upper | 0 | 0 |
| Boot_Heel | 0 | 0 |
| Boot_Buckle | 0 | 0 |

`Boot_Sole` 的 52 对尚未做踏步凹槽/鞋底花纹语义过滤，可能是真实几何重叠，也可能是花纹/装配接触；不能直接称为鞋面折叠。跨 `Boot_Upper/Boot_Sole/Boot_Heel` 的装配接触被单独保留为部件间相交，不计入“同一靴子自折叠”。

### 4.6 12 帧真实骨骼行走循环

步态由原生 `upperleg01.L/lowerleg01.L/foot.L` 骨骼角度驱动，12 帧。以下为外袜“人体相交对 / 靴相交对”逐帧：

```text
E0: body 66,495,0,0,0,296,575,325,0,0,0,8
    boot 176,968,0,0,0,452,3558,1738,0,0,0,0
E1: body 570,570,570,570,570,570,570,570,570,570,570,570
    boot 3358,3218,3216,3220,3272,3458,3551,3455,3434,3433,3476,3500
E2: body 570,570,570,570,570,570,570,570,570,570,584,592
    boot 3359,3231,3223,3223,3282,3460,3550,3442,3426,3423,3481,3498
E3: body 588,570,570,570,570,570,570,570,570,594,594
    boot 3369,3233,3234,3233,3291,3462,3544,3439,3439,3427,3474,3498
```

最坏帧：

- E0 内袜：frame 1，483 人体对 / 1019 靴对；外袜 frame 6，575 / 3558。
- E1 内袜：frame 0，92 / 3120；外袜 frame 0，570 / 3358。
- E2 内袜：frame 0，157 / 3118；外袜 frame 11，592 / 3498。
- E3 内袜：frame 10，158 / 3104；外袜 frame 10，594 / 3474。

### 4.7 解释与未解决风险

- E1 的内袜穿入峰值显著低于 E0，说明最近面重心权重比硬铰链更能跟随脚踝/脚趾链；但 E2/E3 的邻域平滑没有形成单调收益，E3 在 toe bend 等姿态的边长拉伸仍约 3.14。
- 外袜在 neutral 已存在约 570 个人体精确相交对和大量靴相交对。这与 Anny 脚型、3 mm 法线偏移、合成靴尺寸/位置及靴内腔余量有关；本轮没有做脚部缩放、靴腔匹配或布料模拟，因此这些绝对值不能作为“量产袜靴无穿模”的证明。
- 靴子的 `inner/outer` 是基于脚轴/踝-趾线段的几何启发分类，鞋口开放和鞋底花纹会产生 unknown；正式报告应补法线朝向、Solidify 原始层和剖面验证。
- 动态循环是程序化步态，不是捕获运动数据；但骨骼矩阵、顶点组和 Armature modifier 均为 Blender 原生 LBS。

---

## 5. 负控结果

| 负控 | 操作 | 实测 | 判定 |
|---|---|---|---|
| 权重全丢 | 骨权重清零并保持手臂姿态 | 306 三角对；75 个内点；最大穿入 21.61 mm；1 个 unknown | 检出 |
| 只动人体、服装静止 | 身体摆踝部姿态，袜壳保持 rest | 306 三角对；75 个内点；最大穿入 21.61 mm | 检出 |
| 正确外置无接触正控 | 袜壳沿 +X 外移 0.25 m | 0 三角对、0 内点、0 unknown | 通过 |
| 开口壳 + 翻面法线 | 保留 40 条边界边并反转面绕序 | `signed_volume_classification=unknown_rejected`；raw triangle intersection 仍保留 | 拒绝误判通过 |

开口袜壳不被允许给出“袜体内部/外部”的确定体积结论；人体封闭体的射线奇偶和精确三角相交仍可独立工作。

---

## 6. 门禁、顺序与 f0d2dcd 口径

### 6.1 fast 测试

实际命令：

```bash
python3 run_tests.py --fast
```

结果：

```text
Ran 923 tests in 231.597s
OK
=== unit tests: PASS in 249.6s ===
```

runner 明确输出：

```text
Not run (fast gate): Blender/browser suites, perf probes and opt-in suites;
run `python run_tests.py --strict --keep-going` locally before release.
```

因此 fast 的 923 是纯 Python/unit 测试数，不包含 Blender 套件。Blender 侧另行运行了新增精确测试、`test_primitives_stress.py`、`test_course.py`、`test_folding_stand.py`，均通过。

### 6.2 Blender 排序证据

runner 排序键：

```python
key = lambda group, module: (
    orders[group].get(module) is None,
    orders[group].get(module) or 0,
    module,
)
```

即先按是否有 order，再按数值 order，最后按模块文件名。

`python3 -c "import run_tests; print(run_tests.SUITES['blender'])"` 的相关尾部：

```text
17 test_cursor_pivot_exact
18 test_expressiveness_audit
19 test_circle_vertices
20 test_course
```

指令头：

```text
tests/test_cursor_pivot_exact.py  -> # test-suite: blender order=26
tests/test_circle_vertices.py     -> # test-suite: blender order=27
tests/test_course.py              -> # test-suite: blender order=27
```

`test_cage_motion.py` 也是 order=27，但它是 `unit geometry`，不在 Blender 组。Blender 组内同 order 的 `test_circle_vertices.py` 字典序在 `test_course.py` 前，`test_course.py` 是当前发现顺序的最后一项。

### 6.3 f0d2dcd 提交信息差异

`git show -s --format=%B f0d2dcd` 原文包含：

```text
- tests/test_circle_vertices.py (blender order=28)
```

文件实际第一行：

```text
# test-suite: blender order=27
```

当前 `origin/master` `5a1e5df` 仍保留 order=27。结论：提交信息中的 `28` 是历史描述错误；代码门禁以文件 directive 和 runner 实测为准。没有为了匹配错误提交信息而把 order 改成 28，因为那会使该测试晚于当前 course 锚点/既有顺序语义。

### 6.4 文档契约

本轮未新增/修改 engine command、`command_catalog.py` 或课程 manifest。`python3 scripts/doc_contract.py --check` 通过，工作区没有产生 docs 漂移。

---

## 7. 改动文件与复现命令

### 7.1 代码/测试

- `engine/film.py`：G 轴引导使用当前 cursor pivot；1 行通用修复。
- `tests/test_cursor_pivot_exact.py`：新增 order=26 的 Blender 精确回归，覆盖对象/编辑 G/S/R、median、preview/native。
- `courses/sock-loop/tools/uv_experiment.py`：UV 探针。
- `courses/sock-loop/tools/anny_skin_collision_probe.py`：Anny 权重、E0–E3、原生 LBS、精确相交、动态步态和负控探针。
- `docs/SOCKBOOT-RELIABILITY.md`：本报告。

`build/` 下 blend、npz、json、log、png 等均为本地产物，不入库。未修改 `courses/sock-loop/sock-loop.json`、`courses/boot-sole/boot-sole.json`、`docs/INDEX.md` 或 `docs/index.d/*`。

### 7.2 一键复跑

```bash
cd /home/user/motion-studio-sock-c

# Pivot
python3 tests/test_cursor_pivot_exact.py --blender /home/user/bin/blender

# UV（先有 sock/boot native 产物）
/home/user/bin/blender -b build/sock-loop-native/out/model.blend \
  --python courses/sock-loop/tools/uv_experiment.py -- \
  --out build/uv/sock.json
/home/user/bin/blender -b build/boot-sole-native/out/model.blend \
  --python courses/sock-loop/tools/uv_experiment.py -- \
  --out build/uv/boot.json

# 权重/碰撞/负控/动态
/home/user/bin/blender -b build/boot-sole-native/out/model.blend \
  --python courses/sock-loop/tools/anny_skin_collision_probe.py -- \
  --reference /home/user/sockboots-data/anny-reference/anny_reference.npz \
  --out build/anny-collision/report.json

# 门禁
python3 run_tests.py --fast
```

### 7.3 未解决风险

1. Anny 脚型与合成靴基线未做尺度/内腔匹配，绝对靴碰撞数偏高；需要统一坐标系、脚长/踝高和靴腔余量。
2. 袜壳是法线偏移的开放壳，不是布料/软组织模拟；E2/E3 平滑没有单调改善穿模，仍需姿态感知权重、关节修正或布料求解。
3. 靴底 52 个自交候选未做花纹/装配语义过滤；需要剖面或相邻三角排除规则。
4. UV 接缝失败与硬表面镜像岛说明引擎外探针只能给现状证据；进入引擎前需要 seam graph、UV 朝向和 texel budget 契约。
5. 动态循环为程序化步态；若要真实行走证据，应接入捕获骨骼/动画或课程已有 stride 数据。
