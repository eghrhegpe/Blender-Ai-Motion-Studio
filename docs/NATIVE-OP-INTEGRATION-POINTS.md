# Blender 原生操作接入点清单（以 SPIN 为实测样本）

> 状态：当前事实源（2026-12-23）。来源：`c2a32fd`（水龙头课 + 原生 Spin）的真实改动，以及本轮补上的 `lesson_ir` 遗漏。用途：下一门课再接入一个 Blender 原生操作时，按这张表逐项检查，不必先设计新框架。

## 1. 结论先行

- 接入一个原生 Blender 操作的真实成本是**引擎侧 7 个接入点、约 40 行**（其中真正调用 Blender 的只有 9 行），不需要 `OperationSpec` 之类的统一框架。
- 容易漏的是**第 7 个点 `lesson_ir.snapshot()`**：它决定「网页/视频在这一步显示哪一份几何快照」。SPIN 起初没接，播放时会在步首直接跳到成品弯管。已修（`q>=0.85` 提交成品，与图元类一致）。
- 只有出现**第二个**原生操作、且这 7 个点里同一处反复改同一种字符串时，才值得把它们改成随命令条目派生的属性。

## 2. 七个接入点

| # | 文件 | 职责 | SPIN 实际改动 | 属性 |
| --- | --- | --- | --- | --- |
| 1 | `engine/mesh_ops.py` | 编辑模式真正执行 | 9 行：取选中顶点 → `bpy.ops.mesh.spin(steps, angle, center, axis, dupli=False, use_auto_merge=False)` → 校验 `{'FINISHED'}` | **操作特有**（不可派生） |
| 2 | `engine/scene.py` | DSL 解析 + 教学键位/提示 + 默认时长 | `edit_ops.add('SPIN')`；编译分支校验 6 个参数并给 9 条按键提示；`duration` 表加 4.4 秒 | 参数校验=特有；键位提示=特有（教学文本）；**时长登记=可派生** |
| 3 | `engine/command_catalog.py` | 写课单一事实源（语法/默认/要点/expect） | 1 条 `_cmd(...)`；`docs/COMMAND-QUICKREF.md`、`docs/commands/*.md` 由脚本重新生成 | **元数据**，必须与 2 同步（有漂移测试守门） |
| 4 | `engine/export.py` | 执行课程并抓几何快照 | `shared_touched` 集合加 `'SPIN'`（判定该步是否改动共享网格 → 是否重抓快照） | **可派生**（纯属性） |
| 5 | `engine/timeline.py` | 按键 cue 时间轴 | 5 行：SPIN 专用 9 段相位 `(.08…1.0)`，末键 Enter 占 1.88 | **操作特有**（过程节奏） |
| 6 | `engine/focus.py` | 镜头/取景焦点 | `('FACE',…,'SPIN','CUT')` 与 `('I','E','SPIN')` 各加一处 | **可派生**（"这一步会新增几何"） |
| 7 | `engine/lesson_ir.py` + `engine/film.py` | 每帧该显示哪份快照 / 是否做顶点形变 | `snapshot()` 加 SPIN 分支（`q>=0.85` 才切到成品）；`film.NO_MORPH_OPS` 加 `'SPIN'`（无可用顶点对应，避免逐帧重算） | **可派生**（"无中间几何捕获的生成型操作"） |

不改也要确认的点（SPIN 均无需改）：`check.py`（模式/expect 白名单）、`overlay.py`（HUD 时长，走 `duration` 表）、`lab.js`（中文标签有兜底）。

## 3. 判断顺序（接新操作时照做）

1. `mesh_ops.py` 写执行：优先一行原生 operator/bmesh op，前后只加「选区是否合法」「返回值是否 FINISHED」「是否产生预期面数」三类校验。
2. `scene.py` 写参数校验与按键教学；同时看 `duration` 是否需要专属节奏。
3. `command_catalog.py` 补条目，跑 `python3 scripts/command_quickref.py --write` 重新生成文档，让 `test_command_catalog_drift` / `test_command_quickref` 通过。
4. 问一句「这一步的几何在时间轴上有中间态吗？」：
   - 有（E/I/BEVEL 这类保留 `origins` 的编辑）→ 无需动 `lesson_ir`；
   - 没有（一次生成整段拓扑，如 SPIN/ARRAY/BRIDGE）→ 接 `lesson_ir.snapshot()` 的切换点，并考虑加进 `film.NO_MORPH_OPS`。
5. 跑 `python3 studio.py check <id>` 与原生回放，确认网页/视频里几何切换时机与按键提示对得上。

## 4. 已量化的实测

| 项 | 数值 | 来源 |
| --- | --- | --- |
| 引擎侧接入 | 6 文件 ≈37 行（首个提交）＋本轮 2 文件 ≈8 行 | `c2a32fd`、本轮提交 |
| 真正调用 Blender | 9 行 | `mesh_ops.py` SPIN 分支 |
| 扫掠可行性 | 4 段宽度契约失败；8/12/16 段通过；逆向 −8 段自交失败；+180° 穿入杯身 | `courses/mug/variants/SPIN.md`、`tests/test_mug_spin.py` |
| 编译层校验边界 | 只校验参数域（角度 −360..360 非零、段数 1..128、中心有限、轴 X/Y/Z），不校验几何可行性 | `scene.py` SPIN 分支 |

## 5. 现在还**不**做的事

- 不引入 `OperationSpec` 统一注册表：当前 7 个点里只有 3 处是纯字符串属性，抽出来只能省十几行，却会把 `command_catalog.py` 从单一事实源变成两套。
- 不在编译层写「弯管至少 8 段」这类魔数：段数够不够取决于半径与尺寸契约，应由课程证据（几何检查/`expect`）判定。
- 不预先给每个新操作做过程动画：先跑通静态与回放，确认这一课真的需要"看着它转"再补 `timeline` 相位。