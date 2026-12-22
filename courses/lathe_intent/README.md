# 第四轮：造型意图跨形状泛化实验（开发组 / 盲测组 / 边界识别）

目标：验证 `12eceda` 的「造型意图 → 控制环 → 现有规划器 → 真实 Blender → 轮廓反馈」路线
能否脱离高脚花器工作，并且不修改 `courses/goblet/variants/plan_vessel.py` 的规划逻辑、
不为单个形状写补丁。**结论：三个旋转对称形状全部通过径向 + 轴向验收，非对称形状被明确拒绝；
实验中盲测暴露了生产规划器一个隐含假设（底环半径≈最大半径），已做一行通用修复，花器课程同步重生成。**

## 分组与声明

| 组别 | 意图文件 | 关键意图 | 结果 |
| --- | --- | --- | --- |
| 开发组 | `intent_hourglass_vase.json` | 总高 1.20 m；仅声明腰部 `position=middle, width=standard, pinch=0.62` | 14 环 / 37 步，径向最大误差 0.0064 m，口沿高度误差 0 m，关键高度误差 -0.01 m，geometry OK |
| 盲测组 | `intent_trumpet_lamp.json` | 总高 0.85 m；仅声明单调外扩 `skew=top`（无杯腹/杯口语义） | 6 环 / 21 步，径向最大误差 0.0088 m，口沿高度误差 0 m，关键高度误差 -0.011 m，geometry OK |
| 盲测组 | `intent_drum_vessel.json` | 总高 0.72 m、最大半径 0.62 m；仅声明双肩 `bulge(shoulders=2, span=wide)` | 11 环 / 31 步，径向最大误差 0.0096 m，口沿高度误差 0.0026 m，关键高度误差 0.005 m，geometry OK |
| 边界组 | `intent_asymmetric_vase.json` | `symmetry=asymmetric` + `handle` 偏心特征 | **明确拒绝**：`UnsupportedShapeError: non-rotational symmetry 'asymmetric': ... refuses to approximate an asymmetric target`，不生成课程 |

盲测声明：`trumpet_lamp` 与 `drum_vessel` 的意图只写造型描述，不含 `sampling/config/rings` 覆盖项；
所有形状共用 `lathe_intent.py::CONFIG` 一套全局参数（`chord_tol=0.010, accept_tol=0.012, axial_tol=0.012,
key_height_tol=0.025, max_iterations=8, relaxation=0.85, insert_min_gap=0.03`）。

## 闭环与泛化做法

1. **意图曲面**：`ShapeSpec` 把造型意图变成连续目标轮廓 `r(t)`，只提供三个通用特征族：
   `waist`（余弦窗收腰）、`flare`（单调外扩，`skew` 控制曲率集中端）、`bulge`（双肩平滑台阶鼓腹）。
   语义词到数值只在一张共享表里出现（`position / width / skew / span`），没有 per-shape 比例补丁。
2. **布局自动推导**：不再手填四个布局比例；`adaptive_rings` 按端点弦与 `r(t)` 的 4 点采样偏差自动二分插环，
   语义极值高度（收腰最低点、鼓腹平台中心、外扩半半径高度）自动成为取样环。
3. **复用生产规划器**：`build_target` 只生成与既有目标同格式的声明目标，交给未改规划逻辑的
   `plan_vessel.plan` 生成课程；教学文案仍用占位符绑定实际控制环数值，统一通过 `teaching_numbers` 审计。
4. **径向 + 轴向反馈**：导出后读取 `output/<stem>/mesh.json` 末端求值网格，
   - 径向：沿 20–40 个高度从轴心向 +X 射线取外轮廓，与 `r(t)` 比较；每轮把**完整误差曲线**（z/target/measured/error）写进证据；
   - 轴向：独立记录成品 rim 高度误差（`z_max - intent_top_z`）与关键特征高度误差（收腰用最小半径高度、鼓腹用近最大平台中心、外扩用半半径高度）；
   - 补偿：环半径按阻尼残差调整（0.85），最坏位置离已有环足够远时自动插环；杯口环按 rim 高度残差做 z 向补偿。
5. **冻结与验收**：实测 fill/finish 契约写入 `lathe_contracts.json`，用冻结契约重生成课程后跑真实 `engine/check.py`。

## 盲测暴露并修复的两个问题

1. **生产规划器底环锚点暗含「底环半径≈最大半径」**：
   原 `LOOP near = [cos(π/32), sin(π/32), -1]` 是相对**整网格包围盒**归一化的；喇叭灯罩底半径 0.17 m、
   最大半径约 0.42 m，点击提示落到网格外侧，最近边选到侧面竖边，`FILL` 报 `Select a closed boundary loop before FILL`。
   通用修复（`plan_vessel.py` 一行）：`near = [base_r*cos(π/32)/max_r, base_r*sin(π/32)/max_r, -1]`，
   用实际底环半径归一化。高脚花器基准课程 `near` 由 `[0.9952, 0.098, -1]` 更新为 `[0.9289, 0.0915, -1]`，
   35 步、几何与契约均不变；`goblet.json / goblet_parametric.json / goblet_squat.json / goblet_intent.json`
   已同步重生成并回归通过。
2. **宽平台鼓腹的「关键高度」不能取单一 argmax**：
   鼓形器皿腹部是宽平台，首次盲测运行按 `argmax r(z)` 得到 0.28–0.31 m，相对意图中心 0.38 m 报 -0.07~-0.10 m 假误差，
   导致迭代被错误延长到第 8 轮；改为**近最大半径平台（±0.01 m）的中心**后，第 2 轮即收敛（0.005 m）。
   被错误延长的预修运行也暴露了一个真实风险：径向最大误差在 0.008–0.015 m 间交替振荡
   （见下方风险 2），说明简单逐环残差补偿仍有局部过拟合可能。

## 验收标准逐项对照

| 指标 | 要求 | 结果 |
| --- | --- | --- |
| 新形状规划 | 不修改生产规划器规划逻辑 | 仅一行底环 `near` 归一化修复；规划逻辑未改，三个新形状零专属规则 |
| 教学文案 | 通过执行数值审计 | 三个课程均经 `plan_vessel.plan` 内建 `teaching_numbers` 审计；`planner.plan(target, contracts) == lesson` |
| 最大轮廓误差 | ≤ 0.012 m | 0.0064 / 0.0088 / 0.0096 m，均通过 |
| RMS | 独立记录 | 0.0018 / 0.0053 / 0.0064 m；每轮完整误差曲线保存在 `variants/generalization_evidence.json` |
| 轴向误差 | 单独测量口沿与关键高度 | 口沿：0 / 0 / 0.0026 m；关键高度：-0.01 / -0.011 / 0.005 m（容差 0.025 m） |
| 参数泛化 | 不为每个新模型加比例补丁 | 盲测意图无采样覆盖；通用模块无形状名分支（有测试守卫） |
| 不支持形状 | 明确拒绝或输出不确定性 | `asymmetric_vase` 拒绝并说明只支持旋转对称车削轮廓 |
| Blender 验收 | 真实导出成品 | 三门禁真实导出 + `engine/check.py`：`37 steps; 221 pause points; geometry OK`、`21 steps; 101 pause points; geometry OK`、`31 steps; 177 pause points; geometry OK` |

## 对四个架构问题的回答

1. **意图是否应该描述拓扑结构？** 是。本轮用 `features` 类型（`waist/flare/bulge`）替代固定五区语义，
   让「有没有腰、几道肩、曲率集中哪端」成为意图本身；但当前只允许单一主特征，组合拓扑（如收腰+外翻）仍需扩展。
2. **布局先验能否自动推导？** 部分可以：布局高度由语义极值与自适应曲率采样自动得到，
   不再手填四个 fraction；但语义词到数值仍集中在一张共享 token 表，属于显式先验而非从轮廓反解，
   后续可改为从目标点云/草图提取极值与曲率分布。
3. **补偿能否成为通用执行器反馈？** 本轮已证明可跨形状复用（同一套径向 + 轴向反馈处理三种不同特征族），
   但目前仍写在实验模块里，且依赖 Blender 导出后处理；把它下沉到 `engine/` 的通用执行器反馈层是下一步首选。
4. **是否应该建立统一几何误差预算？** 是。本轮已把径向、RMS、口沿高度、关键高度纳入同一证据与验收，
   但尚未分配子预算权重（例如径向 0.012 m 与轴向 0.012 m 是否共享预算）；局部曲率误差也还只是被最大径向误差间接覆盖。

## 文件与复现

| 文件 | 作用 |
| --- | --- |
| `variants/lathe_intent.py` | 跨形状意图曲面、自适应采样、目标生成、径向+轴向实测反馈闭环、边界拒绝 |
| `intent_hourglass_vase.json`、`intent_trumpet_lamp.json`、`intent_drum_vessel.json`、`intent_asymmetric_vase.json` | 开发/盲测/边界意图 |
| `hourglass_vase.json`、`trumpet_lamp.json`、`drum_vessel.json`、`variants/target_*.json` | 生成的课程与声明目标 |
| `variants/lathe_contracts.json`、`variants/generalization_evidence.json` | 冻结契约、逐轮完整误差曲线与最终对照表 |
| `tests/test_lathe_generalization.py` | 纯 Python 门禁 + 默认真实 Blender 验收 |

```sh
cd /home/user/motion-studio
# 重跑完整跨形状闭环（约 90–110 s，会重写课程/目标/契约/证据并在最后跑 check.py）
python3 courses/lathe_intent/variants/lathe_intent.py --all
# 纯 Python 门禁
python3 tests/test_lathe_generalization.py --no-blender
# 默认门禁：真实 Blender 导出 + check.py + 重新测量径向/轴向（约 30 s）
python3 tests/test_lathe_generalization.py
```

## 本轮未解决风险

1. **简单逐环残差补偿在平台肩部会振荡**：鼓形器皿预修运行径向最大误差在 0.008–0.015 m 间往复，
   RMS 也随之起伏；当前靠阻尼与平台中心指标收敛，缺少步长自适应或全局最小二乘拟合。
2. **axial 补偿只移动最上环**：口沿高度达标，但中间关键高度只测量不主动修正；鼓形 pre-fix 中关键高度误差曾达 -0.10 m 是测量定义问题，修正后为 0.005 m，但若轮廓本身漂移仍不会被修正。
3. **盲测完整性有折损**：`drum_vessel` 首轮触发关键高度指标误判并暴露振荡；虽只改了通用测量定义与花器锚点 bug、未加专属形状参数，严格意义上它已不是一次通过。
4. **单主特征限制**：复合特征（腰部 + 外扩、收腰 + 双肩等）被显式拒绝，尚不能组合。
5. **语义 token 表仍是人工先验**：`position/width/skew/span` 数值由共享表给出，不是从轮廓反解。
6. **segments 仍锁定 32**，非圆截面、非旋转对称、带把手/壶嘴器皿均不支持（后者已可明确拒绝）。
7. **课程探针自动生成但较粗**：径向探针固定取最宽腹部带中心，未针对收腰/薄颈等薄弱位置加专门探针。

---

# 第五轮：反馈稳定性对照（A/B/C）与统一几何误差预算

目标：按用户调整后的优先级，先验证反馈算法稳定性，不急着把尚未稳定的反馈下沉到 `engine/`。
实验不改生产规划器 `plan_vessel.py`、不改 `engine/`、不新增形状或课程专属分支；三种方法共用同一初始控制环、
同一测量区间、同一规划/导出/验收链路，只替换径向环半径反馈律。

## 1. 三种反馈律（同环数、同测量、同轴向补偿）

| 方法 | 机制 | 关键约束 |
| --- | --- | --- |
| A 逐环残差（基准） | 每环 `r += 0.85 * (target - measured)`，逐环按局部轮廓插值修正 | 固定环拓扑（实验禁用插环，隔离反馈律）；不记录历史最佳 |
| B 自适应阻尼 | 候选步 `base + eta * best_residual`；步失效/仅换指标时 `eta *= 0.5` 并回滚到最佳环半径+最佳残差；接受步要求总分下降且 RMS/P95 不明显恶化；单步限幅 0.004 m | 阻尼、回滚、无局部过拟合接受准则 |
| C 全局拟合 | 线性插值权重构造初始 Jacobian，每轮用阻尼 Broyden 更新；对完整密集误差曲线解带平滑正则的联合最小二乘；信赖域 0.012 m；目标函数变差则回滚到最佳状态并收缩信赖域；连续拒绝时步长再乘 0.5 沿原方向回退 | 全局灵敏度矩阵 + 正则化 + 信赖域/回滚/步长回退 |

共用实验 staging（通用规则，无形状名分支）：
- 初始环：`adaptive_rings(chord_tol=0.006)` 加一个通用底部支撑环 `base_z + 0.05`（若缺失）。底部开放/薄底在细分下会强收缩；无需支撑环时
  所有方法都会在底缘 5 cm 内出现不可由反馈修复的轮廓收缩。支撑环是通用边界环，不是形状参数。
- 固定环拓扑：三种方法都不插环，避免不同方法环数不同导致对照失真；环数：沙漏 14、喇叭 7、鼓形 13。
- 轮廓评估区：`base_z+0.05` 到 `top-0.02`，步长 0.02 m；与第四轮下边界一致，排除底/顶边界圆角带（底缘圆角带误差另行留作风险）。
- 径向与轴向每轮都用真实 Blender 导出后的 `mesh.json` 求值网格射线实测；轴向 rim 补偿三种方法完全一致（最上环 z 向修正）。

## 2. 统一目标几何误差预算（保留独立物理意义与硬约束）

| 指标 | 硬约束 | 说明 |
| --- | --- | --- |
| 最大径向误差 `radial_max` | ≤ 0.008 m | 比第四轮冻结的 0.012 m 更严格 |
| P95 径向误差 `radial_p95` | ≤ 0.006 m | 防止最大误差好、局部大面积偏差 |
| RMS 径向误差 `radial_rms` | ≤ 0.0045 m | 独立记录，绝不单独决定通过 |
| 口沿高度误差 `rim_height` | ≤ 0.008 m | 轴向独立硬约束 |
| 关键高度误差 `key_height` | ≤ 0.020 m | 轴向独立硬约束 |
| 局部曲率偏差 `curvature_mean/max` | 仅观测（`curvature_advisory=true`） | 有限差分代理对肩部/采样噪声敏感，量级 0.4–1.1 1/m，暂不设硬门禁 |

`budget_checks()` 返回**每个指标各自的布尔值**，`hard_met = all(...)`，不存在“径向+轴向+曲率合成一个欧氏距离”的掩盖；
`budget_score = 2*max/limit + 3*rms/limit + 2*p95/limit` 只用于 B 的接受判定和历史最佳轮选择，不替代硬约束。
每轮完整误差曲线（z/target/measured/error）、环半径、环移动量（step_l1 / step_linf）、变化方向、符号翻转环数、
是否满足各硬约束都写入 `variants/feedback_evidence.json`。

## 3. 真实 Blender 对照结果（开发集三形状，非新盲测）

| 方法/形状 | 轮数 | 停止原因 | 最终最大 | RMS | P95 | 口沿 | 关键高度 | 环总移动 L1 | Blender 验收 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A 沙漏 | 4 | converged | 0.0056 | 0.0040 | 0.0054 | 0 | 0.010 | 0.145 | `37 steps; 222 pause points; geometry OK` |
| A 喇叭 | 2 | converged | 0.0048 | 0.0020 | 0.0042 | 0 | 0.0043 | 0.0151 | `23 steps; 118 pause points; geometry OK` |
| A 鼓形 | 10 | max_iterations | 0.0163 | 0.0108 | 0.0153 | 0.001 | 0 | 0.6209 | 未验收（预算未通过） |
| B 沙漏 | 7 | stalled_no_improvement | 0.0072 | 0.0041 | 0.0068 | 0 | 0.010 | 0.0963 | 未验收（已回滚最佳第4轮） |
| B 喇叭 | 2 | converged | 0.0041 | 0.0025 | 0.0039 | 0 | 0.001 | 0.0065 | `23 steps; 116 pause points; geometry OK` |
| B 鼓形 | 3 | converged | 0.0069 | 0.0039 | 0.0058 | 0.0024 | 0.010 | 0.0434 | `35 steps; 208 pause points; geometry OK` |
| C 沙漏 | 2 | converged | 0.0044 | 0.0026 | 0.0043 | 0 | 0.010 | 0.0627 | `37 steps; 221 pause points; geometry OK` |
| C 喇叭 | 2 | converged | 0.0023 | 0.0010 | 0.0020 | 0 | 0.0026 | 0.0176 | `23 steps; 117 pause points; geometry OK` |
| C 鼓形 | 2 | converged | 0.0064 | 0.0030 | 0.0047 | 0.0023 | 0.010 | 0.0556 | `35 steps; 206 pause points; geometry OK` |

（误差单位 m；C 三门禁全部真实复验通过，`tests/test_feedback_stability.py` 默认再导出 C/鼓形最终环并复验一次。）

关键观察：
1. **A 在鼓形上再次暴露逐环振荡**：10 轮中 5 次 `worsened`，最大误差在 0.0070–0.0165 m 间摆动，
   单轮最多 13 个环符号翻转，环总移动 0.6209 m，是 C 鼓形 0.0556 m 的约 11 倍。
   即使取历史最佳第 8 轮（最大 0.0070、RMS 0.0047、P95 0.0063），仍不满足统一预算的 RMS/P95 硬约束——
   **单看最大误差 ≤0.012 m 会误判为成功**。
2. **B 证明了阻尼有效，但纯局部阻尼不够**：鼓形 3 轮收敛且消除 A 的来回振荡，喇叭 2 轮收敛；
   但沙漏第 4 轮达到最佳（最大 0.0072、RMS 0.0041、P95 0.0068）后连续 3 轮没有新最佳，触发 `stalled_no_improvement` 在第 7 轮停止；
   其最佳 P95 仍超过 0.006 m 预算。最大误差/口沿看似达标并不代表 P95 分布收敛。
3. **C 在三种形状上都是 2 轮收敛**，误差三项（最大/RMS/P95）与环移动量均优于 A；总轮数 A 16、B 12、C 6；
   收敛后均重测一致并跑 `engine/check.py` 通过。
4. **曲率仅作观测**：C 的 `curvature_mean` 为 0.4197 / 0.5849 / 1.0261 1/m；数值量级与第四轮基线同阶，
   和最大/RMS 并不单调一致（B 鼓形 1.1324 反而高于 C）。因此本轮没有把它伪装成硬门禁。

## 4. 不可达目标探针（`radial_max = 0.001 m`，鼓形器皿）

| 方法 | 轮数 | 停止原因 | 是否达标 | 历史最佳 | 诊断 |
| --- | --- | --- | --- | --- | --- |
| A | 10 | max_iterations | 否（最后试评最大 0.0163 m；基线不回滚） | 第 8 轮最大 0.0070 / RMS 0.0047 / P95 0.0063 | 6 次符号翻转告警，盲目跑满 10 轮 |
| C | 6 | oscillation_detected | 否（最终交付=最佳第 2 轮最大 0.0064 / RMS 0.0030 / P95 0.0047） | 第 2 轮 | 第 3 轮试探 0.0146、第 6 轮最后试评 0.0130 后触发振荡早停；停止时回滚到第 2 轮最佳状态；4 次振荡告警，未跑满 10 轮 |

结论：反馈已经能判断“**继续跑也没有新最佳**”并提前停手，且 B/C 在非收敛停止时会**重新导出并实测历史最佳状态**，不再把最后一次失败试评留在交付文件里；
但这是启发式停滞/振荡检测，不是数学上证明目标不可达，
存在把局部平台误判为不可达的风险（例如 B 沙漏停在 7 轮时只是该局部方法停滞，不代表全局方法 C 也做不到）。

## 5. 四个架构问题的本轮回答

1. **局部补偿能否变全局协调？** 部分能，且本轮证据倾向 C：B 用阻尼/回滚把局部残差抖动压住并解决鼓形，但在沙漏仍被局部
   灵敏度耦合卡在 P95 0.0068；C 用完整曲线 + 全局灵敏度 + 平滑正则联合改环半径，三种形状 2 轮收敛、环移动量更低。
   但 C 的 Jacobian 仍是 Broyden 近似/插值初始化，未证明对更大控制环数与非凸形状稳定。
2. **意图能否脱离语义词表？** 尚未。本轮的轮廓测量与 C 的全局残差已经直接面向密集目标曲线，但“意图→形状”仍依赖
   `waist/flare/bulge` 与共享语义 token；没有实现从目标点云/轮廓自动提取极值、平台、腰位和曲率分布。
3. **反馈能否判断自己已经无法继续改善？** 已有可用的工程雏形：`converged`（独立硬预算）、`stalled_no_improvement`（连续无新最佳）、
   `oscillation_detected`（环残差符号翻转）；探针中 C 6 轮止损并回滚最佳而 A 跑满 10 轮。但它只能判断“启发式停滞”，
   **不能证明不可达、也不能可靠区分离散化噪声与局部过拟合**；需要保留历史最佳状态、报告不确定性，并考虑停滞时切换策略而非硬停。
4. **能否建立统一的目标几何质量契约？** 本轮在实验模块建立了独立硬约束 + 曲率 advisory 的统一预算与逐指标 bool 检查，
   避免 RMS 好掩盖关键位置严重变形（B 沙漏、A 鼓形最佳轮即例子）。它尚未下沉 `engine/`；曲率代理还不可靠；
   分预算优先级（如口沿 vs 最大径向谁先触发）也仍需产品定义。

## 6. 文件与复现（独立 worktree）

新增/改动：
- `variants/feedback_stability.py`：A/B/C 对照、统一预算、逐轮证据、停止诊断、证据组装。
- `variants/feedback_evidence.json`：9 个主用例 + 2 个不可达探针的完整逐轮误差曲线与验收结果。
- `tests/test_feedback_stability.py`：纯 Python 证据/独立硬约束/方法结论门禁；默认带真实 Blender 复验 C/鼓形。
- `courses/lathe_intent/README.md`、`docs/INDEX.md`、`run_tests.py` 登记。
- 第六轮继续在 `variants/feedback_stability.py` 上补充通用底部支撑环吸附规则，并新增 3 个盲测意图与证据（见下节）。
- 第七轮新增 3 个边界盲测意图（既有 token 的未测组合），首次 C 运行 3/3 通过，并记录 D/E 候选稳定化方案的回退证据（见末节）。
- 未修改 `engine/`、未修改生产 `plan_vessel.py`、未新增生产课程 JSON、未改变 `segments=32` 与非对称拒绝边界。

复现命令（在独立工作区 `/home/user/motion-studio-feedback`，基线 `d319293`）：

```sh
cd /home/user/motion-studio-feedback
# 完整 A/B/C × 三形状（真实 Blender，约 4–5 分钟），输出原始用例
python3 courses/lathe_intent/variants/feedback_stability.py --method all --out /tmp/feedback_cases.json
# 不可达目标探针（radial_max=0.001 m）
python3 courses/lathe_intent/variants/feedback_stability.py --method A --shape drum_vessel --radial-max 0.001 --iterations 10 --out /tmp/probe_A.json
python3 courses/lathe_intent/variants/feedback_stability.py --method C --shape drum_vessel --radial-max 0.001 --iterations 10 --out /tmp/probe_C.json
# 组装最终证据
python3 courses/lathe_intent/variants/feedback_stability.py --assemble --out courses/lathe_intent/variants/feedback_evidence.json
# 纯门禁与默认真实 Blender 门禁
python3 tests/test_feedback_stability.py --no-blender
python3 tests/test_feedback_stability.py
```

## 7. 本轮未解决风险

1. **B 的泛化上限**：自适应阻尼只解决鼓形，沙漏在 P95 0.0068 停滞；调更小步长或放宽接受准则能否通过未证明，且不在本轮为单形状打补丁。
2. **C 的 Broyden 稳定性依赖初值**：正常预算 2 轮即停，避开了后续更新；不可达探针第 3 轮仍出现 0.0146 m、第 6 轮 0.0130 m 的短暂大偏差后回滚，说明近似 Jacobian 在接近固定拓扑离散地板时仍会高估方向可靠性。
  信赖域/回滚抑制了发散，但未证明对更复杂环分布稳定。
3. **停止诊断是启发式**：`stalled_no_improvement` 可能在局部平台提前停（B 沙漏），也可能被噪声刷新推迟；不能确认全局不可达。
4. **曲率指标仍是有限差分代理**：对肩部/宽平台采样敏感，只做观测，未纳入硬门禁；后续需解析/平滑曲率估计后再讨论子预算。
5. **测量区边界**：固定排除 `base_z+0.05` 以下与 `top-0.02` 以上（底/顶圆角带），所以底缘局部收缩未被统一预算覆盖；
   此外固定环拓扑（禁用插环）只用于隔离反馈律，生产闭环的插环策略尚未与此对照合并。
6. **轴向补偿仍只动最上环**：关键高度只测不主动修；本轮三形状关键高度均 ≤0.01 m，但中间高度漂移的主动修正未做。
7. **测试集不是新盲测**：本轮使用第四轮同一组三个形状调参/对照（其中喇叭未单独调参，但不再是新形状盲测）；跨形状泛化稳定性需新盲测形状再确认。
8. **未下沉 engine/**：统一预算与停止诊断仍只在实验模块；按用户要求暂缓抽象接口，避免把振荡行为固化进生产能力。

---

# 第六轮：新盲测形状验证 C 全局拟合（初始 2/3 → 通用支撑环修复后 3/3）

目标：在第五轮对照后继续验证 C 是否脱离已知三形状工作，同时不扩展语义词表、不增加复合特征、不写形状专属分支。
新增 3 个盲测意图（全部复用现有 `waist / flare / bulge` 单特征与同一套 C 反馈、同一统一误差预算）：
- `intent_blind_upper_waist.json`：高位软腰强收缩（height 1.35、position=upper、width=soft、pinch=0.70）
- `intent_blind_bottom_flare.json`：底端陡扩单调外扩（height 1.00、skew=bottom）
- `intent_blind_short_bulge.json`：短身圆肩鼓腹（height 0.55、span=round、max_radius 0.54）

## 1. 首次盲测结果（未改任何参数）

| 形状 | 轮数 | 结果 | 说明 |
| --- | --- | --- | --- |
| 高位收腰长瓶 | 2 | 通过 | 最大 0.0056 / RMS 0.0019 / P95 0.0034，Blender OK（35 步 / 207 暂停点） |
| 底扩喇叭台灯 | 5 | **失败** | 第 5 轮 `oscillation_detected`；最佳第 3 轮最大 0.0079、RMS 0.0037、P95 0.0061；最大误差始终在 z=0.07 底缘 |
| 短身圆肩罐 | 3 | 通过（旧 staging） | 最大 0.0059 / RMS 0.0037 / P95 0.0051，Blender OK |

**首次盲测通过率 2/3，不是一次通过。** 失败点暴露的是一个通用 staging 假设，而非形状特例：
`initial_rings` 在已有自适应环距离 `base_z+0.05` 小于 0.015 m 时会跳过支撑环；底扩喇叭台灯的自适应环落在 0.08，
于是缺少 0.07 底缘支撑环，底部细分圆角收缩永远落在 z=0.07 的最大误差上，C 只能把基环半径推大并引发振荡。

## 2. 修复与复测（盲测后通用修复，明确标注）

通用规则修改：`initial_rings` 必须提供精确的 `base_z+0.05` 支撑环；若附近 0.02 m 内已有自适应环，
**把那只环吸附到支撑高度**，而不是再新增一只相隔 1 cm 的重复环（过薄环带会放大细分响应非线性）。
- 旧三形状的初始环集合完全不变（它们本来就有 0.07 环），所以第五轮 A/B/C 对照证据不受影响。
- 底扩喇叭台灯、短身圆肩罐的环集合发生变化，随后在 C 下重跑；这是**盲测后修复**，不能宣称原始盲测 3/3。

复测结果（统一预算、固定环拓扑、真实 Blender）：

| 形状 | 环数 | 轮数 | 最终最大 | RMS | P95 | 关键高度 | 环移动 L1 | Blender 验收 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 高位收腰长瓶 | 13 | 2 | 0.0056 | 0.0019 | 0.0034 | 0.014 | 0.0513 | `35 steps; 207 pause points; geometry OK` |
| 底扩喇叭台灯 | 7 | 2 | 0.0033 | 0.0014 | 0.0020 | 0.0014 | 0.0416 | `23 steps; 117 pause points; geometry OK` |
| 短身圆肩罐 | 9 | 3 | 0.0047 | 0.0024 | 0.0039 | 0.005 | 0.0945 | `27 steps; 148 pause points; geometry OK` |

（所有数值均由 `variants/blind_round6_evidence.json` 生成。）

## 3. 第六轮结论与风险

1. **C 的跨特征泛化得到加强**：三个新盲测意图（不同腰位/不同 skew/不同高宽比）在修复通用支撑环 staging 后全部通过，且均为 2–3 轮。
2. **首次盲测失败仍有价值**：它证明“固定环拓扑 + 底部支撑环跳过阈值”会在新比例上制造不可由反馈修复的底缘伪差；
   通用修复后通过，但不能把 3/3 当成原始盲测一次通过。
3. **仍未解决的 C 稳定性问题**：不可达探针中 C 仍需 6 轮、出现两次 0.013–0.015 m 的试探大偏差后才被振荡早停；
   说明 Broyden 近似 Jacobian 在接近固定拓扑离散地板时仍不可靠，反馈稳定性不能只靠“最终 2 轮收敛”宣称完成。
4. **下一步**：在把 C 下沉 `engine/` 前，应继续验证新 blind 形状的更大参数边界（更极端肩部/腰部曲率），
   并研究更保守的全局更新（如小步长梯度/线搜索或环拓扑联动插入）以及停止策略的可解释性。


---

# 第七轮：边界参数盲测与稳定化候选回退

目标：不改任何采样/反馈参数，只换现有语义 token 的未测组合，检查 C 的边界泛化。
三个新盲测意图均在首次运行前声明，使用现有单个特征：
- `intent_blind_lower_sharp_waist.json`：低位锐利强收腰（lower + sharp + pinch 0.82，height 1.10）
- `intent_blind_top_flare.json`：顶扩落地灯（skew=top，height 1.20，单调外扩）
- `intent_blind_wide_bulge.json`：宽肩大腹矮罐（span=wide，max_radius 0.60，height 0.80）

## 1. 首次边界盲测结果（C，未调参）

| 形状 | 环数 | 轮数 | 最大径向 | RMS | P95 | 关键高度 | 环移动 L1 | Blender |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 低位锐腰长瓶 | 13 | 2 | 0.0072 | 0.0029 | 0.0059 | 0.014 | 0.0715 | `35 steps; 207 pause points; geometry OK` |
| 顶扩喇叭落地灯 | 6 | 1 | 0.0060 | 0.0042 | 0.0058 | 0.0186 | 0.0 | `21 steps; 102 pause points; geometry OK` |
| 宽肩大腹矮罐 | 15 | 4 | 0.0067 | 0.0028 | 0.0055 | 0.0 | 0.1562 | `39 steps; 235 pause points; geometry OK` |

**首次边界盲测通过率 3/3**，说明 C 在当前单特征 token 空间内没有只适配第六轮三个比例的迹象；
其中低位锐腰与顶扩落地灯贴近预算边缘（P95 0.0059/0.0058，RMS 0.0042），提示预算余量并不宽裕。
完整轨迹和真实 Blender 验收记录见 `variants/blind_round7_evidence.json`。

## 2. 稳定化候选：D 与 E 的尝试及回退

针对不可达探针的试探大偏差，实验了两个候选，**均未采用并从 `feedback_stability.py` 回退**：
- **D（风险感知峰值上限 + 目标函数停止）**：将每轮步长峰值限为 `max(0.003, 0.75 × 当前最佳最大误差)`，并用全局残差平方和目标停止。
  不可达探针 6 轮 `stalled_no_improvement`，最佳最大误差 0.0066 m（不优于 C 的 0.0064 m），且峰值上下界/停止策略仍是启发式。
- **E（仅接受态更新 Broyden + 几何回溯）**：拒绝态不更新 Jacobian，同方向折半重试。
  不可达探针 9 轮 `oscillation_detected`，最佳 0.0061 m，但出现 0.0146/0.0196 m 试探大偏差；
  更严重的是在可达的宽肩大腹矮罐上 5 轮振荡失败（最佳 0.0103 m > 预算），而 C 同形状 4 轮通过。
  说明“拒绝态完全不更新 Broyden”会丢失有用的曲率信息，不能作为通用替换。
- **F（按环间距加权的斜率平滑正则）**：将相邻环半径差按 `1/Δz` 加权，想抑制肩部 4 cm 窄环带的过弯响应。
  不可达探针最佳 0.0047 m（优于 C 的 0.0064 m），但需要 9 轮且仍有 0.0144 m 试探偏差；
  可达的低位锐腰长瓶 2 轮但最大 0.0072 m 未改善，短身圆肩罐 3 轮误差略降（0.0041/0.0019/0.0033）；混合收益，未采用。

结论：C 仍是当前最优的统一路线；不可达探针的瞬态试探偏差属于“真实 Blender 每次必须评估候选”的固有限制，
下一步若要继续改善，应做带真实试评预算的显式线搜索/信赖域比率，而不是只改缩放系数、正则权重或丢弃拒绝态信息。

## 3. 停止时最佳状态回滚（工程补齐）

此前 B/C 虽然保存历史最佳指标，但非收敛停止时 `final_metrics` 和交付文件仍是最后一次失败试评的状态（例如 C 探针第 6 轮 0.0130 m）。
本轮在 `run_case` 中补齐：当 B/C 以 `stalled_no_improvement` / `oscillation_detected` / `max_iterations` 等非收敛原因停止且最佳轮不是最后一轮时，
用历史最佳轮的 `ring_z + control_radii` **重新导出并真实 Blender 重测**，`final_metrics` 写回滚后的实测值，`last_trial_metrics` 单独保留最后试评；
`restored_iteration` 标明回滚轮次。A 作为对照基线保持不回滚。
复验：B 沙漏回滚到第 4 轮，最终 0.0072/0.0041/0.0068（最后试评 0.0078/0.0053/0.0075）；C 探针回滚到第 2 轮，最终 0.0064/0.0030/0.0047（最后试评 0.0130/0.0070/0.0091）。
两者仍不满足硬约束，但交付状态不再因停止判定而劣化。


---

# 第十一轮：模型可信度诊断层原型（不接管控制 C 主基线）

目标：在冻结阈值、Broyden 裁剪 `[0,1.2]`、生产规划器与 `engine/`、语义词表、segments 和九形状验收契约的前提下，验证
“优化器能否判断自己预测的几何响应是否仍然可信”。新增 `variants/feedback_trust.py`，控制 C 与 9 个形状证据保持原样。

## 1. 报告口径调整

- 九个可解形状：初始即合格 1/9（仅 `blind_top_flare`，初始采样已满足预算、反馈移动为 0）；初始不合格 8 个中控制 C 修复后通过 8/8；修复后独立 Blender 验收 9/9。
- 边界专项 0.01 m 独立验收审计 4 个形状（lower_sharp_waist、top_flare、wide_bulge、short_bulge），4/4 通过；其中 lower_sharp_waist P95 余量仅 1.7%，wide_bulge 0.02 m 采样漏掉 0.0004 m 局部峰值（0.01 m 最大 0.0070）。
- 采样分层：0.02 m 运行时反馈；0.01 m 常规独立验收；0.005 m 边界压力审计。所有验收记录 `sample_count`、`z` 覆盖范围与 `numpy.percentile(linear)` P95 口径。

## 2. 诊断层与三组实验

`TrustDiagnostics` 每轮比较 `J @ Δr` 预测变化与实际 Blender 变化，按残差目标 `φ=mean(e²)` 计算 trust-region ratio `rho`，并记录 corr、拟合增益、符号反转比例、max/RMS/P95 预测与实际变化；按最近控制环划分局部区域，维护
`trusted → degraded → untrusted → recovering → trusted` 状态机。

| 组 | 对象 | 对照 C（轮数/停止/独立 0.01） | 可信度门控原型（轮数/停止/独立 0.01） | 结论 |
| --- | --- | --- | --- | --- |
| A | blind_wide_bulge | 4 / converged / max 0.0070、P95 0.0053 | 4 / converged / max 0.0072、P95 0.0052，geometry OK | 无回归；第 2 轮 degraded、第 3–4 轮 untrusted，2 次受门控更新 |
| B | blind_lower_sharp_waist | 2 / converged / max 0.0072、P95 0.0059 | 2 / converged / max 0.0072、P95 0.0059，geometry OK | 无回归；薄余量下仍 2 轮通过 |
| C | drum_vessel 不可达探针 | 6 / oscillation_detected / 最佳 max 0.0064 | **3 / model_untrusted** / 回滚最佳第 2 轮 max 0.0064 | 无效轮数 6→3；最佳状态不变，仍不可达 |

## 3. 反事实与边界

纯合成测试（`tests/test_feedback_trust.py`）验证：
- 局部响应方向反转：受影响的单个环区域第 1 步 `degraded`（gate=0.5）、第 2 步 `untrusted`（gate=0），其余区域保持 `trusted`（gate=1）；
- 局部隔离：`apply_trust_gate` 只缩放失效区域提议半径，可信区域严格保持原提议增量；
- 恢复：连续两次独立观测恢复正常后，区域按 `untrusted → recovering → trusted` 恢复；
- 采样不足单独标为 `sampling_insufficient`，不下冻结更新、不混同为模型失真；
- 连续失真且无新最佳仅标记为 `possible_reachability_boundary`，不声称数学不可达证明。

## 4. 判断与冻结项

可信度层已能比振荡计数更早识别探针失真（第 2 轮 degraded、第 3 轮 untrusted 并停止），同时保持 A/B 可达形状收敛。
但原型门控在全信度为 `model_untrusted` 时的全局停止守卫仍按“任一区域 untrusted + 无新最佳”处理，尚未按局部失效比例做精调；
且 B 组在收敛后的最后一步也被标为 degraded，说明诊断阈值还需要更多边界样本校准。
本轮未修改控制 C、原始阈值、Broyden 裁剪、生产规划器/`engine/`、语义词表、复合特征、segments 或九形状契约。
