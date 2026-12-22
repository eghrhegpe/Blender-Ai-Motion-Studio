# 几何证据系统泛化压力测试（非对称 / 极端内腔 / 复合几何）

[项目首页](../README.md) · [文档索引](INDEX.md) · [上一轮 A/B/C 通用化](GEO_HARDENING.md)

> **变更交接快照（2026-12-22）**：记录 `6ec18df` 之上 R2 轮次的压力测试与算法加固，覆盖带把手/带壶嘴器型、倾斜深腔窄口与多因素复合杯；当前主线契约仍以课程 README 与 `engine/` 代码为准。

## 基线、约束与改动范围

- 基线：`origin/master = 6ec18df`（已包含上一轮 `c2e65d4`）。
- 约束：`courses/goblet_cavity/goblet_cavity.json`（44 步）与 `courses/goblet/goblet.json`（35 步）未改；未尝试 CREASE 参数；既有 cavity 19 项反例全部保留；固定 96×96 仍为生产默认，自适应采样仍为可选实验。
- 改动文件：
  - `engine/vessel_geometry.py`
    - `candidate_vessel_axes`：材料无关的回转轴候选（hint、法向分桶 top8、顶点 PCA 三轴、法向协方差三轴），统一按 hint 定向去重，用上下极端 8% 高度带内平面支撑 `_base_axis_score` 排序；不再假设顶点 PCA 主轴等于回转轴。
    - `robust_axis_origin`：面积加权面质心投影到轴，避免把手把旧线拟合 origin 拉偏。
    - `_partition_ok`：新增闭环须绕轴且角间隙 <90°、环口高度位于上半区、inner/outer 不得共边；用于直接拒绝把手/壶嘴造成的 off-axis 泄漏环。
    - `classify_vessel`：保留原 band 公式并拆出 `_classify_vessel_band`；`mode="auto"` 先跑 hint band，再以 `_partition_ok` 校验；不合法时遍历候选轴做 cheap band 扫描，若存在合法 band 候选则取最佳轴后跑一次 visibility 对比；若全部 band 候选非法则按候选轴顺序跑 visibility 直到首个合法分区。返回 `fallback_from`、`fallback_method`、`band_partition`。
    - `classify_vessel_visibility`：顶部射线读取内底种子；多级 interior 视点（floor→mouth 的 0.08/0.2/0.35/0.5/0.65/0.8/0.95，加口沿上方 +0.2H）解决深腔/窄颈遮挡；interior 可见面仅保留包含种子的面邻接连通分量，把手/壶嘴不能并入杯腔；exterior 环半径 2.5×rmax、高度上限为 along_max + 0.08H；先用 `dot(normal, pt-centroid)>0` 预筛朝向再 BVH raycast；拓扑清理（outer 邻接 inner → rim；rim 邻居≥2 且 inner 邻居≤1 的 inside 面 → rim，最多 3 轮）。
  - `tests/synthetic_vessels.py`：新增 `_tube`（沿路径扫掠封闭管+端盖）、`merge_meshes`、`handle_path`、`rotate_y`、`_straight_body` 与 `make_stress_vessel(kind)` / `stress_axis(kind)`；18 个压力器型，truth 按 body face 顺序精确标注，把手/壶嘴全部为 outer。
  - `tests/test_vessel_stress_generalization.py`：15 项纯 Python 压力测试（A 非对称 7、B 极端内腔 5、C 复合几何 3），覆盖精确分区、轴误差、旧 band 拒绝、visibility 直通、封盖体积、既有杯型回归。
  - `scripts/geo_generalization_bench.py`、`scripts/geo_generalization_figures.py`：R2 统计与三张证据图生成。
  - `run_tests.py`：把 `tests.test_vessel_stress_generalization` 加入默认单测门禁。

## 旧实现失效的实测原因

| 旧实现 | 失效表现 |
| --- | --- |
| `principal_axis` 用全部顶点 PCA | 带把手杯主轴被拉成水平 x 方向；倾斜带把手的 PCA 与真实轴点积 <0.95 |
| 线拟合 origin | 把手把轴原点偏到 x≈0.101，导致绕轴判定和 band 高度带整体漂移 |
| band 顶部高度带 + `normal.z` 阈值 | 倾斜时 inner=230/rim=10/outer=260（off-axis 泄漏但未回退）；壶嘴顶端高于真实口沿并偏移 bbox，旧 band 与单点 visibility 均失败 |
| `auto` 在 band 早退 reason 时直接 return | `tilted_flask` / 深腔倾斜等不触发 fallback，无法用候选轴恢复 |
| 单点 interior 可见性 | 窄颈瓶 interior 视点被瓶颈遮挡，杯腔面被误判为不可见 |

## 实测数据（合成压力器型，自动模式 `mode="auto"`）

真值口径：构造器逐面记录 inner/rim/outer，把手/壶嘴全部归 outer；P/R 为相对构造真值集合的 precision/recall。`轴误差` 为预测轴与真实回转轴的夹角（度）。

### A 非对称器型

| 器型 | 面数 | auto I/R/O | inner P/R | rim P/R | 轴误差 | 回退路径 | 耗时 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 带把手杯 `handled_cup` | 500 | 96/48/356 | 1.00/1.00 | 1.00/1.00 | 0.000° | band 直接通过 | 0.01 s |
| 带把手杯倾斜 16° `tilted_handled` | 500 | 96/48/356 | 1.00/1.00 | 1.00/1.00 | 0.005° | visibility | 0.68 s |
| 大把手浅碗 `big_handle_bowl` | 500 | 96/48/356 | 1.00/1.00 | 1.00/1.00 | 0.000° | visibility | 0.37 s |
| 大把手浅碗倾斜 12° `tilted_big_handle_bowl` | 500 | 96/48/356 | 1.00/1.00 | 1.00/1.00 | 0.002° | visibility | 0.33 s |
| 茶壶 `teapot`（把手+高出壶嘴） | 700 | 96/48/556 | 1.00/1.00 | 1.00/1.00 | 0.000° | visibility | 0.82 s |
| 带壶嘴花器 `spout_vase` | 700 | 96/48/556 | 1.00/1.00 | 1.00/1.00 | 0.000° | visibility | 0.62 s |

- 旧 band 对 `tilted_handled` 给出 230/10/260、`tilted_big_handle_bowl` 给出 232/8/260（off-axis 泄漏环），`_partition_ok` 正确判非法并触发 visibility。
- 精确壁厚（新分类后同口径 tri-tri）：带把手杯真实最小 0.05645 m（edge_edge，6075 候选，面中心/法向射线 0.05987 m）；茶壶 0.05720 m（edge_edge，5836 候选）。
- 构造器判定：`big_handle_bowl`/`tilted_big_handle_bowl` 顶点 PCA 主轴与真实轴夹角约 79–86°，证明本组实验能有效区分“顶点 PCA”与“底盘+法向簇候选轴”。

### B 极端内腔

| 器型 | 面数 | band 结果 | auto I/R/O | 回退路径 | 耗时 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| 收口瓶 `flask` | 480 | 192/48/240 合法 | 192/48/240 精确 | band | 0.01 s | 直通 |
| 收口瓶倾斜 18° `flask_tilt` | 480 | 464/16/0 非法 | 192/48/240 精确 | band 多轴重扫 | 0.29 s | 旧 auto 早退，现恢复 |
| 窄颈瓶 `narrow_flask` | 480 | 192/48/240 合法 | 192/48/240 精确 | band | 0.01 s | 直通 |
| 窄颈瓶倾斜 18° `narrow_flask_tilt` | 480 | 460/20/0 非法 | 192/48/240 精确 | band 多轴重扫 | 0.31 s | 杯腔体积 0.267072 m³ |
| 深杯 `deep` | 240 | 96/48/96 合法 | 96/48/96 精确 | band | 0.00 s | 直通 |
| 深杯倾斜 15° `deep_tilt` | 240 | 0/18/240 非法 | 96/48/96 精确 | band 多轴重扫 | 0.23 s | 0 内腔被拒 |
| 深窄杯倾斜 12° `deep_narrow_tilt` | 240 | 0/26/240 非法 | 96/48/96 精确 | band 多轴重扫 | 0.24 s | 0 内腔被拒 |
| 卷边深杯倾斜 14° `occluded_rolled_tilt` | 432 | 404/28/0 非法 | 96/96/240 精确 | band 多轴重扫 | 0.31 s | 杯腔体积 0.724264 m³ |

- 直接调用 `mode="visibility"` 并传入真实轴时，`flask_tilt` 0.183 s、`narrow_flask_tilt` 0.216 s、`deep_narrow_tilt` 0.190 s、`occluded_rolled_tilt` 0.217 s，四者均逐面精确，验证多级 interior 视点与包含种子的连通分量约束能抵抗窄颈遮挡。
- `cap_and_measure` 在 `narrow_flask_tilt` 与 `occluded_rolled_tilt` 上均得到唯一闭环（1 环），封盖后体积可靠。

### C 复合几何

| 器型 | 面数 | auto I/R/O | inner P/R | rim P/R | 回退路径 | 耗时 |
| --- | --- | --- | --- | --- | --- | --- |
| 椭圆+倾斜 18° `oval_tilted` | 240 | 96/48/96 | 1.00/1.00 | 1.00/1.00 | band 多轴重扫 | 0.17 s |
| 卷边+波动+椭圆+倾斜 15° `rolled_wavy_tilted` | 432 | 96/74/262 | 1.00/1.00 | 0.77/0.77 | visibility | 0.36 s |
| 强椭圆+强波动+卷边+倾斜 20° `compound_extreme` | 432 | 96/74/262 | 1.00/1.00 | 0.77/0.77 | visibility | 0.35 s |
| 复合杯+把手 `wave_roll_handle` | 692 | 96/74/522 | 1.00/1.00 | 0.77/0.77 | visibility | 0.82 s |

- 三例卷边+波动复合件：真实 outer（含把手/壶嘴）100% 落在预测 outer；inner 与构造真值逐面相等；`rim` 无任何误报，但 96 个真实口沿面中有 22 个卷边外唇被保守留在 outer（召回 74/96 = 77.1%），由拓扑清理提升 24 个面。该边界见“未解决风险”。
- 18 个压力器型 auto 总耗时 6.8 s；茶壶分段加倍（700→940 面）0.78→0.76 s，候选/分区成本未随分段线性放大。

## 真实交付网格回归（不改课程命令）

对上一轮 Blender 真实导出的求值网格（JSON shots）用新 `classify_vessel` 复算，未重建模型：

| 网格 | 面数 | auto I/R/O | 闭环 | 与已存 inner 分区 | 路径 | 耗时 |
| --- | --- | --- | --- | --- | --- | --- |
| 正式 FILL 高脚花器 | 3200 | 1568/64/1568 | 1 闭环 64 边 | 按面完全一致 | band fast path | 0.085 s |
| cavity 高脚花器 | 1856 | 672/64/1120 | 1 闭环 64 边 | 按面完全一致 | band fast path | 0.038 s |

壁厚、杯腔体积与 96×96 交叉校验口径未变，数值保持上一轮 `docs/GEO_HARDENING.md` 记录（FILL 真实最小 11.64 mm、cavity 12.42 mm）。

## 验证与复现

```bash
# 1) 纯 Python 压力 + 口沿 + 几何算法反例（27 项）
cd /home/user/motion-studio-geo-r2
python3 -m unittest tests.test_vessel_stress_generalization tests.test_vessel_rim_generalization tests.test_vessel_geometry

# 2) 快速默认门禁（单测 + docs + site）
timeout 120 python3 run_tests.py --fast

# 3) R2 统计 + 证据图（输入为上一轮真实 shots，可替换为新导出 JSON）
python3 scripts/geo_generalization_bench.py \
  --out ../geo-generalization/dumps/bench.json \
  --fill-shots ../geo-hardening/dumps/c-fill-shots.json \
  --cavity-shots ../geo-hardening/dumps/c-cavity-shots.json
python3 scripts/geo_generalization_figures.py \
  --bench ../geo-generalization/dumps/bench.json --outdir ../geo-generalization

# 4) 最新 HEAD 完整默认门禁（含 Blender 真实导出/测试）
timeout 900 python3 run_tests.py --keep-going --blender /home/user/bin/blender
```

路径按实际 checkout 位置调整；`/home/user/motion-studio-geo-r2` 是本轮隔离工作树。

## 未解决风险与边界

1. **卷边+波动外唇 rim 召回 77%**：`rolled_wavy_tilted` / `compound_extreme` / `wave_roll_handle` 有 22 个真实 rim 面留在 outer；不影响 inner 精确分割、outer 包含全部真实 outer、inner-outer 无共边，但若课程直接以 `len(rim)` 断言口沿宽度会低估。未用新阈值硬推（实测 outer 邻接面与 rim 邻接面的法向相似度重叠区间 0.59–0.68），需更结构化的卷边拓扑识别。
2. **候选轴排序不是恒为真轴第一**：`deep_narrow_tilt` 真轴排第 9、`oval_tilted` 第 8；当前靠 band 扫描 / 顺序 visibility 遍历找到真轴，最坏情况随候选数线性增加（本组仍 ≤0.9 s）。若扩充到更复杂器型，应把盘底支撑分与法向桶一致性联合打分，或允许调用方传入语义轴。
3. **合成把手/壶嘴是独立封闭管叠加**：未覆盖与主体布尔融合后的拓扑、双把手、把手遮挡口沿、带盖茶壶与带阀门壶嘴；融合后同一连通分量会削弱“连通分量隔离把手”的假设。
4. **极端深腔与倾斜组合的穷举面数仍小**：压力器型 240–940 面；真实课程 3200 面只验证了规则 Fast path，尚未对 3000+ 面强制回退路径做峰值内存与耗时测量。
5. **旧 B 路自动变异统计保持不变**：上一轮 18/18 有效变异拒绝、4 个导出失败 invalid 仍单列；本轮未重跑该 Blender 变异脚本。
