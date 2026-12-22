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