# F2 装配契约驱动的真实资产修复（2026-12-23）

[项目首页](../README.md) · [证据索引](index.d/evidence.md) · [路线对照 JSON](evidence/assembly-repair/route-comparison.json)

状态：当前事实源（2026-12-23，在 `origin/master` F1 提交 `281bf09` 之上完成）。  
范围：只修复 F1 已能测量的真实装配断开，并为修复后模型登记正式 `relations`。不新增 DSL、不重构 viewer、不引入通用自动修复框架，也不放宽容差或伪造接触。

## 1. 修复前事实与意图判断

修复前课程快照保存在 `docs/evidence/assembly-repair/before/`，由真实 Blender 导出测量：

| 课程 | 对象对 | 修复前最小表面距离 | 课程原意判断 | 结论 |
| --- | --- | ---: | --- | --- |
| `folding-stand` | `Hinge`–`Base` | **16.000 mm** | README 明确说圆柱只是几何轴线标记，不建轴座/紧固件/承载设计：已文档化的教学简化，但 P0 明确要求补真实铰轴支撑结构 | 属于本轮的资产缺口，补最小轴座 |
| `spiral-stair` | `中柱`–`台阶` | **40.000 mm** | 没有“有意留隙”的说明，踏步内沿与柱面完全断开 | 结构缺失，修踏步内沿 |
| `fan-radial-array` | `轮毂`–`扇叶` | **80.000 mm** | 没有合理间隙说明，叶根在轮毂外 | 结构缺失，修轮毂包覆 |
| `fan-shared-edit` | `轮毂`–`扇叶`、`轮毂`–`扇叶04` | **80.000 mm ×2** | 与 radial-array 同源，镜像叶根两侧均断开 | 结构缺失，修轮毂包覆 |
| `fan-linked` | `轮毂`–`扇叶`、`轮毂`–`扇叶04` | 0 mm | 叶根 `x=0.06` 已嵌入半径 `0.09` 的轮毂 30 mm | 本来已连接；只登记正式关系作正控 |

`folding-stand` 的 16 mm 并未被登记成 `gap`；`before` 快照用于长期保留真实失败证据。

## 2. 三路线实验与量化对照

实验脚本 `tools/f2_repair_experiment.py` 从 `before` 快照生成 A/B/C 副本（剥离 `expect`，只测 `relations` 与网格统计），用真实 Blender 导出并调用 `engine.assembly_contract.measure_relations`；结果在 [route-comparison.json](evidence/assembly-repair/route-comparison.json)。

- A：只调整现有零件位置/尺寸，不新增对象。
- B：手工增加连接件，连接件参数为固定手调值。
- C：先测量几何推导连接件/包围尺寸，再编译为现有 Blender 步骤。

| 课程 | 路线 | 步数 | 对象 | 顶点 | 直接对象对距离 | 关系结果 | 备注 |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| `folding-stand` | 基线 | 24 | 3 | 80 | 16 mm | 失败 | 保留负控 |
| `folding-stand` | A 加厚底座 | 24 | 3 | 80 | 0 mm | 通过 | 底座厚 36→52 mm（+16 mm），改变底座比例 |
| `folding-stand` | B 手工轴座 | 29 | 4 | 88 | 16 mm（直连） | 链通过 | 轴座 160×40×16 mm，比铰轴区域大且为手调 |
| `folding-stand` | **C 测量轴座** | 29 | 4 | 88 | 16 mm（直连） | 链通过 | 轴座 120×16×16 mm；由 `base_top` 与 `hinge_bottom` 间隙及铰轴深度推导，正式采用 |
| `spiral-stair` | 基线 | 16 | 2 | 160 | 40 mm | 失败 | 保留负控 |
| `spiral-stair` | A 内伸 50 mm | 16 | 2 | 160 | 0 mm | 通过 | 手填半长/中心 |
| `spiral-stair` | B 轴套 | 22 | 3 | 224 | 40 mm（直连） | 链通过 | 轴套 r=130 mm，多 6 步/1 对象/64 顶点 |
| `spiral-stair` | **C 测量内伸** | 16 | 2 | 160 | 0 mm | 通过 | `column_radius-10mm` 得内沿 70 mm，保持外沿 1120 mm；半长 525 mm、中心 595 mm，正式采用 |
| `fan-radial-array` | 基线 | 17 | 2 | 112 | 80 mm | 失败 | 保留负控 |
| `fan-radial-array` | A 扩轮毂 | 17 | 2 | 112 | 0 mm | 通过 | 轮毂 r 90→180 mm |
| `fan-radial-array` | B 法兰盘 | 22 | 3 | 176 | 80 mm（直连） | 链通过 | 法兰盘 r=180 mm，多 5 步/1 对象/64 顶点 |
| `fan-radial-array` | **C 测量扩轮毂** | 17 | 2 | 112 | 0 mm | 通过 | `blade_inner_x+10mm` 得 r=180 mm，保持 6 片扇叶长度与间距，正式采用 |
| `fan-shared-edit` | 基线 | 37 | 7 | 112 | 80 mm ×2 | 失败 | 保留负控 |
| `fan-shared-edit` | A 扩轮毂 | 37 | 7 | 112 | 0 mm ×2 | 通过 | 轮毂 r 90→180 mm |
| `fan-shared-edit` | B 法兰盘 | 42 | 8 | 176 | 80 mm ×2（直连） | 链通过 | 法兰盘 r=180 mm，多 5 步/1 对象/64 顶点 |
| `fan-shared-edit` | **C 测量扩轮毂** | 37 | 7 | 112 | 0 mm ×2 | 通过 | 与 radial-array 同参数，正式采用 |

补充失败记录：fan 最初尝试把宽扇叶根部从 `x=0.17` 内伸到 `x=0.08`，真实导出后 ARRAY 相邻叶根互相重叠，`Chapter 2 扇叶 topology.self_intersections 144 != expected 0`，该路线当场否决；最终保持扇叶长度/位置不变、把轮毂外扩到 0.18 m。

选择依据：
- `folding-stand` 选 C：A 虽零新增步数，但把底座加厚 44%，改变外形并仍不体现铰轴支撑意图；B 轴座 160×40 mm 明显大于铰轴实测深度 16 mm，是手调过约束；C 只增加 5 步/1 对象/8 顶点，轴座 120×16×16 mm 与铰轴区域尺寸一致，且参数由实测间隙推导。
- `spiral-stair` 与两个 fan 课程选 C 参数：与 A 的几何结果相同但参数不是手填；与 B 相比不增加对象和步骤，避免 130 mm/180 mm 附加圆盘改变教学重点。
- `fan-linked` 作为已连接正控不改几何，只登记正式关系。

## 3. 正式课程修改

| 课程 | 正式修改 | 步数/对象/顶点 | 正式关系（最终章） | 最终实测 |
| --- | --- | --- | --- | --- |
| `folding-stand` | 第 2 章追加 5 步：`ADD 轴座`、`S X 0.06`、`S Y 0.008`、`S Z 0.008`、`G Z -0.016`；第 2–5 章 `expect` 增加轴座；README 更新 29 步/31 帧与非承载边界 | 29 / 4 / 88 | 第 2 章 `Base–轴座`、`轴座–Hinge`；最终章再加 `Hinge–Panel`（共 5 条声明、3 对唯一对象对） | 全部 0 mm；`geometry OK` |
| `spiral-stair` | `S X 0.5→0.525`，`G X 0.62→0.595`，`expect 台阶` 更新为 1.05×0.32×0.04、中心 0.595 | 16 / 2 / 160 | `中柱–台阶` contact | 0 mm；`geometry OK` |
| `fan-radial-array` | 轮毂 `S XY 0.09→0.18`，`expect 轮毂` 更新为 0.36×0.36×0.06 | 17 / 2 / 112 | `轮毂–扇叶` contact | 0 mm；`geometry OK` |
| `fan-shared-edit` | 轮毂 `S XY 0.09→0.18`，`expect 轮毂` 更新 | 37 / 7 / 112 | 第 2 章 `轮毂–扇叶`、`轮毂–扇叶04` | 0 mm ×2；`geometry OK` |
| `fan-linked` | 不改几何；最终章登记两个轮毂–扇叶关系 | 33 / 7 / 112 | `轮毂–扇叶`、`轮毂–扇叶04` | 0 mm ×2；`geometry OK` |

`folding-stand` 的 Hinge–Base 直接距离仍是 16 mm，正式契约不声称它们直连，而是 `Base–轴座–Hinge` 的接触链；同时保留 `Hinge–Panel` 接触。轴座不承担机械强度计算，边界已在 README 写明。

## 4. 负控、测试与语义台账

- `tests/test_assembly_runtime.py`：`folding-stand` 负控改读 `docs/evidence/assembly-repair/before/folding-stand.json`；新增三项修复前快照真实导出断言，分别必须报 **40.00 mm**（spiral）、**80.00 mm**（fan-radial-array、fan-shared-edit）。修复后课程由既有 runtime 正控与 `studio.py preview` 覆盖。
- `tests/test_folding_stand.py`：姿态对象集合加入 `轴座`，断言轴座尺寸/中心，并检查闭合/45°/竖直姿态下轴座不漂移。
- `tests/test_capability_runtime.py`：采用扩轮毂方案后，恢复叶片外沿/半径断言（不把扇叶改短）。
- **原生回放打包修复（F1 遗留）**：`tests/test_capability_runtime.py` 的 fan 原生回放在干净 Blender 临时目录报 `ModuleNotFoundError: assembly_contract`。`engine/native_replay.py::SOURCES` 原只打包 `scene.py`/`mesh_ops.py`/`snapshot_rows.py`/`export.py`；已补入 `geometry_math.py` 与 `assembly_contract.py`，并在 `tests/test_assembly_contract.py` 加打包清单护栏。修复后 `fan-radial-array`、`fan-shared-edit` 与 `umbrella-structural` 原生回放 parity 全部通过。
- 证据快照：`before/*.json` 4 份 + `shots/before/*.png` 5 张；修复后正式 preview 截图 `shots/after/*.png` 5 张（folding `frame-30`、spiral `frame-17`、fan-linked `frame-34`、fan-radial-array `frame-18`、fan-shared-edit `frame-38`）。修复前后并排对照：
  - [folding-stand](evidence/assembly-repair/shots/before/folding-stand.png) → [after](evidence/assembly-repair/shots/after/folding-stand.png)
  - [spiral-stair](evidence/assembly-repair/shots/before/spiral-stair.png) → [after](evidence/assembly-repair/shots/after/spiral-stair.png)
  - [fan-radial-array](evidence/assembly-repair/shots/before/fan-radial-array.png) → [after](evidence/assembly-repair/shots/after/fan-radial-array.png)
  - [fan-shared-edit](evidence/assembly-repair/shots/before/fan-shared-edit.png) → [after](evidence/assembly-repair/shots/after/fan-shared-edit.png)
  - [fan-linked](evidence/assembly-repair/shots/before/fan-linked.png) → [after](evidence/assembly-repair/shots/after/fan-linked.png)（几何未变，仅补正式关系）
- **历史对照夹具兼容**：F1 把正式关系写入 chair/desk/lamp 后，三个既有对照测试的派生课程仍保留旧对象名/旧几何：`courses/chair/variants/mirror_route.py` 的历史四腿控制路线移除当前 relations；`tests/test_desk_layout.py` 的 weak 历史路径同时移除 `expect` 与 `relations`；`tests/test_lamp_assembly.py` 的 short/pierced 只看独立装配 oracle 的 mutant 移除 relations。三项均复跑通过，正式课程的 relations 校验不变。
- **semantics-ledger 核查**：`umbrella-structural` 不是漏统计。`courses/manifest.json` 的 26 门课列表不含它（也不含 `spiral-stair`、`fan-radial-array`、`fan-shared-edit` 等隐藏实验目录），`scripts/course_catalog.py::source_paths()` 只按 manifest 发现课程，`tests/test_course_inputs.py` 也断言目录清单与 manifest 一致。台账按 manifest 口径生成；F2 重生成后 assembly 课程从 4 门增至 **6 门**（`chair`、`desk`、`fan-linked`、`folding-stand`、`lamp`、`nightstand`），隐藏实验课仍可经真实 preview 验证但不进入台账课程列。未改 ledger 代码。

## 4.1 门禁结果

- Fast gate：变基前干净提交 `1d3f8f2` 上 **939/939 PASS**（132.300 s）；变基到最新 `origin/master`（`ec0a23b`）后的最终提交上 **987/987 PASS**（130.643 s）。
- 定向测试：`tests.test_folding_stand`、`test_assembly_runtime`、`test_expect_contract`、`test_semantics_ledger`、`test_course_check`、`test_docs` 等通过；`tests/test_capability_runtime.py` 在修复原生回放打包后 8 项能力检查 + 3 门课 native replay parity 全通过。
- 变更域 Blender 门禁（干净提交 `1d3f8f2f33b128702bbe96a87aeda079ede322d5`，基线 `281bf09c573a9aed975fd8f029c936045435ee62`）：

```bash
python3 run_tests.py --changed 281bf09c573a9aed975fd8f029c936045435ee62 \
  --blender /home/user/bin/blender --keep-going \
  --evidence /tmp/f2-changed-evidence.json
cp /tmp/f2-changed-evidence.json docs/evidence/assembly-repair/changed-gate-evidence.json
```

结果：**39/39 suites PASS**，`result=pass`、`inputs_stable=true`、`clean_commit_evidence=true`、`escalated_full_gate=true`；证据见 [changed-gate-evidence.json](evidence/assembly-repair/changed-gate-evidence.json)。三个原本因 F1 relations 失败的历史对照套件（`test_chair_mirror`、`test_desk_layout`、`test_lamp_assembly`）已在该提交中修正并复跑通过。变基到 `ec0a23b` 时仅合并 `docs/index.d/evidence.md` 的索引行冲突，随后在最终提交上重跑 fast gate（987/987）确认纯 Python 契约。

## 5. 复现命令

```bash
# 1) 三路线真实 Blender 对照（约 1.5 分钟，重写证据 JSON）
python3 tools/f2_repair_experiment.py --out docs/evidence/assembly-repair/route-comparison.json

# 2) 五门正式课程真实导出 + 几何检查 + 预览帧
for id in folding-stand spiral-stair fan-linked fan-radial-array fan-shared-edit; do
  python3 studio.py preview "$id" --blender /home/user/bin/blender
done

# 3) 定向测试（含修复前 40/80 mm 负控）
python3 -m unittest tests.test_folding_stand tests.test_capability_runtime tests.test_assembly_runtime -v

# 4) 语义台账再生与完整快速门禁
python3 tools/semantics_ledger.py --write
python3 run_tests.py --fast
```

## 6. 未解决风险与边界

1. 装配契约仍只测最小表面距离，不等于实体无穿插、承重或机械运动仿真；`folding-stand` 轴座按几何接触设计，不做强度校核。
2. `folding-stand` 的 5 条声明包含第 2 章与最终章的重复对象对（3 对唯一对象对）：这是“当场验证 + 末章复核”；若后续要减少声明数需同步更新实验/测试统计。
3. 隐藏实验课程不在 manifest，因此 semantics ledger 不会显示它们的关系覆盖；若要让它们进正式台账需先决定是否纳入 manifest 与分发目录。
4. `fan-radial-array` / `fan-shared-edit` 的轮毂半径 0.18 m 使轮毂直径与扇叶扫掠半径的视觉比例变化，已在预览中确认无自交，但若后续有外观规范应复核轮毂比例。
