# 跨课程几何语义台账

[项目首页](../README.md) · [文档索引](INDEX.md) · [架构边界](ARCHITECTURE.md)

> **当前事实源（自动生成）**：由 `python3 tools/semantics_ledger.py --write` 从课程 JSON、
> `judgment.json`、`scripts/course_structure_contracts.json` 与 `vessel_evidence.py` 的 `CONTRACT`
> 静态汇总；`tests/test_semantics_ledger.py` 校验本文件与生成结果一致。不新增契约 schema，不运行 Blender。

## 读法

每格字母表示该课程在哪一层声明了这种语义：

- `L` 章节级 `expect`（`章节 expect`，由 `engine/check.py` 校验）
- `S` 步骤级 `expect`（`步骤 expect`，选择数量/环几何/选区跨度比）
- `J` 判断卡探针（`判断卡探针`，`scripts/loop_probe.py`）
- `C` 结构契约（`结构契约`，`engine/geometry_intent.py`）
- `V` 器皿证据契约（`器皿契约`，`courses/*/vessel_evidence.py`）

## 语义 × 课程矩阵

| 语义 | bow | cable-tray | chair | cup | desk | dual-axis-lamp | folding-stand | goblet | goblet_cavity | lamp | mug | nightstand | paired-support | shelf | skirt | tshirt-b | tshirt-b2 | tshirt-c | tshirt-d | 课程数 |
| --- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | ---: |
| 尺寸包络 `envelope` | L | L | · | · | · | L | L | LCV | LV | LC | L | · | L | L | · | L | L | L | LC | 14 |
| 中心定位 `placement` | L | L | · | · | · | L | L | L | L | L | L | · | L | L | · | L | L | L | L | 14 |
| 镜像对称 `symmetry` | L | · | · | · | · | · | · | LC | L | LC | · | · | · | · | · | L | L | L | LC | 8 |
| 轮廓比例 `profile` | L | · | · | · | · | · | · | JV | V | · | · | · | · | · | · | · | · | · | J | 4 |
| 修改器栈 `modifier_stack` | · | L | · | · | · | · | · | LC | · | LC | L | · | L | · | · | · | · | · | C | 6 |
| 射线截面 `ray_section` | · | L | · | · | · | · | · | LV | V | L | · | · | L | · | · | · | · | · | · | 5 |
| 闭合与流形拓扑 `topology` | · | L | · | · | · | L | L | CV | V | C | L | · | L | L | · | L | L | L | LJC | 13 |
| 自相交 `self_intersection` | · | L | · | · | · | · | · | CV | V | C | L | · | L | · | · | L | · | · | C | 8 |
| 开口环签名 `opening_loop` | · | · | · | · | · | · | · | JC | · | C | · | · | · | · | · | · | · | · | JC | 3 |
| 焊缝密度 `seam` | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | J | 1 |
| 薄壳壁厚 `shell` | · | · | · | · | · | · | · | CV | V | C | · | · | · | · | · | · | · | · | JC | 4 |
| 空腔容积 `cavity` | · | · | · | · | · | · | · | V | V | · | · | · | · | · | · | · | · | · | · | 2 |
| 控制笼与语义环 `control_cage` | · | · | · | · | · | · | · | V | V | · | · | · | · | · | · | · | · | · | · | 2 |
| 落地接触 `contact` | · | · | · | · | · | · | · | V | V | · | · | · | · | · | · | · | · | · | · | 2 |
| 步骤选择意图 `selection` | S | S | · | S | · | · | · | S | S | · | S | · | · | · | S | S | S | S | S | 11 |

共 19 门课程、15 类语义；跨课程共享（≥2 门课程出现同类语义，业务字段与阈值不一定相同）14 类，单课程语义 1 类，未覆盖 0 类。

## 分层覆盖

| 声明层 | 覆盖课程数 | 课程 |
| --- | ---: | --- |
| 章节 expect `lesson` | 14 | bow、cable-tray、dual-axis-lamp、folding-stand、goblet、goblet_cavity、lamp、mug、paired-support、shelf、tshirt-b、tshirt-b2、tshirt-c、tshirt-d |
| 步骤 expect `step` | 11 | bow、cable-tray、cup、goblet、goblet_cavity、mug、skirt、tshirt-b、tshirt-b2、tshirt-c、tshirt-d |
| 判断卡探针 `judgment` | 2 | goblet、tshirt-d |
| 结构契约 `structure` | 3 | goblet、lamp、tshirt-d |
| 器皿契约 `vessel` | 2 | goblet、goblet_cavity |

## 共享与缺口

- **跨课程共享**：`envelope`（14 门）、`placement`（14 门）、`symmetry`（8 门）、`profile`（4 门）、`modifier_stack`（6 门）、`ray_section`（5 门）、`topology`（13 门）、`self_intersection`（8 门）、`opening_loop`（3 门）、`shell`（4 门）、`cavity`（2 门）、`control_cage`（2 门）、`contact`（2 门）、`selection`（11 门）。
- **单课程语义**：`seam`（仅 tshirt-d）。
- **未覆盖**：无。
- **没有任何章节级 `expect` 的课程**：chair、cup、desk、nightstand、skirt。
- **没有任何拓扑/自相交规则的课程**：bow、chair、cup、desk、nightstand、skirt。

## 逐课程各层覆盖的语义数

| 课程 | 步骤 | 章节 | L 章节契约 | S 步骤契约 | J 判断卡 | C 结构契约 | V 器皿契约 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| bow | 78 | 5 | 4 | 1 | 0 | 0 | 0 |
| cable-tray | 15 | 4 | 6 | 1 | 0 | 0 | 0 |
| chair | 37 | 8 | 0 | 0 | 0 | 0 | 0 |
| cup | 21 | 6 | 0 | 1 | 0 | 0 | 0 |
| desk | 64 | 9 | 0 | 0 | 0 | 0 | 0 |
| dual-axis-lamp | 31 | 6 | 3 | 0 | 0 | 0 | 0 |
| folding-stand | 24 | 5 | 3 | 0 | 0 | 0 | 0 |
| goblet | 35 | 5 | 5 | 1 | 2 | 7 | 9 |
| goblet_cavity | 44 | 5 | 3 | 1 | 0 | 0 | 9 |
| lamp | 44 | 4 | 5 | 0 | 0 | 7 | 0 |
| mug | 55 | 5 | 5 | 1 | 0 | 0 | 0 |
| nightstand | 48 | 7 | 0 | 0 | 0 | 0 | 0 |
| paired-support | 18 | 4 | 6 | 0 | 0 | 0 | 0 |
| shelf | 31 | 6 | 3 | 0 | 0 | 0 | 0 |
| skirt | 76 | 9 | 0 | 1 | 0 | 0 | 0 |
| tshirt-b | 64 | 7 | 5 | 1 | 0 | 0 | 0 |
| tshirt-b2 | 64 | 6 | 4 | 1 | 0 | 0 | 0 |
| tshirt-c | 42 | 6 | 4 | 1 | 0 | 0 | 0 |
| tshirt-d | 49 | 6 | 4 | 1 | 5 | 7 | 0 |
