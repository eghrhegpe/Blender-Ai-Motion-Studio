# T 恤方案 C：建模方法优化与通用原语对照报告

> **状态：已由正式版 D 取代（`courses/tshirt-d`，C 的方法 + B2 的造型）。** 本报告保留为方法优化的实验记录，课程源仍在仓库但不进学员课程库（`catalog.json` 中 `hidden: true`）。正式课见 [courses/tshirt-d/REPORT.md](../tshirt-d/REPORT.md)。

> 独立分支 `course-tshirt-c`，基于 `course-tshirt-contract`（2e8c3eb，已合并最新 `origin/master` 7d5ec5d、通用 `topology` 验收与 `FACE near` 点击目标修复）。几何基线为方案 B；造型优化在独立分支 `course-tshirt-b2`，本轮不混入 C。

## 1. 结论

C 把 B 的“精确复现 AI 算好的坐标”改成“使用 Blender 通用建模能力”：

- 第二章 **19 步 → 7 步**：用 `BEND Z 180` 整体弯曲替代逐列 6 位小数搬运半椭圆，再用 `S Y 0.571429` 压出纵深；没有逐列 `VERT` 选择（0 次 / 0 个目标）。
- 第三章 **15 步 → 12 步**：`PIVOT CURSOR` 把缩放轴心固定到世界原点 3D 游标，直接删除 5 次 `G X` 中线补偿。
- 全课 **42 步 / 188 暂停点**（B 57 / 334），数值字面量字符 **106**（B 204，−48.0%）；最终几何与 B 的 native replay 最大顶点差 **0.0**。
- 新增 3 个通用原语：`PIVOT CURSOR|MEDIAN`、`BEND <axis> <angle>`、`MODAPPLY`；没有 T 恤专用宏命令，没有隐藏 Blender 操作，均先补 TDD 再入课。

## 2. B / B2 / C 统一对照

| 指标 | B 基线 | B2 造型 | C 方法 |
| --- | --- | --- | --- |
| 步数（章节） | 57（10/19/15/8/4/1） | 64（10/19/19/11/4/1） | **42**（10/7/12/8/4/1） |
| 暂停点 | 334 | 382 | **188** |
| 手动 VERT（步 / 顶点目标） | 7 / 42 | 9 / 48 | **0 / 0** |
| 数值 token / 字符 | 38 / 204 | 44 / 231 | 24 / **106** |
| 控制网格 | 42v/71e/30f | 42v/71e/30f | 42v/71e/30f |
| 实体化前 | 1542v/1472f，4 环，Euler −2 | 1734v/1664f，4 环，Euler −2 | 1542v/1472f，4 环，Euler −2 |
| 最终 | 3084v/3088f，1 分量，Euler −4 | 3468v/3472f，1 分量，Euler −4 | 3084v/3088f，1 分量，Euler −4 |
| 非流形 / 自相交 | 0 / 0 | 0 / 0 | 0 / 0 |
| 体积 (m³) | 0.003827 | 0.002986 | 0.003827 |
| 面积 (m²) | 1.93105 | 2.00697 | 1.93101 |
| 包围盒 (m) | 0.8914×0.3001×0.6816 | 0.8816×0.3052×0.6964 | 0.8913×0.3001×0.6816 |
| 壁厚中位数 / p90 | 3.86 / 3.98 mm | 2.87 / 2.97 mm | 3.86 / 3.98 mm |
| preview export/check/frames | 4.85 / 2.76 / 10.52 s | 5.06 / 2.68 / 11.03 s | **3.40 / 2.49 / 8.24 s** |

C 相对 B：步数 −26.3%，暂停点 −43.7%，数值字符 −48.0%，手动顶点选择 42→0；拓扑、体积、厚度与边界环完全等价。预览耗时下降主要来自步数/暂停点减少（成片帧数减少），不将其全部归因于单步渲染加速。

## 3. 新增通用原语与验收

| 原语 | 语义 | 引擎实现 | TDD |
| --- | --- | --- | --- |
| `PIVOT CURSOR` / `PIVOT MEDIAN` | 切换后续旋转/缩放轴心到世界原点 3D 游标或选区中点 | `scene.py` 生成 `. → 3D 游标/中点`；`export.py` 设置 `transform_pivot_point`，并对 `PIVOT` 记录保留上一步拓扑；无头 `bpy.ops.transform.resize` 不读取 pivot，`mesh_ops.py` 在 CURSOR 时给 `S/R` 传 `center_override=scene.cursor.location` | cube 单顶点 (1,1,1) 以世界原点缩放 2 → bbox size `[3,3,3]`、center `[0.5,0.5,0.5]` |
| `BEND <X\|Y\|Z> <角度>` | 物体模式给当前物体添加简易变形（`SIMPLE_DEFORM`，`BEND`）修改器 | `scene.py` 校验轴/角度非零且 ∈[−360,360]，按键 `扳手 → 添加修改器 → 简易变形 → 角度 <a>`；`export.py` 设置 `deform_axis` 与 radians(angle)；`film.py` 在顶点数不变时插值弯曲动画 | PLANE 宽 1 → `CUT 5` → `BEND Z 180` → `MODAPPLY` 得 size `[0.3183,0.6366,0.68]`、center `[0.15915,0.31831,0.34]`、拓扑 `(1,1,Euler 1,0)`；编辑模式/非法轴报错 |
| `MODAPPLY` | 物体模式应用当前物体全部修改器 | 按键 `Ctrl+A → 应用修改器`；`export.py` 依次 `modifier_apply`；`film.py` 加入 `NO_MORPH_OPS` | 同上弯曲条带应用后仍保持开放边界与 Euler 1；编辑模式报错 |

`timeline.py` 为 `PIVOT`（2.4 s）、`BEND`（3.0 s）、`MODAPPLY`（2.8 s）补按键调度。README 已补充命令说明与 C 课程小节；`test_edits.py` 覆盖正反例。

### C 课程关键步骤

- 第一章：平面弧长 `W = π·0.28 = 0.879646`，`S X 0.439823 / G X 0.439823 / S Z 0.34 / G Z 0.34`，`CUT 5 axis X near [0,0,1]` 得 7 列，`CUT 4 axis Z near [1,0,0]` 得 6 排；每章写 `topology`。
- 第二章（7 步）：`EXIT → BEND Z 180 → MODAPPLY → S Y 0.571429 → APPLY → G Y -0.16 → TAB`；`BEND Z` 把 XZ 平面条带绕 Z 弯成 XY 半圆，压扁后纵深 0.32 m。
- 第三章（12 步）：`PIVOT CURSOR` + 复制 B 的 5 个 `LOOP` 与 `S XY`（.93/.91/.88/.965/.375，全部去掉 `G X` 补偿）+ `PIVOT MEDIAN`。
- 第四至六章（13 步）：沿用 B 的肩侧 `FACE` 两块面（`normal +X`、`normal_tol .8`）、分段 `E X` 袖筒、`DEL` 留袖口、`MIRROR 0.001`、`SUB 2`、`SMOOTH`、`SOLIDIFY 0.004`。
- 验收：实体化前 4 个边界环（下摆 48 边、领口 48 边、左右袖口各 24 边），Euler −2；最终 1 分量、0 边界环、Euler −4；`ch5/ch6` 保留 B 的 X、Y 对称（C 不改造型）。

## 4. 多端一致性、性能与台灯复用

### 多端一致性

- **原生跟练**：`native_replay.py` 生成回放脚本，在全新 Blender 5.2.5 重放 42 步；最终 wire 3084 顶点，与 preview 逐顶点最大差 **0.0**，topology 步数 41/None 模式一致（见 `evidence/native_replay_check.txt`）。
- **网页 IR / HUD**：`engine/page.py` 生成 42 步 `index.html`、`lesson.ir.json`、`lesson.meta.json`、`cover.jpg`；meta/IR 步数一致，每步 keys 分割数 == hints 行数、所有 cue 行索引合法。Chromium `test_viewer_keyboard.py` 通过（键盘归属、驻留 WebGL 位姿、无冗余上传）。
- **新操作逐项核对**（见 `evidence/web_ops_check.txt`）：
  - 第 12 步 `BEND`：`简易变形：绕 Z 轴弯 180°` / `扳手 → 添加修改器 → 简易变形 → 角度 180`
  - 第 13 步 `MODAPPLY`：`应用弯曲修改器` / `Ctrl+A → 应用修改器`
  - 第 18 步 `PIVOT`：`轴心点切到 3D 游标` / `. → 3D 游标`
  - 第 29 步 `PIVOT`：`轴心点恢复中点` / `. → 中点`
  - 第 30 步 `FACE`、第 37 步 `DEL`（`X → F`）、第 39 步 `MIRROR`（三键提示）全部在真实浏览器逐项通过。
  - HUD 截图：`evidence/web_bend.png`、`evidence/web_del.png`。注：完整 build 未跑，浏览器测试用 30 fps 黑色占位 `lesson.mp4`；真实 MP4 解码未验证。
- **B2 网页**：64 步页面 + `FACE/DEL/MIRROR` 3 项 HUD 核对 + `test_viewer_keyboard.py` 通过（证据在 B2 分支 `evidence/`）。

### 性能探针（`perf_probe.py`，最新合并引擎）

- L0：2.37 s，全部确定性操作计数契约通过，0 violation；`history.scan_steps` 斜率 0.557，`film.data`/`gpu.render` 计数与基线一致；未发现新增操作引入额外全局扫描、重复计算或快照解析。
- L1：8 个探针全部 ok 且在预算内（P01 0.97/3 s，P02 1.17/4 s，P03 0.97/4 s，P04 1.22/5 s，P05 1.57/8 s，P06 1.77/8 s，P07 1.62/10 s，P08 4.18/8 s）。P07（50,688 行快照）净渲染 5.72 ms；P08 扫描计数 `427/787/1267/1747` 仍与基线一致。
- B2 分支 L0 同样 2.27 s / 0 violation，L1 8 项全 ok；`fabric` 只多一个 shader uniform，无额外阶段。

### 台灯真实薄壳 `DEL` 复用（隔离分支 `course-lamp-del`）

在独立 worktree `/home/user/motion-studio-lamp-del`（未改 `/home/user/motion-studio-lamp`）新增 `courses/lamp-del/lamp-del.json`：

- 新增 2 步：`FACE normal -Z near [0.7,0,-1]` → `DEL`，删除圆柱底面封盖后再挤出圆顶、实体化；44 步 / 195 暂停点，preview `geometry OK`。
- 灯罩实测：封闭基线 **2 个连通分量、Euler 4、体积 0.1513**；DEL 开口后 **1 个连续薄壳、Euler 2、体积 0.1027**，实体化前 1 个 64 边底口环，最终边界 0 / 非流形 0 / 自相交 0，壁厚中位数 24.75 mm。底部视角对照见 `courses/lamp-del/evidence/lamp-underside-closed.png` 与 `lamp-del-underside-open.png`。
- **暴露并修复的通用缺口**：`FACE` 的 `near` 原先只用于挑面，可见性/点击目标仍取面中心；灯罩底面中心 `[0,0,1.40]` 被立柱（半径 0.075、顶到 1.47）遮住，导致 `Hidden target in step 21`。已在 `course-tshirt-contract` 修复为：提供 `near` 时把点击目标投影到所选面平面，并加回归测试（`FACE near [0.5,0.5,1]` → 目标 `[0.5,0.5,1]`）。`DEL` 本身可直接复用；仅需更新开口后灯罩尺寸断言（1.7636→1.7877）并接受无专用命令。
- 灯罩与立柱/扩散片仍有装配穿插（跨对象相交），不属于灯罩自身非流形；本轮未改灯具装配造型。

## 5. 测试与复现

```bash
cd /home/user/motion-studio-tshirt-c
python studio.py preview tshirt-c --blender /home/user/blender-5.2.5-linux-x64/blender
python perf_probe.py --json /tmp/perf_c.json
python run_tests.py --keep-going --blender /home/user/blender-5.2.5-linux-x64/blender
```

- `run_tests.py` 默认套件结果（`evidence/tests_default.txt`）：**全部 PASS**
  `test_docs.py` / `test_perf_contract.py` / `test_perf_verdict` / unit tests (56) / `test_edits.py` / `test_native_replay.py` / `test_bow_intent.py` / `test_goblet_intent.py` / `test_course.py`；退出码 0。
- 未运行的 opt-in：`--browser` 合成冒烟、`--full` 四门完整构建、`--share`、`--research`。
- 证据目录：`courses/tshirt-c/evidence/`（`front/back/side/armpit/interior/wire_cage/hero.png`、`compare_B_B2_C_views.png`、`compare_B_B2_C_material.png`、`audit.json`、`metrics.json`、`perf_probe.json`、`tests_default.txt`、`web_ops_check.txt`、`viewer_keyboard_check.txt`、`native_replay_check.txt`、`web_bend.png`、`web_del.png`）。

### 提交

- 原语与课程实现：`1c4da20`
- 合并 `course-tshirt-contract`（含 2e8c3eb / origin/master 7d5ec5d）：`58b4d9d`
- 契约分支 `course-tshirt-contract`：`2e8c3eb`（含 `FACE near` 点击目标通用修复与回归测试）
- 台灯隔离验证 `course-lamp-del`：`4d9b398`（验证）、`5273e17`（证据与交接）
- B2 实现：`e1426ef`；B2 合并最新引擎：`d04642a`
- 本报告/README/证据文档提交为本分支当前 HEAD（见最终交付说明）。

## 6. 剩余风险与未决事项

1. **正式路线待用户拍板**：B2（造型）与 C（方法）未合并；若选 “C 方法 + B2 造型”，需把 B2 的领口/肩线/袖子下垂/领边/3 mm 与 `fabric` 移植到 C 的 `BEND + PIVOT` 路线，重新跑 preview、audit、native replay、页面与性能探针。当前 C 仍保留 B 的造型（平面领口、水平袖、默认 satin 高光）。
2. **BEND 泛化有限**：本轮只验证 `BEND Z 180` 把 XZ 平面条带弯成 XY 半圆；其它轴、负角度、多次 BEND、弯曲原点/取景方向尚需专门课程或测试覆盖，README 已注明。
3. **PIVOT 无头补偿是引擎侧实现细节**：原生回放与 preview 最大差为 0，但 Blender GUI 的轴心菜单交互未逐键录屏验证；HUD 键帽文案待教学验收。
4. **HUD 小瑕疵**：C 第二章第 14 步标题“把半圆压成椭圆纵深 0.16 米”在 HUD 右缘略截断，尚未改动。
5. **完整成片与真实视频解码未验证**：只跑 preview、代表帧、浏览器 HUD（占位 MP4）与默认测试套件；正式 `build`、MP4 全量解码、离线 ZIP/pack 未跑。
6. **台灯验证仅限隔离分支**：原 `course-lamp` 仍为封闭旧稿；`lamp-del` 只是复用验证，不是正式课程分支。灯罩与立柱/扩散片仍有跨对象装配穿插，本轮未处理。
7. **默认测试套件范围**：`run_tests.py` 默认不包含 `--browser`、`--full`、`--share`、`--research`；B2 分支全套结果待其独立运行（或复用 C 同源引擎结果）。