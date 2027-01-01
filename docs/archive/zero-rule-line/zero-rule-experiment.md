# 零规则课程通用语义实验（影子模式）

[项目首页](../README.md) · [文档索引](INDEX.md) · [未见过缺陷基线](NOVEL-DEFECT-BENCH.md)

> **当前事实源（实验快照）**：冻结基线 `cc276e165571`，盲测清单 sha256 `ee8796a980d4be3a…`，由 `python3 scripts/zero_rule_experiment.py --write` 生成。
> 检测器不看课程 ID、对象名或课程契约，只接收匿名部件的世界坐标与三角面；自动语义全部为 `shadow`，不阻断构建。

## 指标

| 指标 | 结果 |
| --- | --- |
| 旧 10 项缺陷回归（隔离记录） | 9/10，存活 ['chair-seat-thickness'] |
| 新盲测缺陷拦截率 | **6/6 (100%)** |
| 合法变体误报率 | **0/6 (0%)** |
| 正常控制组误报率 | **0/3 (0%)** |
| 零声明覆盖率 | **21/21 (100%)** |
| 跨课程迁移（关系×课程） | **100%**；检测器禁用词命中 0 个 |
| 单模型检测耗时 | 见统一基准 `docs/archive/zero-rule-line/zero-rule-perf.md`（本表不再混用逐例耗时） |

## 新盲测缺陷

| 缺陷 | 课程 | 期望关系 | 结论 | 触发建议 | 耗时 ms |
| --- | --- | --- | --- | --- | ---: |
| `chair-thin-seat` | chair | `local_thickness` | 拦截 | `local_thickness`、`local_wall_thickness` | 25.716 |
| `chair-leg-detached` | chair | `part_connection` | 拦截 | `part_connection` | 16.1089 |
| `desk-thin-top` | desk | `local_thickness` | 拦截 | `local_thickness`、`local_wall_thickness` | 22.3863 |
| `desk-floating-top` | desk | `part_connection` | 拦截 | `part_connection` | 19.2281 |
| `nightstand-thin-top` | nightstand | `local_thickness` | 拦截 | `local_thickness`、`local_wall_thickness` | 41.2042 |
| `nightstand-floating-top` | nightstand | `part_connection` | 拦截 | `part_connection` | 44.2611 |

## 合法变体与控制组

| 用例 | 课程 | 类型 | 结果 | 触发建议 |
| --- | --- | --- | --- | --- |
| `chair-control` | chair | 控制组 | 通过 | — |
| `desk-control` | desk | 控制组 | 通过 | — |
| `nightstand-control` | nightstand | 控制组 | 通过 | — |
| `chair-style-wider-seat` | chair | 合法变体 | 通过 | — |
| `chair-uniform-0.9` | chair | 合法变体 | 通过 | — |
| `desk-style-wider-top` | desk | 合法变体 | 通过 | — |
| `desk-uniform-0.9` | desk | 合法变体 | 通过 | — |
| `nightstand-style-wider-top` | nightstand | 合法变体 | 通过 | — |
| `nightstand-uniform-0.9` | nightstand | 合法变体 | 通过 | — |

## 自动提出的影子语义（控制组）

| 课程 | 语义与证据摘要 |
| --- | --- |
| chair | `base_geometry_health`(ok, conf 0.95, )；`local_thickness`(ok, conf 0.78, 0.1)；`local_wall_thickness`(ok, conf 0.72, )；`bearing_surface`(ok, conf 0.88, part_1)；`support_structure`(ok, conf 0.84, 4 支撑件)；`grounding`(ok, conf 0.86, 4 支撑件)；`part_connection`(ok, conf 0.84, ) |
| desk | `base_geometry_health`(ok, conf 0.95, )；`local_thickness`(ok, conf 0.78, 0.025)；`local_wall_thickness`(ok, conf 0.72, )；`bearing_surface`(ok, conf 0.88, part_8)；`support_structure`(ok, conf 0.84, 2 支撑件)；`grounding`(ok, conf 0.86, 2 支撑件)；`part_connection`(ok, conf 0.84, ) |
| nightstand | `base_geometry_health`(ok, conf 0.95, )；`local_thickness`(ok, conf 0.78, 0.08333)；`local_wall_thickness`(ok, conf 0.72, )；`bearing_surface`(ok, conf 0.88, part_4)；`support_structure`(ok, conf 0.84, 1 支撑件)；`grounding`(ok, conf 0.86, 1 支撑件)；`part_connection`(ok, conf 0.84, ) |

## 自动语义置信度与不确定原因（示例）

- `base_geometry_health`：mode=`shadow`，blocking=`False`，confidence=0.95，uncertainty=finite/degenerate checks; manifoldness is reported via edge incidence, not auto-failed
- `local_thickness`：mode=`shadow`，blocking=`False`，confidence=0.78，uncertainty=PCA oriented-box extent ratio; hollow plates and non-convex local spikes are approximate
- `local_wall_thickness`：mode=`shadow`，blocking=`False`，confidence=0.72，uncertainty=ray wall-thickness proxy on sampled triangle centroids; thin-walled drawers/shells may be intentional
- `bearing_surface`：mode=`shadow`，blocking=`False`，confidence=0.88，uncertainty=horizontal plate heuristic (thin along up vs horizontal radial span); touching horizontal plates are grouped by exact surface contact and ranked by summed horizontal area；cluster selection is limited to horizontal candidates; vertical or sloped bearing surfaces are not considered
- `support_structure`：mode=`shadow`，blocking=`False`，confidence=0.84，uncertainty=ground contact along up + exact surface-contact adjacency (AABB only as broad phase); hidden internal supports may be missed；parts beyond 2x bearing extent are reported as auxiliary, not treated as supports；roles describe geometric relations only; design intent is not inferred
- `grounding`：mode=`shadow`，blocking=`False`，confidence=0.86，uncertainty=checks primary support assembly bottom heights only; does not inspect local foot faces；distant auxiliary parts are excluded from ground reference and listed in evidence
- `part_connection`：mode=`shadow`，blocking=`False`，confidence=0.84，uncertainty=exact triangle surface distance; solid relation distinguishes contact vs crossing; penetration depth is an edge/vertex proxy；far gaps may be intentional decorative clearance; intent is not inferred

## PCHIP 轮廓走廊边界验证

| 边界 | 结论 |
| --- | --- |
| `non_monotone_profile` | accepted (goblet rim dip/flare control passes) |
| `different_control_density` | accepted (sparse/dense synthetic rings on same anchors pass) |
| `fewer_than_two_anchors` | no-op (returns no problem; cannot define corridor) |
| `non_finite_loop_or_anchor` | rejected with explicit message |
| `invalid_tolerance_or_min_radius` | rejected with explicit message |
| `promotion_decision` | stay opt-in per contract; do not make default for all vessels |
| `test_entry` | python3 -m unittest tests.test_vessel_evidence_core |

## 复现命令

```bash
python3 scripts/zero_rule_experiment.py --base-root /tmp/zero_base --write
python3 scripts/zero_rule_stress.py --base-root /tmp/zero_base --write
python3 scripts/zero_rule_topology_stress.py --base-root /tmp/zero_base --write
python3 scripts/zero_rule_perf.py --base-root /tmp/zero_base --write
python3 scripts/zero_rule_shadow.py --output-dir courses/chair/output/chair
python3 -m unittest tests.test_vessel_evidence_core tests.test_zero_rule_l1 tests.test_zero_rule_l2 tests.test_zero_rule_stress
```

## 结论与边界

- 本实验只证明在这 3 门零声明课程与新盲测集上，影子建议可自动覆盖承载面、支撑、接触、接地、局部厚度和基础健康关系；不等于对任意建模场景的通用正确性证明。
- 合法变体误报为 0 是冻结样本上的结果；真实教学中的风格变化更复杂，后续应继续扩大合法变体集。
- 自动语义仍为影子模式，不升级为生产阻断；需要更多跨课程样本和人工审阅后再决定是否晋升契约。
- 几何/表示不变性与反事实连续性压力实验见 [docs/archive/zero-rule-line/zero-rule-stress.md](zero-rule-stress.md)；实体关系、非凸壁厚与结构角色实验见 [docs/archive/zero-rule-line/zero-rule-topology-stress.md](zero-rule-topology-stress.md)；统一性能口径见 [docs/archive/zero-rule-line/zero-rule-perf.md](zero-rule-perf.md)。
