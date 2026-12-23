# 操作录制器可行性实验：插件能不能"让 Blender 读自己的操作"

[项目首页](../README.md) · [返回索引总览](INDEX.md) · 状态：实验记录（可行性已测，契约未接）

## 0. 结论先说

值得做插件，但**不是**"让 Blender 读自己的操作历史"那条路——Blender 没有可用的历史读取接口，实测四处全空。
可行路径只有一条：**在调用边界上录**（包 `bpy.ops`）+ **补录非操作符状态**（修改器参数、变换、向量属性）。

它交付的是"可重放的步骤"，不是"教程"。教程的另一半——每步为什么这么做、结果什么时候该出现——录不出来：
本项目 1847 条步骤标题、219 段章节前置/结果、55 篇课程叙述，一条都不在操作日志里。

## 1. 为什么"让 Blender 读自己"行不通（四处实测）

| 想读的东西 | 实测结果 | 判断 |
| --- | --- | --- |
| `wm.operators`（最近操作环形缓冲） | 后台 8 步操作后 `len=0`；xvfb 真 GUI 有窗口时仍 `0`；强制 `redraw_timer` 后仍 `0`；带 `VIEW_3D` 区域 override 仍 `0` | 接口在，脚本调用不写入，不能当历史源 |
| `wm.operator_properties_last("MESH_OT_bevel")` | 显式 `offset=0.037, segments=3` 调用之后读出 `{}`；反向给它写值后能读回自己写的值 | 是活存储，但反推不出"人刚才在重做面板里填了什么" |
| 编辑模式内的网格计数 | `subdivide(number_cuts=2)` 在编辑模式内读仍是 8 顶点，退出编辑模式后是 56 顶点 / 54 面 | 编辑模式内**不可测**，录制器必须遵守；也意味着编辑期无法逐步验收 |
| `idname_py()` 的形态 | 返回 `object.select_all`（不是 `OBJECT_OT_select_all`） | 跨版本细节会变，trace 天然绑定版本 |

结论：没有任何"事后回读"的可能。想拿到参数与结果，只能在操作被调用的**那一刻**自己接住。

## 2. 录下来能重放出什么

原型 `workbench/op-recorder/`（`recorder.py` 包装 `bpy.ops`，`roundtrip.py` 两进程对拍），
一段 13 步原生会话（立方形 → 细分 → 倒角 → 实体化 → 阵列 → 平直着色）：

| 录制口径 | 逐步一致 | 末态几何 |
| --- | --- | --- |
| 只录操作符调用 | 11/13 | **不同**，bbox 最大差 **1.2 m** |
| 操作符 + 非操作符状态 | 13/13 | **完全相同**（差 0.0 m） |

差的那 2 步全部来自同一种东西：`modifiers["Solidify"].thickness = 0.03`、`relative_offset_displace[0] = 1.1`
这类**直接属性赋值**。它在 UI 里等价于拖修改器面板的滑杆——不是一次操作符调用，操作日志里根本没有它。

## 3. 四个测量陷阱（都踩过，都是真坑）

1. **跨进程不是比特一致。** 同一条 trace 重放，第一版判据用坐标 sha 摘要，在 `transform_apply` 处判"不同"，实际只差 `1.3e-8 m`（0.013 µm，浮点噪声）。判据必须改成"结构相同 + bbox 容差 1e-6 m"，摘要只做诊断。
2. **JSON 会把 tuple 变成 list。** 修改器栈 `[('SOLIDIFY','Solidify')]` 与回读的 `[['SOLIDIFY','Solidify']]` 直接比较永远不等，一度把 4 步真实通过的步骤判成失败。
3. **写完属性立刻读 bbox 是旧值。** `bound_box` 需要显式 `view_layer.update()`，否则刚设的修改器效果看不见。
4. **向量属性不是标量。** 只采标量属性时，`relative_offset_displace` 整个丢失——阵列偏移 1.1 在重放里退回默认 1.0，bbox 差 0.2 m。补采 `array_length > 0` 的数值属性后归零。

## 4. 垂直切片：一段"自由做的杯子"能覆盖多少

为回答"值不值得"，写了一段自由会话（`workbench/op-recorder/freehand.py`）：
圆柱 → 内插一圈 → 向下挤出成杯腔 → 加圆环把手 → 转正 → 并进杯身 → 改原点 → 平滑 → 细分 + 倒角收口。**刻意不看词表写**。

| 指标 | 读数 |
| --- | --- |
| 操作符调用 | 20 |
| 能映射到 68 词表 | **17/20 = 85%** |
| 静默编辑（调用之间改的属性） | 3 条，**3/3 可折叠**进 cmd 参数（倒角 width/segments/limit_method） |
| 整段重放 | **20/20 一致**，bbox 差 0.0 m |
| 网格 | 1952 顶点 / 1892 面 |

三条不可映射的，全部是**对象级装配动作**，不是建模动作：

| 不可映射 | 词表现状 |
| --- | --- |
| `object.delete` | 课程从空场景开始，不需要删对象 |
| `object.join` | 无；合并走 `assembly_contract` 的另一套契约 |
| `object.origin_set` | 无；课程里原点由图元参数决定 |

所以 85% 这个数字的含义是：**建模动作基本覆盖（17/17），缺口集中在对象级装配**——而装配本项目已有专门契约，不必塞进 68 词表。
比"覆盖率 85%"更准确的说法是"词表的边界正好落在建模与装配之间"。

## 5. 它真正买到的东西（每条都对应本项目已有痛点）

1. **人类建模路线不必再手抄。** L7 那条"人类路线"是照意图重敲成的 Python，实测因此带出 9.97 mm 圆环近似偏差、0.428 mm 切进脖子——手抄漂移的副产品。录制器让真实操作直接成为步骤源。
2. **负控可以从真实错误里长出来。** 现在 `NC_FlatStand` / `NC_SunkCollar` / `NC_Overfold` / `NC_OpenSheet` 是手工构造的；录一段"做错了再改对"的会话，相邻两步的 delta 就是带精确参数的负控。
3. **逐步几何证据免重跑。** 每步已产出顶点/面数、bbox、坐标摘要，验收不必整段重建。
4. **版本绑定可审计。** trace 与 Blender 版本绑定，与 `native_replay.expected_input_hashes()` 同思路。

## 6. 它买不到的东西（定量）

| 教程需要的东西 | 录制能给出吗 | 本项目现状 |
| --- | --- | --- |
| 每步做什么（命令/参数） | 能，且比手写更准 | 1847 步、68 个指令词 |
| 每步为什么（标题） | 不能 | 1847 条全部由人写 |
| 章节前置条件与验收结果 | 不能 | 219 章 |
| 课程级叙述 | 不能 | 55 篇 |
| "结果什么时候出现在屏幕上" | 不能 | `lesson_ir.snapshot()` 里 `q>=0.85 / 0.48 / 1.12` 是手写教学判断 |
| 交互拖拽的真实数值 | 不能（机制层判断，本次未独立测量） | G/R/S 由鼠标驱动时，调用参数不是最终位移 |

所以插件的位置是**采集前端**，不是教程作者。`export.py` 里"68 个指令 → `bpy.ops`"的编译器仍是后端，
录制器的输出应当反着喂回同一个契约，而不是另立一套。

## 7. 闭环：录制 → 课程 JSON → 引擎原生重放

上一版这里是"下一步"，现在跑通了（`workbench/op-recorder/trace_to_lesson.py` + `body_session.py`）：

| 环节 | 读数 |
| --- | --- |
| 录制会话 | 12 次调用（圆柱 → 进编辑 → 全选 → 内插 0.25 → 挤出 −1.6 → 取消全选 → 出编辑 → 平滑 → 细分 1 → 出编辑） |
| 转成课程 | **9 步**（丢弃开头清场景 2 步 + 冗余模式切换 1 步） |
| 引擎重放 | `native_replay` 产出 `model.blend` + 5 份证据 JSON |
| 几何对拍 | **388 顶点 / 384 面 = 388 / 384，bbox 差 0.0 m** |

转换过程中必须补的三件事，恰好都是 trace 里没有的信息：

1. **环境准备 vs 教学内容。** 开头 `select_all + delete` 是"清场景"，课程本来就从空场景开始，删掉 2 步。
2. **模式状态。** 引擎拒绝"不在编辑模式时 EXIT"；trace 里两次 `mode_set(OBJECT)` 有一次是空操作，必须靠重建模式状态才能删掉。
3. **每步标题。** 9 步标题全部是占位符 `第 N 步：<cmd>`——这正是 §6 说的"录不出来的那一半"，全量课程里这一栏是 1847 条人写的句子。

负例同样重要：拿含 `object.join` 的自由杯子会话去转，转换器**显式报错** `step object.join has no vocabulary command`，不静默丢步。丢一步的课程比转不出来的课程危险得多。

## 8. 风险

- **必须走插件入口**：人手用原生 UI 时参数拿不到（见 §1 第二行），这会让插件从"旁观者"变成"必经之路"，有使用摩擦。
- **版本脆弱**：`idname_py()` 形态、操作符属性名、修改器默认值都可能变，trace 与版本强绑定。
- **编辑期不透明**：编辑模式内无法测量，逐步证据只能落在模式切换点上。
- **体积**：20 步带全状态约 35 KB，真实会话（几百步）需要裁剪成"只存变化项"。

## 9. 复现

```bash
# 13 步对拍：不带 --state 末态必不同（退出码 3），带 --state 末态相同（退出码 0）
/home/user/bin/blender -b --factory-startup -noaudio --python workbench/op-recorder/roundtrip.py -- --record /tmp/s.json --state
/home/user/bin/blender -b --factory-startup -noaudio --python workbench/op-recorder/roundtrip.py -- --replay /tmp/s.json --state
# 自由做的杯子：录 20 步并打印覆盖率，再整段重放
/home/user/bin/blender -b --factory-startup -noaudio --python workbench/op-recorder/freehand.py -- /tmp/mug.json
/home/user/bin/blender -b --factory-startup -noaudio --python workbench/op-recorder/roundtrip.py -- --replay /tmp/mug.json --state
# 纯 Python 复核覆盖率（不需要 Blender）
python3 workbench/op-recorder/vocab_map.py /tmp/mug.json
# 闭环：录制 → 课程 JSON → 引擎原生重放 → 几何对拍（输出目录必须不存在）
/home/user/bin/blender -b --factory-startup -noaudio --python workbench/op-recorder/body_session.py -- record /tmp/body.json
python3 workbench/op-recorder/trace_to_lesson.py /tmp/body.json /tmp/body-lesson.json   # 课程名须为 ASCII 字母数字连字符
python3 engine/native_replay.py /tmp/body-lesson.json --out /tmp/replay-body.py
/home/user/bin/blender -b --factory-startup -noaudio --python-exit-code 1 --python /tmp/replay-body.py -- --output /tmp/out-body
/home/user/bin/blender -b --factory-startup -noaudio --python workbench/op-recorder/body_session.py -- compare /tmp/body.json /tmp/out-body/model.blend
```