# 高脚花器参数化目标实验（FILL 路线）

[项目首页](../../../README.md) · [文档索引](../../../docs/INDEX.md) · [高脚花器正式版](../README.md)

> 研究资料 / 目标驱动规划实验，不属于 35 步主课程，也不进入 `studio.py build goblet` 成片。
> 本页回答：蝴蝶结那套「目标声明 → 规划器 → 冻结契约」能不能复用到器皿上。

## 结论

能。把高脚花器的 13 个控制环写成 `(radius, z)` 剖面目标后，规划器推导出全部 35 步，与正式
`courses/goblet/goblet.json` **逐字段相等**（命令、标题、`near` 锚点、章节 `expect`、射线契约全部一致）；
换一份矮腹比例目标可在真实 Blender 5.2.5 里导出并通过 `engine/check.py`（35 步 / 205 暂停点），
3 个语义反例全部被冻结契约拦下。

## 文件清单

| 文件 | 角色 |
| --- | --- |
| `plan_vessel.py` | 规划器：读取目标 + 冻结契约，推导每一条 `S` / `G Z` / `E Z` / `S XY` / `SUB` / `SOLID` / `SMOOTH` 指令、底环 `LOOP` 的 `near` 锚点、控制网格章节 `expect` |
| `vessel_target.json` | 基准目标：正式高脚花器的 13 环剖面、章节文案与按章节内唯一标题匹配的逐步旁白（不含任何 `cmd` / `steps` / `near` / `expect`） |
| `vessel_target_squat.json` | 变体目标：矮腹高脚花器，13 环比例整体改写，同一套章节骨架 |
| `vessel_contracts.json` | 冻结契约：`fill` / `finish` 两章的射线命中距离、修改器栈与评估后包围盒，按目标 `name` 索引 |
| `goblet_parametric.json` | 基准目标生成物，与正式 `courses/goblet/goblet.json` 字段相等 |
| `goblet_squat.json` | 变体目标生成物，35 步 / 205 暂停点 |
| `measure_contracts.py` | 一次性测量脚本：真实导出后量 `fill` / `finish` 的评估级数值，人工复核后写入 `vessel_contracts.json`；测试不调用它反写契约 |

## 规划器推导了什么

1. **指令与魔法数**：`S XY` 因子由目标剖面相邻环半径相除得到并四舍五入到 3 位（`1.30` 保留两位），
   与正式课程手写的 `0.945 / 0.712 / 0.257 / 0.895 / 1.353 / 1.217 / 2.857 / 1.30 / 1.132 / 0.951 / 0.898 / 1.036`
   逐条一致；`E Z` 由相邻环高度差得到。
2. **选择锚点**：填补章只有最底部一圈边界，`LOOP boundary` 的 `near` 由分段数直接推导为
   `[base_r*cos(π/32)/max_r, base_r*sin(π/32)/max_r, -1]`（基准课程为 `[0.9289, 0.0915, -1]`），按实际底环半径归一化，不再手写归一化坐标。
3. **控制网格契约**：前四章的 `size` / `center` 由「已落地环链」实时算出的最大半径与最高 z 推导
   （基准目标得到 `1.1 / 1.1 / 0.11`、`1.1 / 1.1 / 0.74`、`1.1786 / 1.1786 / 1.84` 等，与正式课程一致）。
4. **评估级契约冻结**：细分 + 实体化后的包围盒、修改器栈与射线命中距离依赖 Blender 求值，不由规划器推导，
   由 `measure_contracts.py` 实测一次后人工冻结进 `vessel_contracts.json`。
5. **目标校验**：目标里出现 `cmd` / `steps` / `near` / `expect`、环半径非正、环高度不递增、未知章节类型、
   缺少冻结契约，规划器都直接拒绝。

## 实测结果

| 检查 | 结果 |
| --- | --- |
| 基准目标重建 vs 正式 `goblet.json` | `plan(base) == formal` 逐字段相等，35 步 |
| 基准生成物提交文件 | `plan(base) == goblet_parametric.json` |
| 变体目标真实 Blender 导出 + `engine/check.py` | `35 steps; 205 pause points; geometry OK` |
| 变体冻结值（实测一次） | 控制网格底封后：上→底 1.9 m、下→底 0.32 m、z=1.10 径向 0.5295 m；成品：size `[1.0656, 1.0656, 1.5792]`，center `[0, 0, 0.7904]`，杯壁 ±X 射线 `[0.5105, 0.5308]` |
| 反例 `belly_shrunk`（`S XY 1.104 → 0.95`） | 被 Chapter 3 `size [1.0, 1.0, 1.56] != [1.0591, 1.0591, 1.56]` 拦下 |
| 反例 `no_fill`（删掉 `FILL`） | 被 Chapter 4 射线 `hits [] != [1.9]` 拦下 |
| 反例 `wall_too_thick`（`SOLID 0.05 -1`） | 被 Chapter 5 `size [1.1253, 1.1253, 1.6092] != [1.0656, 1.0656, 1.5792]` 拦下 |
| 端到端门禁耗时 | 约 26 s（1 次通过导出 + 检查，3 次反例导出 + 检查） |

## 复现方式

在仓库根目录（需要 Python 3.12 + numpy + Blender 5.2；本机默认能定位到 Blender）：

```sh
# 1) 重新生成两份课程（基准与变体，各 35 步）
python3 courses/goblet/variants/plan_vessel.py \
  --target courses/goblet/variants/vessel_target.json \
  --contracts courses/goblet/variants/vessel_contracts.json \
  --out courses/goblet/variants/goblet_parametric.json
python3 courses/goblet/variants/plan_vessel.py \
  --target courses/goblet/variants/vessel_target_squat.json \
  --contracts courses/goblet/variants/vessel_contracts.json \
  --out courses/goblet/variants/goblet_squat.json

# 2) 一键验收（纯 Python 规划器断言 + 变体真实 Blender 导出 + 3 个反例）
python3 tests/test_goblet_parametric.py

# 3) 只跑不需要 Blender 的规划器部分
python3 tests/test_goblet_parametric.py --no-blender

# 4) 改了目标比例后，如何冻结新的评估级契约（只做一次，人工复核数字）
mkdir -p /tmp/goblet-variant && cp courses/goblet/variants/goblet_squat.json /tmp/goblet-variant/
/home/user/bin/blender -b --factory-startup -t 2 --python-exit-code 1 \
  --python engine/export.py -- /tmp/goblet-variant/goblet_squat.json
python3 courses/goblet/variants/measure_contracts.py \
  --target courses/goblet/variants/vessel_target_squat.json \
  --lesson /tmp/goblet-variant/goblet_squat.json
# 把输出的 goblet_squat 块写回 vessel_contracts.json，再重新生成课程并跑第 2 步
```

## 未解决风险

1. **只覆盖 FILL 路线**：`CYL → CUT → FACE → I → E` 的 cavity 路线仍由
   `courses/goblet_cavity/variants/make_variants.py` 的专用函数生成，尚未统一到 `plan_vessel.py`。
2. **评估级契约依赖一次真实导出**：新目标第一次仍需导出测量后冻结；测试不会从导出反写契约，避免「自证」。
3. **口沿与收颈形状是契约盲区**：变体的第 3 章 `expect` 只有包围盒与对称性，第 4 章射线只打底部与杯腹；
   只改杯口/杯颈半径（不影响最大半径）不会被这份契约拦住——与正式高脚花器需要判断卡补盲区的原因相同，
   该判断卡目前只挂在 `courses/goblet/goblet.json`。
4. **`near` 仍是坐标锚点**：底环 `near` 已由分段数推导，但其它课程的手写 `near` 尚未换成语义选择器。
5. **单一变体样本**：矮腹目标只验证了「比例改写」这一种目标变化；尚未覆盖腔体路线、非圆截面或带把手器型。
---

## 第二轮：教学数值一致性（P0）、段数锁（P1）与 5 造型意图实验（L3）

### P0 教学数值一致性：文案不再手写数字

- 新增 `engine/teaching_numbers.py`（纯标准库）：扫描课程 `title/prep/result` 与步骤标题中的数字声明——
  `z=<数>` 必须命中控制环高度，带「半径/收成/鼓到/外翻到/到」语境的米数必须命中控制环半径，
  其它 `X m` 必须命中「半径 / 环高 / 任意两环高差 / 壁厚 / 总高」，`N 条边`、`N 边形` 必须等于 `segments`；
  比较按文案写出的小数位四舍五入，因此可以写 `0.589 m` 指代实测 `0.589276 m`，但写 `1.32` 不能通过 `1.28`。
- `plan_vessel.py` 的文案支持占位符（`{r0:.2f}`、`{z2:.2f}`、`{foot_h:.2f}`、`{wall:.2f}`、`{segments}`、`{top:.2f}`），
  由**已实现的控制环链（含缩放因子三位小数舍入后的半径）**填充；规划结束前强制跑一遍一致性审计，
  失败即 `ValueError: teaching numbers inconsistent: ...`。
- 修复正式 `courses/goblet/goblet.json` 与 `vessel_target.json` 的 5 处文案：
  杯脚 `z=0.06→0.02`、肩部 `0.17→0.13`，细梗 `0.30/0.45/0.80 → 0.26/0.41/0.76`，
  杯腹最宽 `z=1.32→1.28`、杯口 `z=1.90→1.86`；并把语义不通的
  「再收到杯口 0.40 m 上方」改写为「再收到杯颈 0.503 m 后微微外翻」。
  重生成后 `goblet_parametric.json == goblet.json` 仍逐字段相等（35 步不变，仅 5 处文案变化）。
- 顺带修复规划器潜伏缺陷：`E Z` 命令按两位小数输出，但旧代码用未舍入的 `dz` 累计高度，
  0.055 这类步长会累积漂移（两步 0.055 实际挤出 0.12 而契约按 0.11 推导）。
  现在按命令实际值跟踪 `realized_z / realized_r`，`expect` 与文案占位符都以真实几何为准。

### P1 段数显式锁定为 32

`engine/export.py` 的 `CIRC` 仍固定 `vertices=32`；`plan_vessel.py` 现在要求 `segments == 32`，
传 24 / 48 直接报 `segments must be 32: engine/export.py CIRC is fixed at 32 vertices; extend the executor before enabling other resolutions`。
等真实课程需要其它分辨率时，先扩展执行器再放开。

### L3 实验：5 个造型意图 → 控制环 → 现有规划器 → 真实 Blender → 独立验收

声明文件 `vessel_intent.json` 只包含 5 个造型块（`proportion / foot / stem / belly / rim`）、
布局比例、采样容差与探针，不包含任何控制环列表或操作字段。

`plan_vessel_intent.py` 的闭环：
1. **意图曲面**：由 5 个意图拼出连续目标轮廓 `r(z)`：宽而稳定的外翻杯脚（幂次曲线）、
   快速收回后微收腰再放粗的细梗、下部饱满上部收颈的杯腹、轻微外翻杯口；
   区域边界 `z = 0.02 / 0.13 / 0.41 / 0.76 / 1.28 / 1.78 / 1.86` 由布局比例算出。
2. **自适应控制环**：区间端点连线与 `r(z)` 的 4 点采样偏差 > `chord_tol=0.012 m` 就二分插环（最小步长 0.055 m），
   高度对齐到 `E Z` 两位小数网格，得到 **15 个控制环**（起形杯脚 3 / 细梗 4 / 杯腹杯口 8），
   最大半径环由规划器放在 `z=1.28`。
3. **复用现有规划器**：把环链写成与基准完全相同格式的目标声明，交给 `plan_vessel.plan` 生成 39 步课程，
   **没有新建第二套生产语言**。
4. **真实 Blender 实测轮廓**：导出后读取 `output/<stem>/mesh.json` 末端快照，在 60+ 高度采样处从轴心沿 +X 射线取外表面半径，
   与意图曲面比较。偏差超限时在环上按残差补偿控制半径（抵消细分收缩），若最坏位置离已有环够远则自动加环。
5. **实测收敛**（15 环，5 轮，误差上限 0.012 m）：

| 轮次 | 环数 | 最大偏差 (m) | RMS (m) | 最差高度 |
| --- | --- | --- | --- | --- |
| 1 | 15 | 0.0234 | 0.0107 | z=0.19 |
| 2 | 15 | 0.0153 | 0.0048 | z=0.16 |
| 3 | 15 | 0.0133 | 0.0040 | z=0.16 |
| 4 | 15 | 0.0128 | 0.0036 | z=0.16 |
| 5 | 15 | **0.0103** | 0.0061 | z=0.67 |

量化结论：**控制环半径 ≠ 造型意图半径**。要得到成品表面最大半径 0.59 m，控制环最大半径需给到 0.615 m（文案实测 `0.612 m`）；
要得到收腰 0.085 m，细梗收腰环需压到 0.072 m；杯脚底圈从 0.55 m 抬到 0.56 m。规划器自动完成了这份反向补偿。

最终冻结与验收：
- `intent_contracts.json`：实测一次后冻结的 fill/finish 契约（探针、尺寸、中心、修改器栈）。
- `goblet_intent.json`：用冻结契约重新生成的 39 步课程；`engine/check.py` 输出 `39 steps; 238 pause points; geometry OK`。
- `intent_evidence.json`：逐轮环位/控制半径/误差、最终 60+ 采样对照表。

### 新增文件与复现

| 文件 | 作用 |
| --- | --- |
| `engine/teaching_numbers.py` | 教学文案数字一致性审计（纯标准库） |
| `tests/test_teaching_numbers.py` | 审计单测：过时 +0.04 文案全部命中；错半径/错边数命中 |
| `plan_vessel_intent.py`、`vessel_intent.json` | 5 意图规划器与声明 |
| `vessel_target_intent.json`、`intent_contracts.json`、`goblet_intent.json`、`intent_evidence.json` | 意图目标、冻结契约、生成课程、迭代证据 |
| `tests/test_goblet_intent_plan.py` | 纯 Python + 真实 Blender 轮廓验收门禁 |

```sh
cd /home/user/motion-studio
# P0：审计单测 + 规划器文案/段数/一致性纯测试
python3 -m unittest tests.test_teaching_numbers -v
python3 tests/test_goblet_parametric.py --no-blender
# P0/P1 全量：基准 == 正式课程、段数锁、3 个反例（含真实 Blender，约 26 s）
python3 tests/test_goblet_parametric.py
# L3：重跑整条意图闭环（约 40 s，会重写目标/契约/课程/证据并跑 check.py）
python3 courses/goblet/variants/plan_vessel_intent.py
# L3 验收门禁（默认含真实 Blender 导出 + check.py + 轮廓误差）
python3 tests/test_goblet_intent_plan.py
python3 tests/test_goblet_intent_plan.py --no-blender
```

### 本轮未解决风险

1. **意图曲面样式仍由规划器内置解析式决定**：`wide_stable / waisted / full_lower_necked / slight_flare`
   四个 `style` 名字目前只校验存在、尚未分派到不同曲线族；新增样式需要扩展 `IntentSurface`。
2. **布局比例是人工先验**：`stem_top_fraction / waist_fraction / belly_peak_fraction / neck_band`
   仍靠 4 个比例常数决定分区高度，只是从 13 个环参数压缩到了 4 个布局参数 + 关键半径。
3. **补偿只改环半径与加环，不改总高**：细分会略微拉低杯口顶高（实测包围盒 z 高度由 `check.py` 冻结为实测值），
   未对 z 方向做闭环补偿；总高偏差在冻结契约容差内，但严格意义上「成品总高 = 意图总高」尚未闭环。
4. **意图课程探针仍沿用基准坐标**（`z=1.32` 径向、`2.2/-0.3` 轴向）；对新杯型只是碰巧覆盖，通用探针选择尚未自动化。
5. **最坏误差在细梗上肩（z≈0.16）与梗顶下方（z≈0.67）之间摆动**：RMS 在第 5 轮略回升（0.0036 → 0.0061），
   当前按最大误差门禁收敛；若追求更平滑需加减速/阻尼或允许更密环。
6. **32 段以外的分辨率、腔体路线、非圆截面** 仍未覆盖；`segments` 锁定为 32。
