# 路线 D：第一个可穿戴套装（Anny 人体 + 过膝袜 + 短靴 + JK 裙）与真实骨骼行走

> 实验记录（2026-12-23）· 分支 `exp/sock-d`（基于 `origin/master` `6e81c5a`）
> 脚本：`workbench/wearable-set/precompute_tubes.py`、`workbench/wearable-set/assemble_walk.py`
> 实测产物（不入库）：`build/wearable-set/report.json`、`rig.npz`、`wearable-set.blend`、`views/*.png`
> 这是**集成型探针**，目标是“能站、能走、有真实测量与截图”的最小闭环，不是生产级服装/步态系统。

## 0. 结论先行（诚实版）

1. **套装已在同一 canonical 场景装配并完成 12 帧真实骨骼驱动行走**：Anny 人体 + 原生 Armature LBS、E5-D 过膝袜筒与靴筒（numpy DQS）、B 路短靴（鞋面/鞋底/脚袜，刚性绑 `foot.R`）、适配后的 JK 百褶裙（大腿+骨盆 LBS）。静立与 4 个行走相位共 **9 张 Workbench 截图**。
2. **行走是真的**：仅驱动右腿/左腿的 `upperleg/lowerleg/foot` 骨（髋 ±22°、膝 6–42°、踝 ±11°，两腿反相，骨盆固定），右脚骨世界位移最大 **0.571 m**，人体评估网格相对静止最大位移 **0.660 m**；`pose()` 骨矩阵误差 < 1e-5（脚本断言）。截图可见前摆腿、屈膝、抬脚与裙摆随动。
3. **没有得到“全清碰”的套装**。关键实测（详见第 5 节）：
   - 人体–过膝袜、人体–E5-D 靴筒：静态/行走 **0 三角相交、0 穿入深度**（静态稠密间隙 3.98 / 9.5 mm 目标档）。
   - 人体–JK 裙：静止 0；行走最坏 **13 个相交三角、约 0.36 mm** 穿入（`walk_07/08`），与 A 路已知“大角度大腿裙体穿插”同量级，本步态幅度更小但未消除。
   - 人体–B 鞋面：静止 16 个/1.35 mm；行走最坏 **147 个/14.36 mm**（`walk_08`），刚性脚靴在踝摆动时与小腿/鞋面自接触。
   - 人体–B 鞋底：**366 个/6.84 mm** 基本恒定（鞋底与脚底的接地/重叠构造，无脚-底间隙求解）。
   - **E5-D 靴筒与 B 鞋面在踝部接口大面积相交：静止 1171 对**（行走 910–1171），是当前最主要的装配缺口。
   - B 脚袜对全身人体的稠密探针报 802 相交/最深 29–48 mm，但 **B 自有脚-袜 oracle 为 0 相交、均值间隙 3.85 mm**；差异来自测量范围（提取脚片 vs 全身）、脚底接地重叠与开放壳射线奇偶的保守性，见第 6 节。
4. **推荐的最小可行组合**：B 路整只短靴（鞋面+鞋底+脚袜）+ 起点上移到 B 袜口的 E5-D 过膝袜 + JK 裙。该组合在静止时袜–鞋面/袜–靴筒/裙–靴均为 0 相交；行走中仅剩 B 脚袜口与 E5-D 袜的小量交叉（最坏 104 对）和刚性鞋面-人体接触。**E5-D 高靴筒与 B 低帮鞋的踝部接口需要对齐/裁切或二选一，未做生产级过渡。**
5. **单侧**：B 路只衍生了右脚（`neutral.R`），E5-D 管也镜像到右腿；左腿为裸腿、无靴袜。这是“第一个”单侧套装，不是成对成品。

---

## 1. 资产来源、坐标系与哈希

| 资产 | 来源 | 本轮处理 |
| --- | --- | --- |
| Anny 人体/骨架 | `/home/user/sockboots-data/anny-reference/anny_reference.npz`（sha256 `90d28d9d…`，13718 顶点/13710 四边面/104 骨） | 直接使用；`neutral_rest_vertices` 已是 **canonical**（右腿 +X、+Y 朝前、z 上，地面 z=−0.81941664），`source_to_canonical=diag(−1,−1,1,1)` 仅为元数据。`workbench/body-gt/blender_anny_binding.py::build/pose/measured` |
| E5-D 过膝袜/靴筒 | `workbench/body-gt/e5d_pose_optimized.py`（`build_tube/transfer_weights/smooth_weights/dqs`），E5 权重/截面来自 `e5_independent_sock.py` | 对**冻结 canonical 中性人体**重建（不做 E5-D main 里的 5% 腿伸长），`surface_interp` 权重 + Laplacian k=4，numpy DQS 逐帧变形。见第 3 节三处集成适配 |
| B 路短靴 | 只读复制 `/home/user/motion-studio-sock-b/build/foot-last/neutral-R-assembly.blend` 与 `foot_last_report.json` 到 `build/wearable-set/footlast/`（未改 B worktree） | 局部脚帧→canonical：`x_world=x_local+0.1710854023694992`，`z_world=z_local−0.8194166421890259`，y 不平移；网格顶点烘焙平移；`Boot_Short_Upper/Boot_Sole/Sock_RealDerivative` 分别刚性绑 `foot.R`（单骨 LBS）。`Anny_FootRegion` 为脚提取片、`Last_Flat_Control` 为鞋楦控制笼，不纳入穿戴碰撞 |
| JK 百褶裙 | `engine/native_replay.py courses/skirt/skirt.json` → `build/skirt-replay.py`；Blender 执行得 `build/skirt-baseline/model.blend` | `courses/skirt/variants/fit_real_body.py::fit_body` 适配腰线（`spine04` 头高 +0.000123 = **z 0.1178809**），`real_body_rig.install` 绑共同祖先骨盆+左右大腿（`max_weight=0.70`，裙腰 32 顶点钉骨盆） |

输入文件 sha256（写入 `report.json`）：reference `90d28d9d…`、`rig.npz` `b0780daa…`、footlast blend `73a52765…`、skirt baseline `21266e6f…`。

**B 对齐独立验证（静止，B 顶点到全身 BVH 最近距离）**：

| B 部件 | 中位 mm | p95 mm | max mm | 错误 x 符号对照中位 mm |
| --- | ---: | ---: | ---: | ---: |
| Sock_RealDerivative | 3.267 | 28.451 | 56.92 | 8.380 |
| Boot_Short_Upper | 16.882 | 55.672 | 68.645 | 21.398 |
| Boot_Sole | 21.988 | 40.353 | 47.316 | 23.647 |

靴面/鞋底的较大最近距离主要来自鞋帮上口、鞋底楔形与脚的间隙（B 自有 oracle 均值：鞋面 10.48 mm、鞋底 31.54 mm、脚袜 3.85 mm）。渲染侧视与 B 报告的 `x_center/z_ground` 一致，未做额外平移/旋转。

> B 报告（`foot_last_report.json`，`phenotypes.neutral.R`）自带脚-袜/鞋-袜/装配碰撞均为 **0 三角相交、0 inside 顶点**：脚袜最近间隙 min 0.147/mean 3.854 mm；短靴 `sock_collision` 与 `assembly_collision` 均 0；鞋底 `sock_collision` 0。注意其 `signed_gap_min` 对开放壳可到负值（如鞋面 −11.68 mm）但相交/inside 仍为 0——开放壳的“有符号距离”不是穿入深度。

---

## 2. 行走骨骼参数与真实位移证据

12 帧、相位 `φ=2πf/12`，两腿反相 `φ+π`；每腿依次施加 `upperleg01→lowerleg01→foot` 的局部 X 旋转（canonical 下正 X 旋转把脚带向 +Y 前方）：

- 髋：`22·sin φ`（±22°）
- 膝：`6 + 36·max(0, sin φ)`（6–42°，摆动相屈曲）
- 踝：`11·sin(φ+0.55)`（约 ±11°）
- 骨盆/根骨：**静止在 rest**，无根位移、无 IK 着地求解（脚本与报告均注明）。

每帧用 `blender_anny_binding.pose(rig,names,parents,rest,target)` 写绝对骨矩阵；`pose()` 内部由父级目标反算 `matrix_basis`，并返回矩阵误差。13 个采样（rest+12）最大骨矩阵误差均 < 1e-5。

**脚骨世界位移（相对 rest，m）**，R 侧：

```
f0 0.042  f1 0.315  f2 0.505  f3 0.571  f4 0.505  f5 0.315  f6 0.042
f7 0.110  f8 0.220  f9 0.260  f10 0.220 f11 0.110
```

人体评估网格相对静止的最大顶点位移（numpy LBS 独立复算）：`0.064, 0.372, 0.588, 0.660, 0.581, 0.363, 0.064, 0.372, …`，证明摆姿确实被执行且网格随骨变形，而非仅改矩阵。截图 `03/06/09_side.png` 可见前摆/屈膝/落脚相位。

---

## 3. 装配方法与三处集成适配（相对 E5-D 原脚本）

1. **选侧镜像**：E5-D 的 `section_loop` 在原始 anny 帧（右腿 −X）取到的是 −X 轮廓；canonical 人体右腿在 +X。`precompute_tubes.py` 对生成的管几何做 `x→−x`，并把权重列按 `.L↔.R` 成对置换（骨盆/脊柱等中轴骨不变）。Anny 中性人体左右镜像对称，镜像后静态稠密间隙不变（袜 3.975 mm、靴目标档 9.5 mm 见下）。
2. **袜起点上移到 B 袜口**：B 脚袜（`Sock_RealDerivative`）实际延伸到局部 z≈0.317（世界 **−0.503**；报告环测 `sock_top_z_m=0.285`）。E5-D 过膝袜原本从踝上 20 mm（z≈−0.729）起，会与 B 脚袜在整个小腿下段双层重合。本轮回把 E5-D 袜底设为 **z=−0.515**（仅与 B 袜口少量重叠），脚/踝包裹交给 B 袜壳；袜顶仍为膝上 10 cm（z≈−0.250）。
3. **靴筒外层层叠间隙**：E5-D 原靴筒目标是相对人体 4.0 mm 内壁间隙（与袜同半径，二者同心）。本轮回把靴筒目标内壁间隙提高到 **9.5 mm**，使其位于袜外（袜外表面约离体表 7 mm）。这是**穿戴层叠适配**，不是 E5-D 发布的 4.0 mm 单壳验收值；DQS/k=4 平滑权重与几何生成流程不变。

袜/靴均写入 104 个骨顶点组（`add_bone_groups`），但**不挂 Armature 修改器**：其逐帧顶点由 E5-D 的 numpy DQS（平滑 k=4）直接计算并写回网格，避免与原生 LBS 双重变形。B 三件套与裙使用 Blender 原生 Armature LBS。因此本套同时包含 **DQS（袜/靴筒）与 LBS（人体/B 靴/裙）** 两种蒙皮，报告与截图均按此口径，不宣称全场景统一蒙皮。

裙绑定复用 `real_body_rig.install`：裙身按深度/左右平滑权重（`max_weight=0.70`，不跨腿），裙腰 32 顶点钉 `root`，腰带全钉骨盆；裙评估网格含 Solidify 厚度。

---

## 4. 测量方法（不止顶点距离）

- 每帧从 depsgraph 取**评估后世界坐标**（裙含实体化、B 件含 Armature），四边面/多边形三角化。
- 三角相交：`mathutils.bvhtree.BVHTree.overlap` 宽相 + `engine.geometry_math.triangles_intersect` 精确谓词；自交排除共享边/邻接三角。
- 人体–服装深度：对服装**顶点+边中点+面心**稠密采样，用 `real_body_clearance.BodyClearance` 的闭体射线奇偶（3 方向+立体角回退）判定 inside，报告最大/95 分位穿入深度与外侧最小间隙。
- 服装–服装为开放壳（袜口/靴口/鞋底边界），**不存在可靠的闭体“穿入深度”**：只报精确相交对数、宽相候选数、最近面间距；`worst_penetration_proxy_mm` 是最近面法向有符号距离代理（负=位于外法向内侧），**无相交时该值可达 30 mm 量级，仅为近距代理，不得解读为穿入深度**。
- 采样阈值：最近距离 >50 mm 跳过射线奇偶（远距点直接记外侧间隙）。
- 每帧结果写入 `report.json` 的 `walk_frames` 与 `worst_table`（含 rest + 12 帧的逐帧曲线）。

---

## 5. 碰撞结果

### 5.1 人体–服装（闭体射线深度可信）

| 部件对 | 静止相交 / 最深 mm | 行走最坏（帧）相交 / 最深 mm | 逐帧相交数（rest, f0–f11） |
| --- | ---: | --- | --- |
| 人体–E5D 过膝袜 | **0 / 0** | 0 / 0 | 全 0 |
| 人体–E5D 靴筒（9.5 mm 层叠档） | **0 / 0** | 0 / 0 | 全 0 |
| 人体–B 鞋面 | 16 / 1.35 | **147 / 14.36**（f8） | 16,107,132,134,132,93,16,112,140,147,128,96,16 |
| 人体–B 鞋底 | 366 / 6.84 | 366 / 6.84（恒定） | 366,366,366,366,366,360,366,360,366,366,366,360,366 |
| 人体–B 脚袜（保守全身探针） | 802 / 29.22 | 802 / **48.45**（f2） | 802,517,519,523,525,518,726,548,527,530,533,554,770 |
| 人体–裙身 Skirt_Main | 0 / 0（外侧最小 0.185 mm） | **13 / 0.36**（f7–f8） | 0,0,10,10,10,10,10,0,13,13,11,13,13 |
| 人体–裙腰 Skirt_Waistband | 0 / 0 | 0 / 0 | 全 0 |

> 裙的 13 个相交三角与 A 路记录的“左 30°/50° 大角度”问题同源；本步态髋幅 ±22°、膝屈到 42°，仍有少量裙-腿接触，深度 <0.4 mm，属可接受探针量级但不是零碰撞。

### 5.2 服装–服装 / 自交（开放壳：以精确相交对数为准）

| 部件对 | 静止相交 | 行走最坏（帧） | 说明 |
| --- | ---: | ---: | --- |
| E5D 袜–E5D 靴筒（外层层叠后） | **0** | 0 | 未改间隙时同半径同心为 18232 对；9.5 mm 内层目标后消除 |
| E5D 袜–B 鞋面 | 0 | 0 | — |
| E5D 袜–B 脚袜（袜口重叠） | 0 | **104**（f4） | 行走踝部摆动时两层袖口小量交叉 |
| **E5D 靴筒–B 鞋面（踝部接口）** | **1171** | 1171（rest）；行走 910–1171 | **当前最大装配缺口**：高筒与低帮鞋在踝部体积重叠/交叉，需裁口、对齐截面或二选一 |
| E5D 靴筒–B 鞋底 | 0 | 0 | — |
| B 鞋面–B 鞋底 | 0 | 0 | 装配贴合（开放壳法向代理值不代表相交） |
| B 鞋面–B 脚袜 | 0 | 0 | B 自有脚-鞋碰撞亦为 0 |
| 裙–靴筒 / 裙–鞋面 / 裙–袜 | 0 | 0 | 裙摆与靴在本步态下无接触 |
| 自交：袜 / 靴筒 / B 鞋面 / 裙身 | 0 | 0 | 全帧 0（裙为评估后实体网格） |

逐帧完整字段（含每对的候选宽相对数、稠密采样数、外侧间隙、法向代理值）在 `build/wearable-set/report.json` 的 `worst_table` 与 `static_rest.metrics`。

### 5.3 行走位移曲线（脚骨世界位移 m，R/L）

R：`0.042,0.315,0.505,0.571,0.505,0.315,0.042,0.110,0.220,0.260,0.220,0.110`（L 反相）。骨盆固定、无根运动，因此脚的前后/上下变化是摆腿弧与屈膝的组合，**不是带位移的真实步态循环**（脚可能在摆动相离地、支撑相穿地；未做地面/IK）。

---

## 6. 测量口径的已知限制（避免误读）

- **B 脚袜“802 相交/48 mm”与 B 自有 0 相交的差异**：B 的 oracle 只对**提取的右脚脚片**（`Anny_FootRegion`，约 1203 顶点）测袜，且袜底位于鞋底楔形上方、脚底接地关系未做间隙求解；本轮回对**完整闭体人体 + 行走姿态**用射线奇偶+精确三角谓词，并把鞋底/脚趾接地重叠计入。最近面法向抽查中 B 鞋面顶点相对人体外法向点积全为正、中位距离 16 mm，因此“48 mm 穿入”更可能是脚底开放边界/接地重叠在保守奇偶分类下的高估，而非鞋面整体嵌入。精确三角对数（802）仍提示脚底/袜底与鞋底区域存在构造性重叠，**未做修复**，需在接入真实鞋-脚贴合时处理。
- 服装–服装开放壳的有符号距离/深度代理**不是体积穿深**；表中未把 ~30 mm 代理值当作穿入。
- E5D 袜/靴为 DQS，人体/B 靴/裙为 LBS；两者在膝/踝大弯曲时的差异未做同帧对照（加分项，未做）。
- 仅右腿有靴袜；左脚裸。B 路无独立高跟/扣件对象：30 mm 跟高是鞋底楔形参数（`heel_lift_m`，`heel40` 变体），`neutral-R` 装配为平跟楔形（鞋底 z 0–8 mm）。
- 裙权重为 A 路线“共同祖先+深度/左右”方案，已知左 30°/50° 有较多相交；本轮 22°/42° 步态下仍有 ≤13 对，未做 corrective cloth。

## 7. 截图

`build/wearable-set/views/`（Workbench 材质色：人体灰、袜蓝、靴棕、裙海军蓝；正交相机）：

- 静止：`rest_front.png`、`rest_side.png`、`rest_threeq.png`
- 行走（walk_00 三视角 + 3/6/9 相位侧视）：`00_front.png`、`00_side.png`、`00_threeq.png`、`03_side.png`、`06_side.png`、`09_side.png`

共 9 张。`build/wearable-set/wearable-set.blend` 保存了静止装配场景（袜/靴为可编辑顶点组+数值 DQS 顶点，B 与裙带 Armature）。

## 8. 复现命令

```bash
cd /home/user/motion-studio-sock-d
# 1) JK 裙 baseline（若 build/skirt-baseline 已存在可跳过）
python3 engine/native_replay.py courses/skirt/skirt.json --out build/skirt-replay.py
/home/user/bin/blender -b --factory-startup --python-exit-code 1 \
  --python build/skirt-replay.py -- --output build/skirt-baseline

# 2) E5-D 袜/靴几何、平滑权重与 12 帧骨矩阵（科学 Python）
/opt/python3.12/bin/python3 workbench/wearable-set/precompute_tubes.py
# -> build/wearable-set/rig.npz, precompute_summary.json

# 3) 装配 + 行走 + 逐帧碰撞 + 截图（Blender）
/home/user/bin/blender -b --factory-startup --python-exit-code 1 \
  --python workbench/wearable-set/assemble_walk.py -- \
  --reference /home/user/sockboots-data/anny-reference/anny_reference.npz \
  --tubes build/wearable-set/rig.npz \
  --footlast build/wearable-set/footlast/neutral-R-assembly.blend \
  --baseline build/skirt-baseline/model.blend \
  --out build/wearable-set
# -> report.json, wearable-set.blend, views/*.png
```

B 产物从只读 worktree 复制（已在 `build/wearable-set/footlast/`）：

```bash
cp /home/user/motion-studio-sock-b/build/foot-last/neutral-R-assembly.blend \
   build/wearable-set/footlast/
cp /home/user/motion-studio-sock-b/build/foot-last/foot_last_report.json \
   build/wearable-set/footlast/
```

## 9. 未解决风险 / 下一步（按优先级）

1. **E5-D 高靴筒 ↔ B 低帮鞋面踝部接口**（静止 1171 相交）：需要统一踝截面、靴筒下摆裁切/外翻、或在同一套装里二选一（推荐先落地“B 整靴 + 上移起点的 E5D 袜 + 裙”的无交叉子集）。
2. **脚底/鞋底接触与 B 脚袜保守误报**：引入真实足底接触/鞋底厚度求解，或把 B 脚袜范围限定到鞋口以上；重测时区分“接地重叠”与“穿入”。
3. **单侧**：镜像生成左脚袜/靴并复制 B 脚最后衍生，形成成对套装。
4. **步态质量**：骨盆固定、无根运动/IK/地面接触，脚在支撑相可能穿地；需要根轨迹+足端 IK 与真实步态周期，再评估裙-腿在更大角度的交叉。
5. **蒙皮一致性**：袜/靴 DQS 与人体/裙 LBS 同屏，膝踝大弯曲时建议做同帧 DQS-vs-LBS 对照（E5-D 已在单骨权重下验证二者差 ~1e-13 mm，但多骨权重下仍建议复测）。
6. 裙的大角度穿插 corrective/cloth 方案（A 路已有 `real_body_corrective`/`real_body_cloth` 实验）可在步态优化后接入。

## 10. 门禁

`python3 run_tests.py --fast`（系统 python3）：

```
Ran 949 tests in 199.981s
OK
unit tests: PASS in 217.5s
```

日志：`build/wearable-set/tests-fast.log`。未改动 `engine/**`、课程 JSON、`docs/INDEX.md`、`docs/index.d/*`。
