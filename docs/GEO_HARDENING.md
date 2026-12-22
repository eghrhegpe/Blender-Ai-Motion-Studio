# 几何证据系统通用化交接（A/B/C 三路）

[项目首页](../README.md) · [文档索引](INDEX.md)

> **变更交接快照（2026-12-22）**：记录 5db41b1 之后几何证据系统 A/B/C 三路通用化的改动、实测与复现方式；当前主线契约仍以课程 README 与 `engine/` 代码为准。

本文件说明 5db41b1 之后几何验收系统的共享层、跨课程结构契约与口沿/体积算法实验，保证后来者不需要读会话记录即可复现。

## 改动基线

- A 路（提交 `19bb547`）：抽取纯 Python 共享 L1/L2 器皿测量引擎，FILL 与 cavity 改为同一把尺子。
- B 路（提交 `2286fcf`）：新增通用结构识别探针与自动跨课程变异门禁（台灯 V3 / 短袖 T 恤 D / FILL 花器）。
- C 路（本文件所在提交）：阈值无关口沿分类回退、合成异形杯回归、体积自适应采样实验、性能基准与证据图。
- 约束遵守：`courses/goblet_cavity/goblet_cavity.json`（44 步）与 `courses/goblet/goblet.json`（35 步）命令均未修改；未尝试 CREASE 参数；既有 19 项 cavity 证据/模型反例全部保留。

## 共享层次

| 层 | 文件 | 内容 |
| --- | --- | --- |
| L1 数学 | `engine/geometry_math.py` | 向量工具、点到三角面、线段-线段、线段穿透三角面（Möller–Trumbore + 共面）、三角面相交、退化降级、精确 tri-tri 距离、TriangleBVH（nearest_point / ray_cast / query）、穷举参考 `brute_min_distance`、候选对 `closest_triangle_pair` |
| L2 结构 | `engine/geometry_structure.py` | 顶点/面连通分量、边界环、朝向一致、表面拓扑、面邻接、区域泛洪、单环封盖 `directed_cap_loop`、有符号体积、`cap_and_measure`、图路径排序、面法线/质心 |
| L2 课程无关器皿 | `engine/vessel_geometry.py` | 连通泛洪分类（保持原 band 规则）；`classify_vessel_visibility`（阈值无关可见性分类，`auto` 在 band 分区不合法时回退）；三口径壁厚（面中心 / 法向射线 / 精确 tri-tri）；`VerticalRayIntegrator` 固定网格积分 + `adaptive_volume` 可选自适应；`cavity_metrics` 唯一封盖 + 多分辨率交叉校验；`control_cage_loops` |
| L2 结构意图 | `engine/geometry_intent.py` | 对称轴/边界开口/薄壳统计、`analyze_structure`、数据驱动契约 `check_structure` / `check_object_entry` |
| 共享契约 | `engine/vessel_evidence_core.py` | schema 2 静态契约校验 `validate_vessel`；`courses/goblet_cavity/vessel_evidence_core.py` 保留兼容 re-export |

### 同口径实测（正式 FILL 35 步 vs cavity 44 步）

| 指标 | 正式 FILL 花器 | cavity 高脚花器 |
| --- | --- | --- |
| 求值顶点/面 | 3202 / 3200 | 1858 / 1856 |
| 分类 inner / rim / outer | 1568 / 64 / 1568 | 672 / 64 / 1120 |
| 杯腔边界环 | 1 闭环 64 边 | 1 闭环 64 边 |
| 面中心采样壁厚 | 13.82 mm | 19.66 mm |
| 法向射线最小 / 中位 | 13.87 / 19.91 mm | 20.06 / 49.04 mm |
| **精确 tri-tri 真实最小壁厚** | **11.64 mm**（edge_edge，候选 291881） | **12.42 mm**（vertex_face，候选 42845） |
| 杯腔网格体积 | 891.12 L | 572.90 L |
| 96×96 射线交叉校验差 | 3.1e-5（0.003%） | 1.2e-4（0.012%） |
| probe JSON schema / engine | 2 / `engine.vessel_geometry` | 2 / `engine.vessel_geometry` |

两变体（来自 A 路实测，仍由同一契约校验）：高脚杯 266.67 L / 真实最小 13.33 mm / 15 控制环；高脚果盘 415.5 L / 12.33 mm / 15 控制环。既有 cavity 变异 `tests/test_goblet_mutations.py` 仍 **19/19 拒绝**。

## 跨课程通用结构识别与自动变异（B 路）

- 结构探针：`scripts/course_structure_probe.py`（Blender 内对每个 mesh 对象输出 modifier 顺序、非相邻自相交面数、`analyze_structure`，并对含 SOLIDIFY 的对象在关闭实体化后再评估 pre_solidify 拓扑）。
- 数据契约：`scripts/course_structure_contracts.json`，覆盖 `lamp`（底座/立柱/灯罩/扩散片）、`tshirt-d`（衣身）、`goblet`（高脚花器）。
- 自动变异：`scripts/auto_intent_mutations.py` 从 lesson 命令自动生成结构变异（移除 FILL/DELETE_FACE/DEL/MIRROR/MODUP/MODAPPLY/SOLID/SOLIDIFY/SUB/BEND/BEVMOD/ROUND；缩放实体化厚度；平移首个 G Z；缩放首个 S），用 `engine/check.py` + 结构契约评估；导出失败记为 invalid 不计入有效分母。
- 实测（`dumps/auto-intent.json`，控制模型与变异均真实导出 Blender）：控制模型 3/3 accepted（误拒率 0%）；候选 22，invalid export 4，**有效变异体 18/18 被拒绝（100%）**：
  - `lamp` 6/6 拒绝，总 81.62 s（check 捕获 4，structure-only 捕获 2：remove-bevmod → 立柱 modifiers=[]、remove-round → 底座 modifiers=[]）
  - `tshirt-d` 6/6 拒绝，总 68.40 s（check 4，structure-only 2：remove-solidify → closed false、thin-solidify → shell median 0.0003）
  - `goblet` 6/6 拒绝，总 75.73 s（全部 check 拒绝）
  - 平均单变异体耗时：export 3.27–3.81 s、check 1.62–2.91 s、probe 3.99–4.30 s；控制模型 export 3.0–4.3 s、check 2.2–3.5 s、probe 4.3–5.0 s。
- 单测：`tests/test_geometry_intent.py`（4 项）+ `tests/test_auto_intent_mutations.py`（2 项），已加入 `run_tests.py` 核心门禁。

## 阈值无关口沿分类与体积收敛（C 路）

### 合成异形杯（`tests/synthetic_vessels.py`，48 段回转体，240–432 面）

| 杯型 | band（世界 z + normal.z 阈值） | auto（band 合法性检查失败→可见性回退） | 说明 |
| --- | --- | --- | --- |
| 直壁 `straight` | inner/rim/outer 96/48/96，1 闭环 | 96/48/96，1 闭环 | band 直接通过 |
| 倾斜 18° `tilted` | 232/8/0，1 闭环（外层漏进 inner） | 96/48/96，1 闭环 | PCA 主轴精确恢复杯轴（误差 <0.001°）；体积与直壁相同 |
| 卷边 `rolled` | 96/96/240，1 闭环 | 96/96/240，1 闭环 | 两者均正确 |
| 椭圆+波动 `wavy` | 228/12/0，2 闭环（非法分区） | 96/48/96，1 闭环，口沿提升 24 面 | 可见性初分 24 个唇面落入 outer；拓扑提升邻接面后无 inner-outer 共边 |

- 可见性分类：`classify_vessel_visibility` 从口沿上方中轴虚拟观察点 + 沿周围 8 点外环做面可见性判定，不使用固定高度带或 `normal.z` 阈值；`classify_vessel(mode="auto")` 先跑 band，若分区不满足「inner/outer/rim 非空、inner 单闭环封闭、inner 与 outer 无共边」则回退可见性；倾斜时额外尝试顶点协方差 PCA 主轴并取更优合法分区。`mode="band"` 保留旧行为，`mode="visibility"` 可单独实验。
- 合成壁厚真值校验：wavy 椭圆截面 x 向壁厚 70.8 mm、y 向 49.2 mm，自动分类后精确 tri-tri 得 49.15 mm。
- 体积：直壁/倾斜 0.55796 m³，卷边 0.57312 m³，波动 0.55311 m³；全部封盖后闭合、单连通、朝向一致。

### 多分辨率收敛 vs 自适应采样

- 固定网格默认仍为 96×96（`cavity_metrics`）；合成直壁/卷边误差：32×32 1.25% → 64×64 0.37% → 96×96 0.20% → 192×192 0.077%。真实 FILL：32 0.160% / 64 0.016% / 96 0.003% / 192 0.002%；cavity：32 0.106% / 64 0.001% / 96 0.012% / 192 0.001%。
- `adaptive_volume`（四叉树，中心+四角 5 点、按局部体积误差细分、最大深度 5 点平均降低曲边阶梯偏差）默认 `base=16, max_depth=3, tol=0.02, max_samples=20000`：
  - 合成：直壁 3597 采样 / 误差 0.163% / 0.014 s；倾斜 15155 / 0.015% / 0.085 s；卷边 3597 / 0.163%；波动 3712 / 0.051% / 0.016 s。
  - 真实 FILL：默认 20161 采样（触发 20000 预算上限，`budget_hit=true`）/ 误差 0.047% / 0.225 s；`base=8, max_depth=4, max_samples=100000` 时 26765 采样 / 0.002% / 0.265 s。
  - 真实 cavity：默认 17985 采样 / 误差 0.012% / 0.144 s，未触预算。
- 结论：自适应在直壁/波动口沿这类边界主导形状上以更少采样达到同等或更好精度；对真实光滑高面数器型默认参数会触预算且精度不如 96×96 网格。因此**不替换生产默认 96×96**，只作为可选复核工具保留，调用方必须检查 `budget_hit`。

### 性能与内存（纯 Python 基准，`scripts/geo_hardening_bench.py`）

- 合成（240–432 面）：精确 tri-tri 耗时 0.05–0.15 s、候选 1236–14438、tracemalloc 峰值约 1–2 MB；`cavity_metrics`（4 档固定网格）耗时约 0.2–0.4 s，峰值约 2 MB。
- 真实（由 4 位小数 shots dump 重建，仅作相对基准；probe JSON 才是精确值）：FILL 3200 面 wall_metrics 约 14.1 s / 候选 274371；cavity 1856 面约 2.89 s / 候选 42390；`cavity_metrics` 峰值 6.3 / 5.0 MB。Blender probe 端到端 CLI：FILL 19.15 s、cavity 7.35 s（含启动、求值网格、射线/接触与控制环）。
- 基准原始记录：`scripts/geo_hardening_bench.py --out bench.json`；本文件配套产物在会话交付目录 `geo-hardening/`（`01-rim-generalization.png`、`02-volume-convergence.png`、`03-fill-vs-cavity.png`、`dumps/`）。

## 复现命令

```sh
cd <repo-root>
python3 -m unittest tests.test_geometry_math tests.test_geometry_structure \
    tests.test_vessel_geometry tests.test_geometry_intent \
    tests.test_auto_intent_mutations tests.test_vessel_rim_generalization -v
python tests/test_goblet_intent.py
python tests/test_goblet_mutations.py
python tests/test_goblet_variants.py

# 正式 FILL 与 cavity 真实 Blender 重放 + 同口径探针
blender -b --factory-startup --python-exit-code 1 --python engine/export.py -- courses/goblet/goblet.json
blender -b courses/goblet/output/goblet/model.blend --python-exit-code 1 \
    --python courses/goblet/vessel_probe.py -- /tmp/fill-probe.json
python courses/goblet/vessel_evidence.py /tmp/fill-probe.json
blender -b --factory-startup --python-exit-code 1 --python engine/export.py -- courses/goblet_cavity/goblet_cavity.json
blender -b courses/goblet_cavity/output/goblet_cavity/model.blend --python-exit-code 1 \
    --python courses/goblet_cavity/vessel_probe.py -- /tmp/cavity-probe.json

# C 路基准、shots dump 与图
blender -b courses/goblet/output/goblet/model.blend --python-exit-code 1 \
    --python courses/goblet_cavity/vessel_shots_dump.py -- /tmp/fill-shots.json
blender -b courses/goblet_cavity/output/goblet_cavity/model.blend --python-exit-code 1 \
    --python courses/goblet_cavity/vessel_shots_dump.py -- /tmp/cavity-shots.json
python3 scripts/geo_hardening_bench.py --out /tmp/bench.json \
    --shots-fill /tmp/fill-shots.json --shots-cavity /tmp/cavity-shots.json --real-wall
python3 scripts/geo_hardening_figures.py --outdir /tmp/c-figs --bench /tmp/bench.json \
    --shots-fill /tmp/fill-shots.json --shots-cavity /tmp/cavity-shots.json \
    --probe-fill /tmp/fill-probe.json --probe-cavity /tmp/cavity-probe.json

# B 路自动结构变异
blender -b --factory-startup --python-exit-code 1 --python engine/export.py -- courses/lamp/lamp.json
blender -b --factory-startup --python-exit-code 1 --python engine/export.py -- courses/tshirt-d/tshirt-d.json
python scripts/auto_intent_mutations.py --json /tmp/auto-intent.json

# 全量门禁
python run_tests.py --keep-going --blender /path/to/blender
```

## 未解决风险 / 边界

1. **可见性回退的杯轴来源**：倾斜杯需要 PCA 主轴；带把手/壶嘴等非对称器型 PCA 可能偏离杯轴，当前只在合成倾斜/卷边/波动杯验证，未在真实异形模型上验证；`classify_vessel` 自动回退后仍要求调用方复核 `fallback_from`。
2. **口沿可见性依赖观察点位置**：`classify_vessel_visibility` 使用口沿上方 +0.2H 中轴点与半径 2.5×rmax、高 +0.15H 的 8 点外环；深腔/收口瓶或遮挡严重的口沿可能漏面，目前用邻接提升兜底 inner-outer 共边，但不保证 rim 面完整语义。
3. **生产默认仍是 band**：真实 FILL/cavity 的 band 分区合法，自动回退未在真实倾斜课程上回归；如未来新增异形器型，应先跑 `mode="band"` 与 `mode="auto"` 对照并记录 `fallback_from`。
4. **自适应采样**：默认配置在 FILL 这类光滑复杂杯腔会触 20000 采样预算（`budget_hit=true`），不能无条件当高精度标准；生产契约仍以 96×96 固定网格交叉校验为主。
5. **B 路变异规模有限**：每课程只取 6 个有效变异体，且变异由命令级规则生成；18/18 拒绝率不代表任意错误模型都能识别。4 个导出失败候选（lamp remove-solid/remove-sub、tshirt remove-modapply/remove-bend）被记为 invalid，不进入分母。
6. **真实精确壁厚基准**：全量基准脚本中 real wall 使用 shots dump 的 4 位小数重建坐标，数值与 probe JSON 有末位差异（FILL 11.60 vs 11.64 mm、cavity 12.35 vs 12.42 mm）；正式报告以 Blender probe JSON 为准。
7. **未运行完整发布包/全量课程构建**：本轮只跑核心门禁与相关课程测试，未重新渲染无关课程视频或离线发布包。
