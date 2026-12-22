# 未见过结构缺陷基线

[项目首页](../README.md) · [文档索引](INDEX.md) · [语义台账](SEMANTICS-LEDGER.md)

> **当前事实源（基准快照）**：由 `python3 scripts/novel_defect_bench.py --write` 在真实
> Blender 5.2.5 上跑出；`tests/test_novel_defect_bench.py` 校验本文件与 JSON 一致、且汇总数字与明细一致。
> 每项缺陷都是对课程 JSON 的步骤命令编辑，并依次通过现有全部验收层：`contract`（`engine/check.py`）、
> `structure`（`geometry_intent` + 结构契约）、`judgment`（判断卡全部探针）、`vessel`（器皿证据契约）。

## 读取方式

- `拦截` 表示至少一层拒绝；`存活` 表示在全部适用层都通过（未登记缺陷的真盲区或容差内漂移）。
- `contract.kind` 是 `engine/check.py` 第一个拒绝关键字（size/center/rays/symmetry/topology/...）。
- 每门课的未修改控制组都通过同一套层且必须 `accepted=true`。

## 边界说明

- 这是 10 项手工挑选的缺陷探针快照，不是随机抽样：比例用于对照各层能力，不代表线上缺陷分布。
- 所有缺陷只改课程步骤命令，不改导出器、引擎或验收代码；无效导出单列，不计入拦截率。
- `存活` 不等于必须立刻修：容差内漂移（如 0.2 mm 壁厚、15 mm 内位移、倒角外观参数）可能是
  有意的宽容；但无规则课程（chair 等）或非语义控制环的形变属于真盲区，应优先补语义约束。

## 缺陷 × 验收层矩阵

| 缺陷 | 课程 | 族 | 导出 | contract | structure | judgment | vessel | 结论 | 说明 |
| --- | --- | --- | :-: | :-: | :-: | :-: | :-: | --- | --- |
| `goblet-stem-ring-kink` | goblet | profile-kink | ✓ | 通过 | 通过 | 通过 | 通过 | 存活 | 杯梗上段非语义环半径收紧约 18%，下一章首环等比补偿：杯口/最大腹径/高度/语义环位置保持不变 |
| `goblet-subdiv-level` | goblet | modifier-param | ✓ | 通过 | 拦截 | 通过 | 拦截 | 拦截 via structure+vessel | 细化级别漂移：SUB 1 → SUB 2（修改器栈类型不变） |
| `goblet-solidify-offset-flip` | goblet | shell-offset | ✓ | 拦截 (size) | 拦截 | 通过 | 拦截 | 拦截 via contract+structure+vessel | 实体化偏移反向：SOLID 0.02 -1 → SOLID 0.02 1（壁厚不变，壁向外长） |
| `lamp-base-bevel-width` | lamp | modifier-param | ✓ | 通过 | 通过 | — | — | 存活 | 底座倒角参数漂移：ROUND 0.035 3 → ROUND 0.006 1（倒角宽度与段数同时变） |
| `lamp-shade-bevel-width` | lamp | modifier-param | ✓ | 通过 | 通过 | — | — | 存活 | 灯罩倒角宽度漂移：BEVMOD 0.012 2 30 → BEVMOD 0.04 2 30 |
| `lamp-shade-subdiv-level` | lamp | modifier-param | ✓ | 通过 | 拦截 | — | — | 拦截 via structure | 灯罩细分级别漂移：SUB 1 → SUB 2 |
| `tshirt-subdiv-level` | tshirt-d | modifier-param | ✓ | 通过 | 拦截 | 拦截 | — | 拦截 via structure+judgment | 衣身细分级别漂移：SUB 2 → SUB 1 |
| `tshirt-sleeve-droop-drift` | tshirt-d | step-param-drift | ✓ | 通过 | 通过 | 拦截 | — | 拦截 via judgment | 袖身垂坠位移漂移：G Z -0.045 → G Z -0.030（15 mm，接近章节容差） |
| `tshirt-thickness-drift` | tshirt-d | shell-param-drift | ✓ | 通过 | 通过 | 通过 | — | 存活 | 布料壁厚漂移：SOLIDIFY 0.003 → SOLIDIFY 0.0028（−0.2 mm） |
| `chair-seat-thickness` | chair | dimension-unconstrained | ✓ | 通过 | — | — | — | 存活 | 无任何章节 expect 的课程：坐面厚度 S Z 0.1 → S Z 0.04 |

## 汇总

共 10 项缺陷，10 项有效导出（0 项无效），被至少一层拦截 **5/10**，存活 **5** 项。

| 验收层 | 运行数 | 拦截数 | 拦截的缺陷 |
| --- | ---: | ---: | --- |
| `contract` | 10 | 1 | `goblet-solidify-offset-flip` |
| `structure` | 9 | 4 | `goblet-subdiv-level`、`goblet-solidify-offset-flip`、`lamp-shade-subdiv-level`、`tshirt-subdiv-level` |
| `judgment` | 6 | 2 | `tshirt-subdiv-level`、`tshirt-sleeve-droop-drift` |
| `vessel` | 3 | 2 | `goblet-subdiv-level`、`goblet-solidify-offset-flip` |

| 缺陷族 | 总数 | 拦截 | 存活 |
| --- | ---: | ---: | --- |
| `profile-kink` | 1 | 0 | `goblet-stem-ring-kink` |
| `modifier-param` | 5 | 3 | `lamp-base-bevel-width`、`lamp-shade-bevel-width` |
| `shell-offset` | 1 | 1 | — |
| `step-param-drift` | 1 | 1 | — |
| `shell-param-drift` | 1 | 0 | `tshirt-thickness-drift` |
| `dimension-unconstrained` | 1 | 0 | `chair-seat-thickness` |

## 盲区记录（存活项）

- `goblet-stem-ring-kink`（goblet / profile-kink）：通过了 contract、structure、judgment、vessel 全部层。
- `lamp-base-bevel-width`（lamp / modifier-param）：通过了 contract、structure 全部层。
- `lamp-shade-bevel-width`（lamp / modifier-param）：通过了 contract、structure 全部层。
- `tshirt-thickness-drift`（tshirt-d / shell-param-drift）：通过了 contract、structure、judgment 全部层。
- `chair-seat-thickness`（chair / dimension-unconstrained）：通过了 contract 全部层。

## 控制组

| 课程 | 导出 | 全部层通过 |
| --- | :-: | :-: |
| chair | ✓ | 是 |
| goblet | ✓ | 是 |
| lamp | ✓ | 是 |
| tshirt-d | ✓ | 是 |
