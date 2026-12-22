# 三路建模实验记录（雨伞 · 百叶窗 · 风扇）

> 状态：实验记录。五门课均已通过 `studio.py check/preview` 与 Blender 原生重放；定量表由
> `courses/umbrella/tools/experiment_compare.py` 从 preview 产物实测生成，不手填。

| 路线 | 课程 id | 定位 | 发射方式 |
| --- | --- | --- | --- |
| A1 雨伞·先挤出后荷叶边 | `umbrella` | 正式课（`daily` 分类，`formal/visible`） | 圆顶逐圈挤出 → 伞沿 CHECKER×2 抽 8 伞骨 → 折痕 → 细分 + 实体化 |
| A2 雨伞·褶皱先行 | `umbrella-pleat` | 隐藏对照（只做伞面） | 圆环 CHECKER 隔点缩放 → 逐圈挤出 + 球形化逐级收平 → 细分 + 实体化 |
| B1 百叶窗·阵列版 | `louver-array` | 隐藏对照 | 编辑模式缩放 + 倒角 + 倾斜 → `ARRAY Z 12 0.1` |
| B2 百叶窗·关联复制版 | `louver-copy` | 隐藏对照 | 同上单片 + 11 次 `D Z 0.1`（`linked:true`） |
| C 风扇·关联复制径向阵列 | `fan-linked` | 隐藏对照 | 单片 + 轮毂；`PIVOT CURSOR` 下 5 次 `D linked → R Z 60 → G Z` |

## 复现方式

```bash
for course in umbrella umbrella-pleat louver-array louver-copy fan-linked; do
    python3 studio.py check "$course" || exit 1
done
python3 studio.py preview umbrella            # 其余四门同理
python3 studio.py build umbrella              # 正式《雨伞》完整产物
python3 courses/umbrella/tools/experiment_compare.py            # 打印 Markdown 对照表
python3 courses/umbrella/tools/experiment_compare.py --json build/umbrella-experiments.json

# Blender 原生重放（五门逐门执行）
python3 engine/native_replay.py courses/umbrella/umbrella.json --out build/umbrella-replay.py
blender -b --factory-startup --python-exit-code 1 --python build/umbrella-replay.py -- --output build/umbrella-native

# 共享网格探针（验证 Alt+D 关联复制“改一片、全部同步”）
blender -b build/fan-linked-native/model.blend --python courses/umbrella/tools/mesh_share_probe.py -- build/fan-share.json
blender -b build/louver-copy-native/model.blend --python courses/umbrella/tools/mesh_share_probe.py -- build/louver-share.json

# 五视角灰模截图（项目截图工具）
blender -b --factory-startup --python scripts/form_shots.py -- build/form-shots-umbrella build/umbrella-native/model.blend
```

## 实验 A：雨伞两条路线（只比伞面，公平口径）

> 下表保留 316d015 的两次极角抽样版本实测。后续实际 Blender 4.3.2 复核：
> 原生 F3 连续两次得到 32→16→15；完整环以 +X 向 +Y 第一顶点为活动点，
> 单次 F3 并在 F9 设选中 1、弃选 3、偏移 3，正确得到同相位的 8 点。
> 正式课改用 `CHECKER 4`（60 步），成品与旧版伞面 6,530 顶点双向匹配，
> 最大距离约 0.36 µm，13,056 个有向三角面全部匹配。8 条径向种子边经
> 原生 Select Edge Loops 扩展为相同 48 条，免 48 次逐边点击。
> 下方旧版操作量不冒充新版本读数。
> 复核：
> `blender -b --factory-startup --python-exit-code 1 -P courses/umbrella/tools/native_controls_probe.py -- build/umbrella/preview/output/umbrella/topology.json`。

| 指标 | A1 先挤出（`umbrella` 伞面） | A2 褶皱先行（`umbrella-pleat`） |
| --- | ---: | ---: |
| 伞面步骤 / 数值字符 / 操作量 | 36 / 79 / 115 | 23 / 49 / 72（−37%） |
| 评估三角面（仅伞面） | 13056 | 6912（−47%） |
| 伞沿起伏 max−min | 0.0557 m | 0.019 m |
| 伞沿起伏率（幅度/平均半径） | 0.0642（平均 r 0.8676） | 0.0306（平均 r 0.62） |
| 角向谐波前三（幅值, k） | (4.781, 32) (3.842, 24) (2.166, 16) | (6.688, 16) (0.364, 32) (0, 31) |
| 拓扑契约 | 闭合单连通 · 零自交 · 零非流形 | 闭合单连通 · 零自交 · 零非流形 |
| 包含部件 | 伞面 + 伞杆 + 握把 + 伞尖（61 步 / 操作量 179） | 仅伞面（23 步 / 操作量 72） |

- A1 的谐波峰值全部是 8 的倍数（k=16/24/32），说明 CHECKER×2 后留下的 8 个伞骨点确实主导了伞沿形状，造型是清晰的八片荷叶边；折痕步骤（48 条径向边 CREASE 0.7）在细分后产生放射状伞骨棱线，最像真实打开的雨伞。
- A2 主谐波为单一 k=16，边缘更平缓柔和，步骤和面数都约减半，适合作为“轻量伞面”入门变体；因为它只做伞面，不替代 A1 正式课的完整装配与折痕教学。
- 踩坑记录（写入课程源的结构约束）：
  1. `EDGE` 的 `near` 坐标要按上一章实测输出（`build/umbrella/preview/output/umbrella/wire.json` 里 `Circle.001` 顶点）计算，硬编码会选错边。
  2. 俯视选中伞面径向边时若被伞杆遮挡会报 `Hidden target in step N`，给该步设 `view: [24, 62]` 解决。
  3. `CREASE` 报 `did not change evaluated surface` 的原因是细分修改器尚未激活；把 `SUB 2 + SMOOTH` 移到 `TAB → EDGE → CREASE` 之前。
  4. A1 首章曾误带 `PIVOT`/多余步骤（初版 59 步），后来结构演化为 61 步 5 章并全部带几何契约。

## 实验 B：百叶窗 ARRAY vs Alt+D 关联复制

| 指标 | B1 ARRAY（`louver-array`） | B2 关联复制（`louver-copy`） |
| --- | ---: | ---: |
| 总步数 / 数值字符 / 操作量 | 9 / 25 / 34 | 19 / 53 / 72（操作量 +112%） |
| 最终物体数 | 1（`叶片`，挂 ARRAY 修改器） | 12（`叶片` + `百叶02..12`，无修改器） |
| 评估三角面 | 2256 | 2256（完全一致） |
| 并集包围盒 | min [-0.6, -0.0712, -0.0545] / max [0.6, 0.0712, 1.1545] | 完全相同 |
| 拓扑 | 12 个连通块 · 零自交（每片 188 面） | 12 个连通块 · 零自交 |
| Blender 探针 | 单一物体 `叶片` 的修改器栈为 `ARRAY` | 12 个物体共用 1 个 mesh `Cube`（`users=12`，96 顶点） |

- 曾担心 `ARRAY Z 12 0.1` 的 0.1 m 间距会让 35° 斜板互相穿插：实测斜板 Z 向投影 0.111 m > 0.1 m 有投影重叠，但沿板面法向间距 0.1·cos35° = 0.0819 m 大于板厚 0.024 m，拓扑契约 `self_intersections: 0` 通过。
- 对比结论：**参数化阵列（ARRAY）在步骤量、操作量、物体数上全面占优**（9 步 vs 19 步，1 物体 vs 12 物体），且改间距/数量只需改修改器参数；Alt+D 关联复制版的优势是每片可单独移动/旋转且共享网格（编辑一片，12 片同步），适合需要逐片微调的场景。正式教学建议讲 ARRAY，Alt+D 版留作对照。
- 首次运行 `preview` 曾报 `IndexError: index 8 out of bounds for axis 0 with size 8`，定位为 `engine/gpu.py` 的 `_prepare_scene` 在物体数 >8 时向 8 槽 tint 缓冲越界写色；已修为截断 `[:8]` 并新增回归测试 `tests/test_terminal_render.py::TerminalRenderTest::test_prepare_scene_clamps_tints_beyond_eight_slots`。已知限制：着色器 tag 仍 clamp 在 0..7，9–12 号物体共用 7 号槽颜色。

## 实验 C：风扇径向阵列（关联复制 + PIVOT CURSOR）

| 指标 | 实测值 |
| --- | ---: |
| 总步数 / 数值字符 / 操作量 | 33 / 82 / 115 |
| 最终物体数 | 7（`轮毂` + `扇叶` + `扇叶02..06`） |
| 评估三角面 | 196（轮毂 124 + 每片 12×6） |
| 新增 1 片成本 | 3 步：`D Z 0.02 linked:true` → `R Z 60` → `G Z −0.02` |
| 各物体 Z 欧拉角 | 轮毂 0°；扇叶 0° / 60° / 120° / 180° / 240° / 300° |
| 扇叶几何质心半径 | 6 片均为 0.36 m |
| Blender 共享网格探针 | 7 物体只有 2 个 mesh 数据块（`Cube` users=6，`Cylinder` users=1），`all_blades_share_mesh: true` |
| 同步编辑探针 | 编辑 `扇叶` 共享网格 Y×0.85 后 6 片宽度全部 0.2 → 0.17 m |

- 现有能力足以表达径向复用：`D linked:true` 共享网格 + `PIVOT CURSOR` 固定轴心 + `R Z 60` 旋转 + `G Z` 回位，不需要新增“径向复制”动词。
- 暴露的两个能力缺口：
  1. **旋转阵列（带旋转的线性阵列）**：`ARRAY` 只支持恒定平移、关闭了 Object Offset，无法用修改器参数化控制每级旋转角；螺旋楼梯类课题需要它（关联复制可行但每级 3 步、不可参数化调角度）。
  2. **回放引擎不允许对关联物体进入编辑模式**：课程里尝试加一章“改一片、六片同步”（`PICK 扇叶 → TAB → ALL → S Y 0.85`）被引擎拒绝：`linked mesh editing is not supported in lesson playback; edit the saved Blender model instead`。因此“共享网格同步修改”目前只能用 `tools/mesh_share_probe.py` 在 Blender 的 `model.blend` 上证明，不能作为课程步骤教授。

## 结论与去向

1. **A**：`umbrella` 作为正式课（`daily` 分类，编号 09），`umbrella-pleat` 留作隐藏实验对照；两条路线都过几何与原生重放验收。
2. **B**：`louver-array` / `louver-copy` 作为隐藏对照对，教学主推 ARRAY。
3. **C**：`fan-linked` 作为隐藏实验；把“旋转阵列”与“课程内链接网格编辑”记为后续候选增量，本轮不贸然扩动词。