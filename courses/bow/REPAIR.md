# 自主修复闭环：目标 → 规划 → Blender → 诊断 → 策略修改 → 重跑验收

> 研究资料 / 修复闭环实验，不属于 78 步主课程，也不进入 `studio.py build bow` 成片。
> 前置实验见 [复合目标实验](COMPOSITE.md) 与 [结构变体](VARIATIONS.md)。

## 这轮证明了什么，没证明什么

已证明的离线闭环：

```
复合目标(只读) ──> 规划器生成课程 ──> 真实 Blender 导出 ──> engine/check.py
                                                              │
                                       全部契约账本(38 项) <───┘
                                              │
                        通过 ──> 收敛       失败 ──> 结构化诊断报告
                                                        │
                                          证据驱动修复代理(不读故障标签/金标准)
                                                        │
                                          修改对应规划块（策略而非死调同一参数）
                                                        │
                                          真实 Blender 重跑 + 全量契约回归
                                                        │
                                    通过 ──> 收敛；否则下一轮；到上限/无策略 ──> 有界停止
```

明确边界：这里的修复代理 `BowRepairAgent` 是**离线确定性策略代理**，不是外部 LLM。它只读冻结目标、当前课程与真实诊断报告，按“失败在哪一章/哪个对象/哪个契约、实测值与期望值、前序章节是否通过、是否只有局部射线失败”等证据选择策略。`RepairAgent` 接口很小，后续可把外部 LLM 控制器接进同一个闭环与回归护栏；本轮不宣称已验证开放式自然语言自主修复。

## 关键实现

- [engine/contract_ledger.py](../../engine/contract_ledger.py)：`engine/check.py` 是遇到首个错误就抛出的 fail-fast 检查；账本从真实导出的 `wire.json` / `mesh.json` / `stacks.json` 独立复算每章每个对象的所有契约（支持 `frame`、`waist.at`、`rays`、`notch`、`symmetric`、`modifiers`、`topology`），输出 38 条 pass/fail 与实测值，供修复代理读取和回归比对。
- [courses/bow/variants/autonomous_repair.py](variants/autonomous_repair.py)：蝴蝶结实验区自有的有界修复闭环 `repair_lesson` / `plan_and_repair`。每次候选都必须重新经过真实 Blender 导出、`engine/check.py` 与全量账本；接受条件是 checker 通过且 38/38 契约全过。候选修改与当前课程相同则记为 no-change 不再空跑；策略用尽或达到 `max_rounds` 立即停止并返回 `unresolved`。
- [courses/bow/variants/plan_composite.py](variants/plan_composite.py)：把原有规划器拆出 `ring_chapter` / `ribbon_chapter` / `placement_chapter` 三个块级构建函数，供修复代理按诊断定位后重推对应块；`plan()` 输出与原 149 步逐字节一致。代理不调用整课 `plan()`，也不读取 `bow_composite.json` 金标准。
- [tests/test_bow_repair.py](../../tests/test_bow_repair.py)：真实 Blender 端到端实验，注入 6 类语义错误、2 类无解目标与 1 个纯 Python 有界护栏测试。

## 修复策略（由诊断驱动，不是故障名映射）

| 诊断证据 | 策略 | 修改的规划块 |
| --- | --- | --- |
| 第 5 章 `蝴蝶结`/`束带` 的 frame `size`/`center` 失败，且旋转前没有 `PIVOT CURSOR` | `restore_cursor_pivot` | 只把 placement 开头轴心模式改回游标轴心；仍失败则下一轮再重推整体 placement |
| 第 5 章 frame `size`/`center` 失败，轴心模式正确但数值/轴不对 | `recompute_placement` | 按目标 placement（轴、角度、非原点 pivot、平移）重推整个刚体变换段 |
| 第 2/3 章 `蝴蝶结` size/waist/symmetric 失败，且只有 Y 尺寸偏离、现有 `S Y` 不等于目标厚度倍率 | `retune_local_thickness` | 只把局部增厚倍率改回目标值 |
| 支撑环/厚度语义异常：环章节或折叠章节尺寸失败，或只有第 5 章局部射线失败而全局尺寸/收腰/对称都通过，或第 3 章 CUT 选边数失败 | `rebuild_ring_plan` | 按目标左右翼的主动/静止支撑环与局部增厚设定重推第 2 章全部步骤 |
| 飘带对象 notch/size/center 失败（且不是整体位姿失败连带） | `rebuild_ribbon_plan` | 按目标左右飘带的段数、行模型、缺口深度重推第 5 章飘带前缀 |

## 实测结果（`python tests/test_bow_repair.py`，约 3 分 10 秒）

控制组：金标准课程 `38/38` 契约通过，`engine/check.py` 通过。机器可读实测见 [evidence/repair_loop.json](evidence/repair_loop.json)。

| 注入故障 | 初始证据（真实检查/账本） | 策略序列 | 轮数 | 修复后契约 | 与金标准一致 | 无关步骤改动 |
| --- | --- | --- | --- | --- | --- | --- |
| `combined_pose`：轴心模式+旋转轴+偏移同时错 | 38 项中 19 项失败；`Chapter 5 蝴蝶结 size [3.2364,0.6134,2.0324]` | `restore_cursor_pivot` → `recompute_placement` | 2 | 38/38 | 是 | 0 |
| `wrong_axis`：旋转轴 X 代替 Y | 19 项失败；`Chapter 5 蝴蝶结 size` | `recompute_placement` | 1 | 38/38 | 是 | 0 |
| `missing_ring`：删掉左翼静止支撑环切/选两步 | 形状账本 0 失败，但 `Step 41 CUT expected 60 new edges, got 54` | `rebuild_ring_plan` | 1 | 38/38 + checker OK | 是 | 0 |
| `insufficient_ridge`：局部增厚 `S Y 1.6 → 1.15` | 4 项失败；`Chapter 2 蝴蝶结 size [3.1494,0.3025,0.9278]`，且 X/Z 不变仅 Y 偏小 | `retune_local_thickness` | 1 | 38/38 | 是 | 0 |
| `ridge_side`：局部增厚挪到右翼同位置环 | 仅 1 项失败；`Chapter 5 蝴蝶结 ray 左翼局部增厚 hits [0.8411,1.1589]`，全局 37 项全过 | `rebuild_ring_plan` | 1 | 38/38 | 是 | 0 |
| `wrong_notch`：右飘带燕尾 0.08 → 0.16 | 仅 1 项失败；`Chapter 5 飘带右 notch depth [0.1599] != 0.08` | `rebuild_ribbon_plan` | 1 | 38/38 | 是 | 0 |

值得注意的证据差异：

- `missing_ring` 的几何外形账本仍是 0 失败——静止支撑环不改变求值表面；真正暴露问题的是第 3 章环切选边数从 60 掉到 54。这说明没有“故障类型→预设答案”的硬编码也能靠真实步骤证据定位到环规划块。
- `ridge_side` 和前一轮一样只被局部坐标系射线发现（37/38 通过），代理据此识别为环归属/局部厚度策略问题，直接选择重推环规划块，而不是继续放大同一侧的倍率。
- `combined_pose` 第一轮先修轴心模式，真实重跑仍失败；新诊断仍指向 placement，第二轮才重推整体位姿。策略切换与重跑反馈真实发生。

### 无解目标与有界停止

| 用例 | 行为 | 结果 |
| --- | --- | --- |
| `non_dyadic_ring`：左翼静止环位置 0.3，二分中点环切不可达 | 规划阶段直接拒绝，未启动任何 Blender 尝试 | `unsolvable`，0 轮，正确停止 |
| `target_contract_conflict`：左翼跨度改 1.6，但静态契约仍冻结 1.85 版本 | 初始规划可导出但契约冲突；策略检查 `rebuild_ring_plan`、`recompute_placement` 均判定为不改变当前课程，无重复空跑 Blender 后停止 | `unresolved`，2 轮策略检查，不误报成功 |
| 护栏单测：假代理每轮都改标题、假验收永远失败且 `max_rounds=2` | 初始+2 次候选评估后停止 | `unresolved`，`evaluation_calls=3`，不无限循环 |

### 六项验收指标

| 指标 | 结果 |
| --- | --- |
| 修复成功率 | **6/6 = 1.0** |
| 原有契约回归通过率 | **6/6 = 1.0**（每次接受时 38/38 全过） |
| 无关步骤修改率 | **0.0**（修复后均与金标准动作逐字节一致） |
| 每次修复引入的新缺陷数 | **0.0**（6 次修复的中间候选也未使原本通过的契约退化） |
| 平均修复轮数 | **1.1667**（7 轮 / 6 次，组合位姿 2 轮） |
| 无解目标正确停止率 | **2/2 = 1.0**（外加护栏证明上限路径） |

## 复跑

```sh
python tests/test_bow_repair.py                 # 自动发现 Blender，约 3 分 10 秒
python tests/test_bow_repair.py --blender /path/to/blender
```

测试会为每个故障使用临时目录真实导出，结束后自动清理；不会修改 `composite_target.json` 或 `composite_contracts.json`（测试断言二者与仓库冻结版本一致）。

## 未解决风险

- 修复代理是离线策略选择器，策略集合（placement/ring/thickness/ribbon 四类块）有限；不是开放式 LLM 自主修改任意规划代码。下一步接 LLM 时只需实现 `propose/apply`，但必须继续保留“只看诊断、全量回归、有界停止”三条护栏。
- 当前故障注入作用于规划产物（课程步骤），未验证“规划器源码本身有 bug”时自主改写代码策略。
- 接受标准仍是恢复冻结契约与金标准动作；开放语义下“多种合法动作路径都算修好”的等价性判定尚未验证。
- `contract_ledger.py` 当前独立复算的字段覆盖复合课程用到的全部契约；若后续课程新增自定义契约字段，需要同步扩展账本并做与 `engine/check.py` 的一致性测试。