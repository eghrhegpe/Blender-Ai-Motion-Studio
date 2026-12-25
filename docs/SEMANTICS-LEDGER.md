# 跨课程几何语义台账

[项目首页](../README.md) · [文档索引](INDEX.md) · [架构边界](ARCHITECTURE.md)

> **当前事实源（自动生成）**：由统一契约 `python3 scripts/doc_contract.py --write`（底层 `tools/semantics_ledger.py`）从 `courses/manifest.json` 选定课程 JSON、
> `judgment.json`、`scripts/course_structure_contracts.json` 与 `vessel_evidence.py` 的 `CONTRACT`
> 静态汇总；`tests/test_semantics_ledger.py` 校验本文件与生成结果一致。不新增契约 schema，不运行 Blender。

## 读法

每格字母表示该课程在哪一层声明了这种语义：

- `L` 章节级 `expect`（`章节 expect / relations`，由 `engine/check.py` 校验）
- `S` 步骤级 `expect`（`步骤 expect`，选择数量/环几何/选区跨度比）
- `J` 判断卡探针（`判断卡探针`，`scripts/loop_probe.py`）
- `C` 结构契约（`结构契约`，`engine/geometry_intent.py`）
- `V` 器皿证据契约（`器皿契约`，`courses/*/vessel_evidence.py`）

## 语义 × 课程矩阵

| 语义 | boot-sole | bow | breakfast-tray | cable-tray | chair | cup | desk | dual-axis-lamp | fan-linked | folding-stand | goblet | goblet_cavity | lamp | louver-array | louver-copy | mug | n26-native-boots | n28-native-sailor | n29-native-pleated-skirt | n30-native-neckerchief | n31-native-pleated-shorts | nightstand | paired-support | quarry-procedural | shelf | sink | skirt | sock-loop | study-chair | study-scene | tap | tshirt-b | tshirt-b2 | tshirt-c | tshirt-d | umbrella | umbrella-pleat | 课程数 |
| --- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | ---: |
| 尺寸包络 `envelope` | · | L | L | L | L | · | L | L | L | L | LCV | LV | LC | L | L | L | · | · | · | · | · | L | L | · | L | L | · | L | L | L | L | L | L | L | LC | L | L | 28 |
| 中心定位 `placement` | · | L | L | L | L | · | L | L | L | L | L | L | L | L | L | L | · | · | · | · | · | L | L | · | L | L | · | · | L | L | L | L | L | L | L | L | L | 27 |
| 镜像对称 `symmetry` | · | L | · | · | L | · | · | · | L | · | LC | L | LC | L | L | · | · | · | · | · | · | · | · | · | · | · | · | · | L | · | · | L | L | L | LC | L | L | 15 |
| 轮廓比例 `profile` | · | L | · | · | · | · | · | · | · | · | JV | V | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | J | · | · | 4 |
| 修改器栈 `modifier_stack` | · | · | L | L | L | · | · | · | · | · | LC | · | LC | L | · | L | · | · | · | · | · | · | L | · | · | L | · | L | L | L | L | · | · | · | C | L | L | 16 |
| 射线截面 `ray_section` | · | · | L | L | · | · | L | · | · | · | LV | V | L | · | · | · | · | · | · | · | · | · | L | · | · | L | · | · | · | · | · | · | · | · | · | · | · | 8 |
| 闭合与流形拓扑 `topology` | · | · | L | L | L | · | L | L | · | L | CV | V | LC | L | · | L | · | · | · | · | · | L | L | · | L | L | · | L | L | L | L | L | L | L | LJC | L | L | 25 |
| 自相交 `self_intersection` | · | · | L | L | L | · | L | · | · | · | CV | V | C | L | · | L | · | · | · | · | · | · | L | · | · | L | · | L | · | L | L | L | · | · | C | L | L | 18 |
| 开口环签名 `opening_loop` | · | · | · | · | · | · | · | · | · | · | JC | · | C | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | JC | · | · | 3 |
| 焊缝密度 `seam` | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | J | · | · | 1 |
| 薄壳壁厚 `shell` | · | · | · | · | · | · | · | · | · | · | CV | V | C | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | JC | · | · | 4 |
| 空腔容积 `cavity` | · | · | · | · | · | · | · | · | · | · | V | V | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | 2 |
| 控制笼与语义环 `control_cage` | · | · | · | · | · | · | · | · | · | · | V | V | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | 2 |
| 落地接触 `contact` | · | · | · | · | · | · | · | · | · | · | V | V | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | · | 2 |
| 装配表面关系 `assembly` | · | · | · | · | L | · | L | · | L | L | · | · | L | · | · | · | · | · | · | · | · | L | · | · | · | · | · | · | L | · | · | · | · | · | · | · | · | 7 |
| 步骤选择意图 `selection` | S | S | · | S | · | S | · | · | · | · | S | S | · | · | · | S | · | · | · | · | · | · | · | · | · | S | S | S | · | · | S | S | S | S | S | S | S | 17 |

共 37 门课程、16 类语义；跨课程共享（≥2 门课程出现同类语义，业务字段与阈值不一定相同）15 类，单课程语义 1 类，未覆盖 0 类。

## 分层覆盖

| 声明层 | 覆盖课程数 | 课程 |
| --- | ---: | --- |
| 章节 expect / relations `lesson` | 28 | bow、breakfast-tray、cable-tray、chair、desk、dual-axis-lamp、fan-linked、folding-stand、goblet、goblet_cavity、lamp、louver-array、louver-copy、mug、nightstand、paired-support、shelf、sink、sock-loop、study-chair、study-scene、tap、tshirt-b、tshirt-b2、tshirt-c、tshirt-d、umbrella、umbrella-pleat |
| 步骤 expect `step` | 17 | boot-sole、bow、cable-tray、cup、goblet、goblet_cavity、mug、sink、skirt、sock-loop、tap、tshirt-b、tshirt-b2、tshirt-c、tshirt-d、umbrella、umbrella-pleat |
| 判断卡探针 `judgment` | 2 | goblet、tshirt-d |
| 结构契约 `structure` | 3 | goblet、lamp、tshirt-d |
| 器皿契约 `vessel` | 2 | goblet、goblet_cavity |

## 共享与缺口

- **跨课程共享**：`envelope`（28 门）、`placement`（27 门）、`symmetry`（15 门）、`profile`（4 门）、`modifier_stack`（16 门）、`ray_section`（8 门）、`topology`（25 门）、`self_intersection`（18 门）、`opening_loop`（3 门）、`shell`（4 门）、`cavity`（2 门）、`control_cage`（2 门）、`contact`（2 门）、`assembly`（7 门）、`selection`（17 门）。
- **单课程语义**：`seam`（仅 tshirt-d）。
- **未覆盖**：无。
- **没有任何章节级 `expect` 的课程**：boot-sole、cup、n26-native-boots、n28-native-sailor、n29-native-pleated-skirt、n30-native-neckerchief、n31-native-pleated-shorts、quarry-procedural、skirt。
- **没有任何拓扑/自相交规则的课程**：boot-sole、bow、cup、fan-linked、louver-copy、n26-native-boots、n28-native-sailor、n29-native-pleated-skirt、n30-native-neckerchief、n31-native-pleated-shorts、quarry-procedural、skirt。

## 逐课程各层覆盖的语义数

| 课程 | 步骤 | 章节 | L 章节契约 | S 步骤契约 | J 判断卡 | C 结构契约 | V 器皿契约 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| boot-sole | 117 | 6 | 0 | 1 | 0 | 0 | 0 |
| bow | 78 | 5 | 4 | 1 | 0 | 0 | 0 |
| breakfast-tray | 28 | 3 | 6 | 0 | 0 | 0 | 0 |
| cable-tray | 15 | 4 | 6 | 1 | 0 | 0 | 0 |
| chair | 38 | 10 | 7 | 0 | 0 | 0 | 0 |
| cup | 21 | 6 | 0 | 1 | 0 | 0 | 0 |
| desk | 57 | 6 | 6 | 0 | 0 | 0 | 0 |
| dual-axis-lamp | 31 | 6 | 3 | 0 | 0 | 0 | 0 |
| fan-linked | 33 | 2 | 4 | 0 | 0 | 0 | 0 |
| folding-stand | 29 | 5 | 4 | 0 | 0 | 0 | 0 |
| goblet | 35 | 5 | 5 | 1 | 2 | 7 | 9 |
| goblet_cavity | 44 | 5 | 3 | 1 | 0 | 0 | 9 |
| lamp | 48 | 5 | 7 | 0 | 0 | 7 | 0 |
| louver-array | 9 | 2 | 6 | 0 | 0 | 0 | 0 |
| louver-copy | 19 | 2 | 3 | 0 | 0 | 0 | 0 |
| mug | 55 | 5 | 5 | 1 | 0 | 0 | 0 |
| n26-native-boots（程序化事件，非 DSL） | 51 | 48 | 0 | 0 | 0 | 0 | 0 |
| n28-native-sailor（程序化事件，非 DSL） | 39 | 39 | 0 | 0 | 0 | 0 | 0 |
| n29-native-pleated-skirt（程序化事件，非 DSL） | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| n30-native-neckerchief（程序化事件，非 DSL） | 20 | 20 | 0 | 0 | 0 | 0 | 0 |
| n31-native-pleated-shorts（程序化事件，非 DSL） | 15 | 15 | 0 | 0 | 0 | 0 | 0 |
| nightstand | 48 | 7 | 4 | 0 | 0 | 0 | 0 |
| paired-support | 18 | 4 | 6 | 0 | 0 | 0 | 0 |
| quarry-procedural（程序化事件，非 DSL） | 2684 | 15 | 0 | 0 | 0 | 0 | 0 |
| shelf | 31 | 6 | 3 | 0 | 0 | 0 | 0 |
| sink | 38 | 4 | 6 | 1 | 0 | 0 | 0 |
| skirt | 85 | 9 | 0 | 1 | 0 | 0 | 0 |
| sock-loop | 59 | 7 | 4 | 1 | 0 | 0 | 0 |
| study-chair | 82 | 14 | 6 | 0 | 0 | 0 | 0 |
| study-scene | 183 | 22 | 5 | 0 | 0 | 0 | 0 |
| tap | 73 | 5 | 5 | 1 | 0 | 0 | 0 |
| tshirt-b | 64 | 7 | 5 | 1 | 0 | 0 | 0 |
| tshirt-b2 | 64 | 6 | 4 | 1 | 0 | 0 | 0 |
| tshirt-c | 42 | 6 | 4 | 1 | 0 | 0 | 0 |
| tshirt-d | 49 | 6 | 4 | 1 | 5 | 7 | 0 |
| umbrella | 60 | 5 | 6 | 1 | 0 | 0 | 0 |
| umbrella-pleat | 23 | 2 | 6 | 1 | 0 | 0 | 0 |
