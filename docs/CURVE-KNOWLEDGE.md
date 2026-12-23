# 空间曲线与自由曲面建模知识专项 — L5 飘带 / L6 二次元立体发束

> 范围：从 L1–L4 的「二维轮廓 → 三维实体」继续进入「空间曲线 → 自由曲面」。本专项只做资产实验、几何验证、真实 Blender 操作路线与知识迁移；不改引擎、不加 DSL/编辑器/治理框架。
> 固定试穿底座：`/home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend`（统一 JK，99 骨，`Walk_M2M_Female_CC0` 1–34 帧 @24fps，面向 −Y，左腿/左臂在 +X）。
> 几何数据均为 Blender 5.2.5 LTS 实测；除特别注明外单位 mm / cm³。全部资产都是 **未 Apply 的可编辑 Curve 对象**，逐点 `radius`（Alt+S）与 `tilt`（Ctrl+T）仍在。

## 1. 结论速览

| 资产 | 等级 / 角色 | 扫掠路线 | 关键几何证据 | 非破坏性 | 穿戴 / 美术 |
|---|---|---|---|---|---|
| 缎带飘带 `Ribbon_Streamer` | L5 core | Curve Bevel Object + Fill Caps | L=383.2，6 控制点，170° 扭转，1 个 XY 拐点；闭合实体，自交 0，尖端/中段=0.18 | `bevel_object=Ribbon_Streamer_Profile`，Curve 未 Apply | 后脑发带，rest 根外 0、Walk 10 帧 0；缎面 S 形垂带可读 |
| 蝴蝶结尾带 `Ribbon_BowTail` | L5 transfer | Geometry Nodes Curve to Mesh | L=249.6，3 拐点，175° 扭转；体积 7.083 | Curve + `MK_CurveToMesh` 修改器 | 与同源飘带共享同一套参数，仅换中心线/宽厚/收尖 |
| 围巾尾带 `Ribbon_Scarf_Tail` | L5 novel transfer | Curve Bevel Object | L=403.3，宽 75×厚 2.5，近平面（0 拐点），95° 扭转，体积 56.011 | Curve + 隐藏 profile | 证明同一内核可迁移到宽幅低弯薄片；宽尾端 taper 0.316 ≤ 0.35 |
| 二次元立体发束 `HairLock_S_Strand` | L6 core | Curve Bevel Object | L=298.9，26×9 叶片截面，2 个 S 拐点，105° 扭转，收尖 0.125；自交 0 | Curve + 隐藏 profile | 头顶 S 形呆毛；静息/行走零碰撞；第一次 24×12 太圆，改 26×9 + 棱脊 0.42 后发束棱线成立 |
| 左刘海发束 `HairLock_Bang_L` | L6 transfer | Curve Bevel Object | L=152.3，20×7，2 拐点，50° 扭转，体积 9.718 | Curve + 隐藏 profile | 同一发束参数语言缩短并弱扭转，不是新建生成器 |
| 弯曲装饰角 `Ornament_CurvedHorn` | L6 novel transfer | Curve Bevel Object | L=184.9，22×14 角形截面，最大曲率 82.5 m⁻¹、最小曲率半径 12.1 mm，180° 扭转，尖端 0.059 | Curve + 隐藏 profile | 检验高曲率 + 强收尖 + 强扭转的陌生物件迁移 |

**核心升级**：所有可见几何都来自 Blender 原生 `Curve` 的中心线 + 截面 profile（或 GN `Curve to Mesh`）+ 原生 `twist_mode='MINIMUM'`；程序只写「中心线点、宽度/厚度、半径键、扭转键、分辨率」，不手写最终顶点，也不默认 Apply。

**验证器自身也受负控检验**：开放轮廓、170° 扭转跳变、无收尖发束、中心线自交飘带都被对应结构门禁拒绝（§6）；全部 6 件主资产 `closed_manifold=true, boundary_edges=0, self_intersections=0`；GN 与原生飘带体积差 −1.4×10⁻⁵ %、顶点差 0；统一 JK 上发束与飘带在 Rest + Walk 10 帧根外精确相交全 0（`wear_metrics.json`）。

## 2. 一键复现（小白版）

环境：Linux 云主机，Blender 5.2.5 LTS 位于 `/home/user/bin/blender`；系统 Python 3 用于静态测试。仓库根目录（合并后在 `origin/master`）：

```bash
cd /home/user/motion-studio          # 或任意包含本专项的工作树
B=/home/user/motion-studio-sockboots/build/curve-knowledge
S=workbench/curve-knowledge

# 0) 如没有 build 目录先创建
mkdir -p "$B/renders"

# 1) 6 件资产 + GN 对照 + 4 负控 + 2 条真实人类操作路线（约 5 s）
/home/user/bin/blender -b -P $S/build_assets.py
# 产物：$B/curve-knowledge-assets.blend、assets_metrics.json

# 2) 统一 JK 穿戴：Rest + Walk 10 帧（约 20–40 s）
/home/user/bin/blender -b -P $S/wear_assets.py
# 产物：$B/curve-knowledge-worn.blend、wear_metrics.json

# 3) 资产静帧 13 张（含线框、程序/人类对比、GN/原生对比、负控；约 2 min）
/home/user/bin/blender -b -P $S/render_assets.py
# 产物：$B/renders/01_*.png … 12_wire_hairlock_34.png、render_report.json

# 4) JK 穿戴 5 张（全身、呆毛近景×2、后侧发带、Walk 第 25 帧；约 2.5 min）
/home/user/bin/blender -b -P $S/render_worn.py
# 产物：$B/renders/12_worn_*.png … 16_worn_walk25_curve.png、render_worn_report.json

# 5) 静态证据回归（不需要 Blender；约 0.1 s）
python3 -m unittest tests.test_curve_knowledge -v
```

只补渲染某个资产镜头时可加 `--only 06`（按名字前缀过滤）；渲染脚本不会改几何指标。`.blend` 约 20–30 MB，按仓库惯例不入 git，保存在 `$B/`，可随时按上面 1→2→3/4 复现。入仓证据为 `docs/media/evidence/curve-knowledge/` 下的 4 份 JSON 与 18 张 `.webp`（`.gitignore` 忽略 `*.png`）。

## 3. 从「截面实体」升级到「沿空间曲线扫掠」

### 3.1 一个真正通用的数学模型

定义空间中心线 \(C(s)\)、\(s\in[0,1]\)，弧长 \(L\)。在每个采样点建立正交局部标架 \((T,N,B)\)（切线、宽度方向、厚度方向），再给出随弧长变化的半宽 \(a(s)\)、半厚 \(b(s)\)，扫掠曲面为：

\[
P(s,\theta)=C(s)+a(s)\cos\theta\,N(s)+b(s)\sin\theta\,B(s),\quad \theta\in[0,2\pi)
\]

对于缎带/薄片，截面是「宽 \(2a\) × 厚 \(2b\)」的闭合圆角矩形或椭圆（\(2b\ll 2a\)）；对于发束，截面是叶片形：沿宽度方向中间起棱脊、两侧收薄，尖端半径倍率趋近 0.08–0.12，从而得到二次元发束的刃状发梢，而不是圆柱尾端。扭转由标架绕切线旋转角 \(\tau(s)\) 控制（Blender 的 `tilt` / Ctrl+T），收尖由逐点半径倍率 \(r(s)\) 控制（Blender 的 `Set Curve Radius` / Alt+S）。

### 3.2 为什么是旋转最小化标架，而不是 Frenet 标架

Frenet 标架由 \(N = T'/|T'|\) 定义，在曲率为 0 或经过拐点（曲率变号）时 \(N\) 会突然翻转 180°；用它做截面扫掠，薄片会在拐点处被拧成麻花。Blender 的 `Curve.twist_mode='MINIMUM'` 使用旋转最小化（近似平行移动 / Parallel Transport）标架：相邻切线间只做最小旋转，没有曲率分母，拐点处保持连续。

本专项在每件资产上都同时记录两种标架的实测最大步进角（相邻采样帧）：

| 资产 | 弧长 mm | 最大曲率 m⁻¹ | 拐点数 | 平行移动最大步进 | Frenet 最大步进 | Frenet 翻转次数 |
|---|---:|---:|---:|---:|---:|---:|
| `Ribbon_Streamer` | 383.2 | 28.4 | 1 | 1.74° | 179.8° | 3 |
| `Ribbon_BowTail` | 249.6 | 40.8 | 3 | 1.70° | 179.9° | 3 |
| `Ribbon_Scarf_Tail` | 403.3 | 16.8 | 0 | 1.09° | 179.8° | 3 |
| `HairLock_S_Strand` | 298.9 | 30.0 | 2 | 2.74° | 179.8° | 2 |
| `HairLock_Bang_L` | 152.3 | 37.8 | 2 | 2.47° | 179.9° | 2 |
| `Ornament_CurvedHorn` | 184.9 | 82.5 | 1 | 1.93° | 179.9° | 2 |

结论：即使只有 1 个拐点，Frenet 也已经在采样上出现 ~180° 跳变（3 次翻转是因为进出拐点各一次 + 结束）；平行移动标架全程 <3°，因此曲线截面扫掠应默认用 `MINIMUM`，不要手写 Frenet。

### 3.3 数学概念 ↔ 人类建模操作 ↔ Blender 程序化表达

| 数学概念 | 人类 Blender 操作 | 程序化表达（本专项实测） |
|---|---|---|
| 中心线 \(C(s)\) | 编辑 Bezier 控制点 / 自动手柄 | `Curve` 的 BEZIER spline；Catmull-Rom 切线生成 FREE 控制柄 |
| 截面宽度/厚度 \(a(s),b(s)\) | Alt+S 调整曲线半径 | 逐点 `bezier_points[i].radius`（GN 需 `Named Attribute("radius")`，见 §7） |
| 截面方向 \(\tau(s)\) | Ctrl+T 倾斜 | 逐点 `bezier_points[i].tilt` + `twist_mode='MINIMUM'` |
| 截面扫掠 | 曲线 Data → Geometry → Bevel Object | `bevel_mode='OBJECT'` + 隐藏 profile Curve；或 GN `Curve to Mesh` |
| 薄片厚度 | 平面曲线 + Solidify | 本专项把 1.6–2.5 mm 厚度直接做进闭合圆角矩形 profile（同样是可编辑参数，无需 Apply） |
| 封口 | Fill Caps | `use_fill_caps=True`（原生）；GN 用 Curve to Mesh 的 `Fill Caps=True` |
| 曲面细分 | Subdivision Surface / 改 `Resolution U` | `resolution_u=14–16`，保留在 Curve 数据上可继续调 |

> 工程取舍：对飘带这类薄片，本专项没有叠加 `Solidify` 修改器，而是用闭合的 38×1.8 mm 圆角矩形 profile 作为 Bevel Object —— 它等价于薄片 + 厚度，但仍是「一条中心线 + 一个截面」的非破坏参数；如果后续要做布料/细分，可保留中心线另挂 Solidify/Subsurf。这样避免 1.8 mm 薄片在拐折处 Solidify 自交，也让 GN 与原生两条路线共用同一个截面定义。

## 4. 程序化内核：`curve_lib.py`

`workbench/curve-knowledge/curve_lib.py` 只做四件事，不造新引擎：

1. **截面**：`make_profile_curve(name, kind, width_mm, thickness_mm)` 生成隐藏的 BEZIER 闭合 profile：
   - `ribbon`：圆角矩形，圆角 0.28×厚度，保持 1.8 mm 薄片边缘高光；
   - `leaf`：叶片形，宽中轴起棱脊 `ridge=0.42×半厚`，两侧收薄，制造发束刃线；
   - `horn`：更厚、圆中带棱的角形，`ridge=0.55`。
2. **中心线**：`centerline_handles(points)` 对给定点做 Catmull-Rom 切线估计，写成 BEZIER `handle_left/right`，`handle_type='FREE'`，使中心线只由少量控制点决定且可手工继续拖动。
3. **非破坏扫掠**：
   - `build_curve_sweep(route='curve')`：创建 BEZIER Curve，写入逐点 `radius`/`tilt`/handles，挂隐藏 profile 作 `bevel_object`，`use_fill_caps=True`，`twist_mode='MINIMUM'`；
   - `route='gn'`：同一条 Curve + Geometry Nodes 修改器（`Curve to Mesh` + `Object Info(profile)` + `Named Attribute("radius") → Scale` + `Fill Caps`），不设 bevel_object。
   - 资产对象写入自定义属性 `mk_curve_spec`，保留全部创作参数；没有 `transform_apply`、没有把 Curve 转成 Mesh。
4. **审计**：`audit_asset` 读取评估后的网格做焊接、闭合/边界、Euler/亏格、自交精确三角对、截面尺寸收尖、中心线弧长/曲率/拐点、平行移动 vs Frenet 稳定度、`non_destructive` 结构快照。审计只在**分析副本**上焊接，不改资产本身。

复用的已有实现：`workbench/modeling-knowledge/mk_lib.py` 的 `triangles_intersect`、`exact_intersections`、`make_material`、材质与 BVH 工具，没有重写三角形相交。

## 5. L5 飘带与 L6 发束逐件拆解

### 5.1 `Ribbon_Streamer`（L5 core，Curve 原生路线）

- **结构推导**：一条从左上肩侧垂到腰际的缎带，必须有真实宽度、薄厚、S 形中心线、沿程扭转和尖锐尾端。参数：宽 38 mm、厚 1.8 mm、6 个中心线控制点，半径键 `[0.82, 1.0, 0.92, 1.0, 0.78, 0.18]`，扭转键 `[0, 25, 65, 105, 140, 170]°`，`resolution_u=16`。
- **几何结果**：L=383.2 mm，verts=1944，faces=1964，vol=17.758 cm³，尖端/中段宽度比 0.18，1 个 XY 拐点，最小曲率半径 35.2 mm；闭合流形、Euler=2、孔 0、自交 0。
- **数学要点**：\(a(s)\) 由 6 个半径键沿弧长插值，\(\tau(s)\) 由 6 个 tilt 键线性推进，最大单键扭转 40°；拐点处 `MINIMUM` 标架不翻转（1.74° 步进）。
- **美术反馈**：缎面高光沿 S 形脊线连续，170° 扭转让正面从宽面过渡到侧棱，尾端尖角清晰；渲染 `01_ribbon_streamer_34.png`、线框 `11_wire_ribbon_34.png`。
- **非破坏性**：`curve_editable=true`，`bevel_object="Ribbon_Streamer_Profile"`，`modifiers=[]`，`data_applied=false`；profile 在隐藏集合 `MK_Curve_Profiles`。

### 5.2 `Ribbon_BowTail`（L5 transfer，Geometry Nodes 路线）

- **迁移关系**：与飘带同一套「中心线 + 半径键 + tilt 键 + 闭合 ribbon profile」，缩短到 L=249.6 mm、宽 26×1.6 mm，中心线变成 3 个拐点的蝴蝶结尾带；没有写专用生成函数。
- **几何结果**：verts=1704，faces=1682，vol=7.083 cm³，尖端比 0.163，175° 扭转，最大曲率 40.8 m⁻¹；闭合、自交 0。
- **为什么用 GN**：验证「不依赖 bevel_object 的非破坏路线」也可用，并暴露 Blender 5.2 的一个真实坑：GN `Curve to Mesh` 默认**不读取 Curve 点半径**（实测体积 8.258 vs 原生 2.805 cm³，早期探针）；把 `Named Attribute("radius")` 接到 Curve to Mesh 的 `Scale` 输入后，体积 17.35248 vs 原生 17.35248（同源对照误差 −1.4×10⁻⁵ %）。尝试 `Set Curve Radius` 节点并不能修复，因为点半径不是它写的属性。
- **非破坏性**：`modifiers=[{"name":"MK_CurveToMesh","type":"NODES","node_group":"Ribbon_BowTail_CurveToMesh"}]`，Curve 数据 `bevel_mode='ROUND'`、未 Apply。

### 5.3 `Ribbon_Scarf_Tail`（L5 novel transfer）

- **迁移距离**：宽 75×2.5 mm（是主飘带的 2 倍宽、更厚更软），L=403.3 mm，几乎无 XY 拐点（0），95° 缓慢扭转，体积 56.011 cm³。
- **为什么是陌生物件**：宽幅围巾尾带更依赖「宽截面 + 低曲率 + 小扭转」，仍由同一 `build_curve_sweep` 生成，只改 spec。
- **门禁修正**：围巾天然保留较宽尾端（0.3 半径键），实测 `tip_over_mid=0.316`；最初全局阈值 0.30 会误报为失败。现按角色分流：ribbon/scarf 宽飘带阈值 ≤0.35，发束 ≤0.25（并在测试中分别断言）；负控「无收尖发束」为 1.0，仍被拒绝。

### 5.4 `HairLock_S_Strand`（L6 core）

- **结构推导**：二次元 S 形呆毛，不是圆管：26×9 mm 叶片截面，中间棱脊 0.42×半厚，6 个控制点构成 2 个 S 拐点，半径键 `[0.92,1.0,0.86,0.64,0.38,0.08]`，扭转键 `[0,15,35,60,85,105]°`，`resolution_u=16`。根粗、腰细、发梢收成尖刃。
- **几何结果**：L=298.9 mm，verts=1944，faces=1964，vol=29.387 cm³，尖端/中段=0.125，2 个拐点，最大曲率 30.0 m⁻¹；闭合、Euler=2、自交 0。
- **美术反馈（真实改进）**：首版 24×12 mm + 0.30 棱脊在渲染里像光滑触手，缺少发束刃线；改为 26×9 mm、棱脊 0.42、尾端半径 0.08 后，正面高光出现一条沿 S 的刃脊、发梢更尖。独立渲染见 `04_hairlock_s_34.png`、`04b_hairlock_s_front.png`、线框 `12_wire_hairlock_34.png`。
- **边界**：独立展示时根端是平封口（Fill Caps），穿戴时插入头发 7 mm 隐藏；如要单独当发片摆放，建议再给根端加倒角或渐缩键（未做，记录为风险）。

### 5.5 `HairLock_Bang_L`（L6 transfer）与 `Ornament_CurvedHorn`（L6 novel transfer）

- **刘海**：同一叶片 profile 缩短为 L=152.3 mm、20×7 mm，5 控制点、2 个 S 拐点、50° 扭转、体积 9.718 cm³；验证「不同长度/宽度/扭转强度」只改参数。
- **装饰角**：完全不同的高曲率强收尖件：L=184.9 mm、22×14 mm horn profile、最小曲率半径 12.1 mm、最大曲率 82.5 m⁻¹、180° 扭转、5 控制点、尖端比 0.059、体积 21.49 cm³；仍闭合、自交 0、`tilt` 最大单键 45°（原 50° 被 `max_key_step≤45°` 门禁拒绝，调整中心线扭转键后通过）。证明内核不只会做「软长条」。

## 6. 真实人类 Blender 操作路线 vs 程序路线

人类路线不是伪代码：`build_assets.py` 在 Blender 里实际执行 `bpy.ops`（编辑模式添加/挤出/自动柄/倾斜/半径），把每一步 op 名、结果（FINISHED）记入 `assets_metrics.json.human_route.*.ops_log`，再检查闭合与尺度。

| 路线 | 关键真实 ops（全部 FINISHED） | 控制点/操作 | 结果 | 与程序路线对比 |
|---|---|---|---|---|
| 飘带人类路线 `HumanRoute_Ribbon_Curve` | `curve.primitive_bezier_circle_add(profile)` → `curve.primitive_bezier_curve_add` → `mode_set(EDIT)` → `extrude_move` ×2 → `handle_type_set(AUTO)` → `transform.tilt(35°)` → `curve.radius_set(0.18)`（只选末点）→ `mode_set(OBJECT)` | 13/13 ops | 椭圆 profile 40×2 mm，verts=2928，L=385.2，vol=20.544，闭合、自交 0 | 弧长差 +0.5%；体积差来自椭圆 vs 圆角矩形截面（+15.7%），是截面形状差不是尺度漂移；渲染 `07_compare_ribbon_proc_vs_human.png` |
| 发束人类路线 `HumanRoute_HairLock_Curve` | 同上但 profile 椭圆 26×9 mm，`curve.radius_set(tip=0.10)` 只选末点 | 11/11 ops | verts=3408，L=300.4，vol=29.829，闭合、自交 0 | 与程序 L=298.9 / vol=29.387 接近（+0.5% / +1.5%）；椭圆无棱脊，美术差异见 `08_compare_hairlock_proc_vs_human.png` |

**人类路线踩坑（真实发生）**：
1. 直接给 `bp.co` 赋值后若未全选控制点再 `handle_type_set('AUTOMATIC')`，旧默认手柄 ±0.5 会让弧长变成 ~4.1 m；必须先 `select_all(SELECT)` 再设手柄。
2. `curve.radius_set(0.10)` 前必须只选末点，否则整条发束半径都变成 0.1（体积从 38.8 掉到 0.68 cm³）。
3. `extrude_move` 需要显式传 `CURVE_OT_extrude` + `TRANSFORM_OT_translate` 参数，且 `tilt` 只选后三个点渐进施加，才等于 Ctrl+T 的局部扭转。

## 7. Blender 5.2 评估网格细节与 GN 等价性

1. **Bevel 评估网格有接缝/封口重复顶点**：直接对 Curve 的评估 mesh 统计会出现 `boundary_edges>0` 和相邻面误报自交。`curve_lib.welded_eval_mesh` 在分析副本用 bmesh `remove_doubles(dist=1e-6)` + recalc normals 后，全部有效资产 `closed_manifold=True, boundary=0, self=0`。资产本体仍是 Curve（没有 Apply/Weld）；如果下游要把评估网格送进布尔/布料，请先显式 Weld 或 Realize。
2. **原生 Bevel vs GN Curve to Mesh 的等价性**（同一 `Ribbon_Streamer`）：原生 vol=17.757657 cm³、GN vol=17.757654 cm³，差 −1.4×10⁻⁵ %；顶点数同为 1944；面数 1964 vs 1922（封口三角扇拆分方式不同），两者都闭合流形、Euler=2、自交 0。并排渲染 `09_gn_vs_bevel_ribbon.png` 形状一致。
3. **GN 必须显式传半径**：Curve to Mesh 默认忽略点半径，只有 `Named Attribute("radius")` 接到 `Scale` 才与 Alt+S 等价；否则收尖消失、体积偏大 3 倍。这是本轮最重要的 Blender 5.2 事实之一。

## 8. 负控：验证器能拒绝「看起来差不多」的错误结构

4 个负控在 `MK_Curve_NegativeControls` 集合，同场渲染 `10_negative_controls.png`：

| 负控 | 伪造方式 | 结构读数 | 被哪个门禁捕获 |
|---|---|---|---|
| `open_profile_ribbon` | profile 不闭合（`cyclic=False`） | `closed_manifold=false`，`boundary_edges=74`，verts=888 | 闭合/边界门禁 |
| `twist_jump_ribbon` | 中间 tilt 键突跳 170° | 闭合、自交 0，但 `max_key_step_deg=170°` | 扭转连续门禁 `>45°` |
| `no_taper_lock` | 发束所有半径键=1.0 | 闭合、自交 0，但 `tip_over_mid=1.0` | 收尖门禁 `>0.35`（发束按 ≤0.25） |
| `self_crossing_ribbon` | 中心线自身交叉成环 | 闭合流形、边界 0，但 `self_intersections=10` | 精确三角自交门禁 `>0` |

教训：开放 profile 的渲染在远处看与闭合飘带很像，但边界 74 条边直接暴露；中心线自交也可能保持闭合流形，必须算精确三角对，不能只看拓扑。

## 9. 统一 JK 角色穿戴与 Walk 动态验证

- **绑定方式**：两个穿戴件都保持 **Curve 对象**，`parent=Armature, parent_type='BONE', parent_bone='J_Bip_C_Head'`，刚性跟随头骨；不做网格转换、不加权重。缎带与头发为同色系但分开对象。
- **锚点与嵌入（静息，ray-cast 到 Hair 表面）**：

| 穿戴件 | 锚点（Hair 表面） | 法线/朝向 | 插入 | 缩放 | 根排除球 | 静息根外最小距离 mm |
|---|---|---|---|---|---:|---|
| `HairLock_Worn_S_Worn_Strand`（L6 呆毛） | 头顶 ray hit `(0.012, −0.012, 1.606)`，法线 `(0.095, −0.262, 0.960)` | 根切线朝上 `(0.22, −0.06, 0.97)`，面法线 −Y | 7 mm | 0.74（L≈221 mm，竖立 S 呆毛） | 30 mm | Hair 0.06（根边界），Body 5.72，Face 23.07 |
| `Ribbon_Worn_Streamer`（L5 后脑发带） | 后脑 ray hit `(0.06, 0.0958, 1.56)`，法线 `(0.575, 0.764, 0.293)` | 根切线 `(0.55, 0.62, −0.50)` 向后上方流走 | 4 mm | 0.95 | 28 mm | Hair 0.03（根边界），Body 2.53，Face 95.52 |

> 说明：`full_exact.Hair=20` 是**有意把根端 4–7 mm 插进头发**产生的 20 对三角相交；根排除球外的 `outside_root_exact` 对 Hair/Body/Face/Tops/Skirt/Hair_Strand_L 全为 0，`self_intersections=0`。这不是缺陷，测试也固定断言该设计意图。

- **Walk 10 帧**（1/5/9/13/17/21/25/29/33/34，`Walk_M2M_Female_CC0` @24fps）：两件穿戴物对 Hair、Body、Skirt、Tops 及两件穿戴物彼此（`worn_cross`）的 `exact_trimmed` 全部 0；非零计数 0（`wear_metrics.json.walk`）。
- **穿戴渲染**（`render_worn.py`，EEVEE 16 samples）：
  - `12_worn_curve_front.png`：静息全身，头顶可见竖立 S 呆毛与右后红色飘带；
  - `13_worn_head_s_ahoge.png` / `14_worn_head_side.png`：正/侧近景，呆毛从头顶长出、S 曲线与收尖可读；
  - `15_worn_ribbon_back34.png`：后 3/4 近景，后脑发带从发根向后上方飘出，贴近马尾但不穿入；
  - `16_worn_walk25_curve.png`：Walk 第 25 帧全身，呆毛/飘带随头骨移动且无新穿插。
  - 注：画面里垂到胸前的棕色长发是原 JK 自带的 `Hair_Strand_L`，不是本专项生成的发束；本专项发束是头顶深蓝紫色 S 呆毛。

## 10. 知识迁移结论与下一步盲测协议

1. **同一内核、四种陌生物件**：飘带 → 蝴蝶结尾带（GN 路线）→ 宽幅围巾尾带 → 二次元 S 发束 → 刘海 → 高曲率装饰角，全部只改 `SPECS` 参数，没有为每件物体写专用顶点生成器。输出始终保持 `curve_editable`、`data_applied=false`。
2. **真正沉淀的知识**：
   - 空间中心线必须用旋转最小化标架，Frenet 在拐点必然翻转（本轮 6 件实测 2–3 次翻转）；
   - 薄片/发束的形状差异应放在**截面 profile** 与**逐点半径/扭转**里，而不是写死网格；
   - Blender 原生 Curve（Bevel Object + Fill Caps + radius + tilt）已覆盖大部分需求；GN Curve to Mesh 可用，但点半径必须显式接 `Named Attribute("radius") → Scale`；
   - 审计评估网格前必须 Weld，否则接缝重复顶点会伪造边界与自交；
   - 宽飘带与发束的收尖阈值不同，门禁要按角色/结构给合理阈值，否则为了过门禁会把围巾尾端做得不自然。
3. **下一步「陌生物件盲测」协议（本轮未执行，只给可复现实验设计）**：不提前告诉执行者生成函数或参数；只提供参考图、结构知识（中心线/标架/变化截面/收尖/扭转/薄厚）和可用 Blender 工具；要求独立完成：(a) 一条 S 形弯曲发束（自定中心和收尖）；(b) 一个带扭转的蝴蝶结尾带（自定宽度与扭转）；(c) 一个渐变截面的弯曲装饰角（自定高曲率与角形截面）。验收用同一 `audit_asset` 指标 + 独立美术检查，观察是否复用同一参数语言；若三者都只能靠新专用函数完成，则说明还没掌握通用知识。
4. **L5–L8 进度**：L5 飘带与垂带（主飘带 + 蝴蝶结尾带 + 围巾尾带）已交付；L6 二次元立体发束（S 发束 + 刘海 + 装饰角迁移）已交付；L7 翻领/衣领、L8 分体式短靴尚未进入（本轮不跳级）。

## 11. 证据索引

渲染原始 PNG：`build/curve-knowledge/renders/`；入仓 WebP：`docs/media/evidence/curve-knowledge/`。

- 资产静帧：`01_ribbon_streamer_34.webp`、`02_ribbon_bowtail_34.webp`、`03_ribbon_scarf_34.webp`、`04_hairlock_s_34.webp`、`04b_hairlock_s_front.webp`、`05_hairlock_bang_34.webp`、`06_ornament_horn_34.webp`
- 对比与对照：`07_compare_ribbon_proc_vs_human.webp`（左人类 / 右程序）、`08_compare_hairlock_proc_vs_human.webp`、`09_gn_vs_bevel_ribbon.webp`（左原生 / 右 GN）、`10_negative_controls.webp`
- 线框：`11_wire_ribbon_34.webp`、`12_wire_hairlock_34.webp`
- 穿戴：`12_worn_curve_front.webp`、`13_worn_head_s_ahoge.webp`、`14_worn_head_side.webp`、`15_worn_ribbon_back34.webp`、`16_worn_walk25_curve.webp`
- 指标 JSON：`assets_metrics.json`（6 资产、GN parity、4 负控、2 人类路线）、`wear_metrics.json`、`render_report.json`、`render_worn_report.json`

## 12. 未解决风险与边界

1. **评估网格接缝重复顶点**：Bevel 评估网格在封口/接缝有重复顶点；审计副本已 Weld，资产本身保持 Curve。下游若直接拿 `to_mesh()` 做布尔/布料，需要先显式 Weld/Realize，否则可能遇到非流形边。
2. **薄片厚度走闭合 profile，而非 Solidify 修改器**：便于非破坏与 GN 共用，但若后续要布料模拟或细分边缘，建议保留中心线 + 开放带体 + Solidify/Subsurf 的变体；本轮未做布料。
3. **发束是单束风格化叶片**：不是多股分层发片/发簇；独立展示时根端为平封口（穿戴时嵌入头发隐藏）。没有做发丝级各向异性贴图或 2K 贴图，材质为结构可读的程序化 PBR 近似。
4. **人类路线截面为椭圆**：真实 bpy ops 走的是椭圆 profile（Blender 基础曲线圆缩放），程序路线用叶片/圆角矩形 profile，因此体积与高光细节有差异；弧长与闭合拓扑一致，属于截面设计差而非操作误差。GUI 逐键录屏仍未做，正式课程前建议人工走查一次。
5. **穿戴为刚性头骨跟随**：发束/飘带都绑定 `J_Bip_C_Head`，没有二次运动/物理；Walk 只采样 10 帧（含第 25 极限帧），不是全部 34 帧。未与裙摆、Tops 做布料碰撞；目前采样帧根外 exact 全 0。
6. **收尖阈值分流**：围巾尾带 taper=0.316 按宽飘带阈值 0.35 通过；若把同一参数用到发束则会被 ≤0.25 拒绝，测试分开断言。
7. **装饰角扭转键调整**：原 50° 单键被 45° 连续性门禁拒绝，改为 `[0,40,85,130,170]`（最大单键 45°）后通过；说明 45° 是项目自定的连续性预算，不是 Blender 限制。
8. **L7/L8 未做**：翻领与短靴仍在后续；本轮没有扩大治理框架、DSL 或引擎，也没有 `.blend` 入 git（按仓库惯例，证据 JSON/WebP 入 git）。
