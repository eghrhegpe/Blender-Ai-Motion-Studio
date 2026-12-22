# T 恤正式版 D：C 方法 + B2 造型融合报告

> 正式分支 `course-tshirt-d`，工作区 `/home/user/motion-studio-tshirt-d`。基于最新 `origin/master`（已完成合并）合并 `course-tshirt-c` 与 `course-tshirt-b2`，保留 B、B2、C 作为独立实验基准；B 路原语压力测试与 C 路全课程复用审计均已完成并进入本分支。

## 1. 结论

正式版 D 以 **C 的通用建模方法** 为主线、以 **B2 的造型** 为最终标准，同时继承拓扑验收契约：

- **49 步 / 240 个暂停点**（6 章，章节步数 9/7/17/11/4/1），达到建议验收预算上限；相比 B2（64 步 / 382 暂停点）步数减少 **23.4%**、暂停点减少 **37.2%**、数值输入字符减少 **41.6%**（135 vs 231），且保留 B2 的 2 步 6 点局部领口选点（不强行清零）。
- **造型不劣于 B2**：最终 3468v / 6944e / 3472f，1 个连通闭合壳，Euler −4，非流形 0，自相交 0，体积 0.002985 m³，包围盒 0.8816×0.3050×0.6964 m，壁厚中位数 **2.87 mm**（p90 2.97 mm），与 B2 表面 Hausdorff 最大 **0.000248 m（0.25 mm）**，差异仅来自按预算把 `0.439823→0.4398`、`0.571429→0.571` 的数值裁剪。
- **教学操作量显著优于 B2**：逐列搬点 0、手工中线 `G X` 补偿 0、VERT 仅 2 步（6 个顶点，均有教学塑形价值）；`ALL` 多余全选 0；数值字面量 31 token / 135 字符。
- **通用能力沉淀**：`PIVOT CURSOR|MEDIAN`、`BEND <axis> <angle>`、`MODAPPLY`、`FACE near` 点击投影、可选顶层 `"cursor":[x,y,z]`、`FILL` / `DELETE_FACE` 与既有 `DEL` 并存、`topology` + `modifiers` + `rays` 章节契约，全部为通用引擎能力，无 T 恤专用宏。
- **真实交付验证**：完整 `build` 渲染 4363 帧、145.434 s H.264/AAC 成片（1440×810，30 fps）并全量解码通过；离线 `pack V4`（9.63 MB ZIP）完整解压后 MP4 解码、真实浏览器 MP4 `readyState=4`、11 个代表步骤 HUD 逐项核对、键盘/WebGL 契约、独立 `replay.py` 全部通过。
- **默认测试套件全部 PASS**（3 项审计 + 9 项门禁，含新增 `tests/test_primitives_stress.py` 与 `tests/test_tshirt_d.py`；最终复跑见 `courses/tshirt-d/evidence/tests_default.txt`）。

## 2. 四版统一量化对照

数据口径：B 基线取本轮用户指定的干净提交 `1d5b7b2`（57 步 / 334 暂停点；主线后续另有 B 修订版，不混入本轮对照）；B、B2、C 几何与审计来自各自 `evidence/metrics.json` 与 `audit.json`；D 来自最终构建模型 `build/tshirt-d/output/tshirt-d/model.blend` 的 `courses/tshirt-d/evidence/audit.json`、`metrics.json` 与 `tests/test_tshirt_d.py`。

| 指标 | B 基线 | B2 造型 | C 方法 | **D 正式版** |
| --- | --- | --- | --- | --- |
| 步数（章节分布） | 57（10/19/15/8/4/1） | 64（10/19/19/11/4/1） | 42（10/7/12/8/4/1） | **49（9/7/17/11/4/1）** |
| 跟练暂停点 | 334 | 382 | 188 | **240** |
| 手动 VERT 选择（步 / 顶点目标） | 7 / 42 | 9 / 48 | 0 / 0 | **2 / 6**（仅领口塑形） |
| 数值字面量（token / 字符） | 38 / 204 | 44 / 231 | 24 / 106 | **31 / 135** |
| 控制网格规模 | 42v / 71e / 30f | 42v / 71e / 30f | 42v / 71e / 30f | 42v / 71e / 30f |
| 实体化前求值网格 | 1542v / 1472f | 1734v / 1664f | 1542v / 1472f | **1734v / 1664f** |
| 实体化前拓扑 | 1 分量 / 4 环 / Euler −2 | 1 分量 / 4 环 / Euler −2 | 1 分量 / 4 环 / Euler −2 | **1 分量 / 4 环 / Euler −2** |
| 最终求值网格 | 3084v / 3088f | 3468v / 3472f | 3084v / 3088f | **3468v / 3472f** |
| 最终拓扑 | 1 分量 / Euler −4 | 1 分量 / Euler −4 | 1 分量 / Euler −4 | **1 分量 / Euler −4** |
| 非流形边 / 自相交 | 0 / 0 | 0 / 0 | 0 / 0 | **0 / 0** |
| 体积 (m³) | 0.003827 | 0.002986 | 0.003827 | **0.002985** |
| 包围盒 (m) | 0.8914×0.3001×0.6816 | 0.8816×0.3052×0.6964 | 0.8913×0.3001×0.6816 | **0.8816×0.3050×0.6964** |
| 壁厚中位数 / p90 (mm) | 3.86 / 3.98 | 2.87 / 2.97 | 3.86 / 3.98 | **2.87 / 2.97** |
| 材质 | 默认 satin | `fabric` | 默认 satin | **`fabric`** |
| 方法主线 | 逐列搬点 | B 步骤 + 造型微调 | BEND + PIVOT | **C 方法 + B2 造型** |

- D 相对 B2：步数 −15（−23.4%）、暂停点 −142（−37.2%）、数值字符 −96（−41.6%）、逐列 `VERT` 48→6 个目标、手工中线补偿 4→0，同时最终顶点/面数、拓扑、体积、包围盒、厚度与材质保持 B2 水平。
- 同机位八类截图（`evidence/compare_B_B2_C_D_views.png`、`compare_B_B2_C_D_details.png`）显示：D 与 B2 的正面、侧面、背面、斜视轮廓一致，均为 B2 的宽松衣身、前低后高圆领、连续领边、自然垂袖；控制网格视图显示 D 与 B2 同属 B2 造型控制笼（肩线抬高、袖子下垂），与 B、C 水平袖/平领口明显不同。

## 3. D 验收目标逐项核对

| 验收指标 | 目标 | D 实测 | 结果 |
| --- | --- | --- | --- |
| 建模步骤 | ≤ 49 | 49 | 达标 |
| 教学暂停点 | ≤ 240 | 240 | 达标（恰为预算上限） |
| 手动逐列选点 | 0 | 0 | 达标（第 2 章无 VERT） |
| 局部 VERT 选择 | ≤ 2 步 | 2 步 / 6 点 | 达标（前领 4 点 + 两侧 2 点） |
| 手动中线补偿 | 0 | 0 | 达标（第 3 章无 `G X`） |
| 数值输入字符 | ≤ 140 | 135（31 token） | 达标 |
| 实体化前开口 | 4 | 4 环：下摆 48 边、领口 48 边（z 跨度 0.065）、左右袖口各 24 边 | 达标 |
| 最终连通分量 | 1 | 1 | 达标 |
| 最终 Euler | −4 | −4 | 达标 |
| 非流形边 | 0 | 0（loose 0） | 达标 |
| 自相交 | 0 | 非相邻自相交 0，跨对象重叠 0 | 达标 |
| 壁厚中位数 | 接近 2.87 mm | 2.87 mm（p90 2.97 mm，2–6 mm 占 77.1%，449 射线） | 达标 |
| 默认测试 | 全部 PASS | 全部 PASS（见 `evidence/tests_default.txt`） | 达标 |
| 造型不劣于 B2 | 不劣于 | D↔B2 表面 Hausdorff 0.000248 m（0.25 mm），同拓扑同轮廓 | 达标（数字裁剪误差） |
| 教学操作量显著优于 B2 | 显著优于 | 步数 −23.4%、暂停点 −37.2%、数值字符 −41.6%、逐列选点 0 | 达标 |
| 原生回放一致性 | — | D preview ↔ 独立 Blender 重放 Hausdorff 1.37e-7 m | 通过 |

## 4. D 实现与融合细节

| 模块 | D 采用 | 说明 |
| --- | --- | --- |
| 半身控制网格 | C 弧长网格 | `PLANE → R X 90 → S X 0.4398 → G X 0.4398 → S Z 0.34 → G Z 0.34 → CUT 5 (axis X) → CUT 4 (axis Z)`，9 步（C 的 `ALL` 去掉，`TAB` 已全选） |
| 半椭圆成型 | C 整体 BEND | `EXIT → BEND Z 180 → MODAPPLY → S Y 0.571 → APPLY → G Y -0.16 → TAB`，7 步；标题缩短为「压出 0.16 米椭圆纵深」修复 HUD 截断 |
| 衣身缩放 | C 原点轴心 | `PIVOT CURSOR` + B2 的 4 条环线缩放（.98/.93/.96/.36）直接以世界原点为轴心，删除 4 个手工 `G X` 补偿；结尾 `PIVOT MEDIAN` |
| 衣身比例 | B2 宽松轮廓 | 下摆 0.98、腰线 0.93、肩线 0.96、领围 0.36，均保留 B2 数值 |
| 领口 | B2 前低后高圆领 | 领围 `S Y 0.94`，2 步 VERT：前领中央 4 点 `G Z -0.065`，两侧 2 点 `G Z -0.030` |
| 领边 | B2 连续挤出 | `E Z 0.016` 挤出集成领边 |
| 肩部 | B2 肩线上抬 | 肩线 `G Z 0.035` |
| 袖子 | B2 自然垂袖 | 肩侧两块 `FACE`（`normal +X`、`normal_tol 0.8`）连续 3 段 `E X`（0.045/0.100/0.028）+ 下垂 `G Z`（-0.010/-0.045/-0.008）+ `S Y 0.82` / `S Z 0.70` / `S YZ 0.96` + `DEL` 留袖口，共 11 步 |
| 材质 | B2 `fabric` | 顶层 `material:"fabric"`，`color:[.86,.82,.73]` |
| 布料厚度 | B2 3 mm | `MIRROR 0.001 → SUB 2 → SMOOTH → SOLIDIFY 0.003` |
| 拓扑验收 | contract 分支 | 每章写入 `expect.衣身.topology`；第 3 章起移除 Y 对称，第 5/6 章仅保留 X 对称 |

- D 课程文件：`courses/tshirt-d/tshirt-d.json`；回归契约：`tests/test_tshirt_d.py`（`D contract OK: 49 steps, 240 pauses, 4 openings -> 1 shell, Euler -4, replay Hausdorff 1.365714012990793e-07 m`）；审计工具：`courses/tshirt-d/tools/audit_blend.py`。
- 合并 `origin/master` 时保留双方能力：`DEL`（X→F）与 `FILL`（F）/`DELETE_FACE`（X→仅面）并存；章节 `expect` 同时支持 `topology` 与 `modifiers`/`rays`；`NO_MORPH_OPS` 与 `timeline` 同时包含 `PIVOT/BEND/MODAPPLY/FILL/DELETE_FACE`；`FACE` 保留 `normal_tol`、多 `near` 目标与点击点投影，并采用主线的凸多边形内判定。`courses/catalog.json` 补充 T 恤 B/B2/C/D 课程条目。

## 5. 三路独立实验产出

### A 路：D 融合课程（本报告主体）

- 隔离分支 `course-tshirt-d`；D 课程与回归契约见第 3、4 节；四版同机位八类截图已生成并提交到 `courses/tshirt-d/evidence/`。

### B 路：通用原语压力测试（已合入 D 引擎并列入默认门禁）

`tests/test_primitives_stress.py` 通过真实 Blender 导出 + 检查管线覆盖：

- 对象模式 / 编辑模式 `PIVOT CURSOR` 与 `PIVOT MEDIAN` 的 `S`/`R`；
- 非原点游标 `[2,3,4]` 下对象/编辑变换（新增可选顶层课程字段 `"cursor":[x,y,z]`，非法值报错）；
- `BEND` X/Y/Z 三轴、负角度 `BEND Z -180`、连续 `BEND Z 180 + BEND X 90 + MODAPPLY`、对象平移旋转后的 BEND；
- `MODAPPLY` 无修改器时显式报错 `MODAPPLY needs a modifier`，以及 `MODAPPLY` 后修改器栈为空。

过程中发现并修复：对象模式 `S/R` 原先忽略 `PIVOT CURSOR`（现统一传 `center_override=scene.cursor.location`，`R` 改用 `ops.transform.rotate(..., orient_type='GLOBAL')`）；`MODAPPLY` 静默空操作；无可测非原点游标（新增 `cursor` 字段）。最终输出 `primitive stress OK: object/edit pivot, non-origin cursor, 3 bend axes, negative angle, stacked bends, transformed bend, MODAPPLY guard`。测试已加入 `run_tests.py` 默认门禁。

### C 路：全课程复用审计（报告与工具已 cherry-pick 进入 D 分支）

`course-reuse-audit` 分支提交 `725570d` 已 cherry-pick 为 `a3c0fce`，包含 `docs/COURSE-REUSE-AUDIT.md`、`tools/course_reuse_audit.py`、`tools/audit_blend.py`：

- 审计快照为合并前 `origin/master`（`e2c13db`）的 7 门主课程：49 章 / 368 步；
- **拓扑契约覆盖率 0/49 章**，39/49 章无任何 `expect`；手工选点/比例编辑 14 步；主分支对 `PIVOT/BEND/MODAPPLY/DEL` 采用数为 0；
- 实测全部单物体最终 nonmanifold 0、self-intersections 0、loose 0；
- 6/7 课程存在设计性跨物体装配穿插，当前四字段 `topology` 无法区分允许装配与误穿透，报告建议新增装配契约；
- 最明确的重复是 desk/nightstand 抽屉模块（前 5 章相似度 0.600–1.000，24 个步骤命令逐字一致），建议共享“模块 + 契约”；
- 说明：该审计报告覆盖快照为 `e2c13db`，未包含之后主线新增的 `lamp`、`goblet_fill`（后续主线整理为 `goblet` FILL 正式版与 `goblet_cavity` 对照）、`goblet/variants` 及本轮 T 恤课程；这些新课程可作为后续审计增量。

## 6. 完整构建、成片与离线包验证

| 项目 | 命令/产物 | 实测结果 |
| --- | --- | --- |
| 完整构建 | `python studio.py build tshirt-d --blender <blender>` | 49 steps / 240 pause points / geometry OK；freeze-replay 0.11 s、blender-export 4.87 s、geometry-check 2.57 s、render 228.54 s、page 2.03 s |
| 成片规格 | `build/tshirt-d/output/tshirt-d/lesson.mp4` | H.264 + AAC，1440×810，30 fps，4363 帧，145.434 s，9,060,079 bytes；`ffmpeg -v error -xerror -i ... -f null -` 全量解码通过 |
| 跟练页 | `build/tshirt-d/output/tshirt-d/index.html` 等 | 49 步、240 暂停点；`lesson.meta.json` 第 13 步标题「压出 0.16 米椭圆纵深」、按键 `S → Y → 0.571 → 回车` |
| 真实浏览器与 HUD | `courses/tshirt-d/tools/verify_web.py` | 真实 MP4 `readyState=4`、时长 145.43 s、1440×810；`BEND` / `MODAPPLY` / `S Y` / `PIVOT` / 2×`VERT` / `PIVOT MEDIAN` / `FACE` / `DEL` / `MIRROR` / `SOLIDIFY` 11 个代表步骤 HUD 标题与按键逐项一致；所有卡片与 `#current` 横向溢出为 0，截图 `evidence/web_hud_d.png` 显示标题完整不截断 |
| 键盘/WebGL 契约 | `python tests/test_viewer_keyboard.py <built index.html> --chromium /usr/local/bin/chromium` | `Keyboard ownership and resident WebGL pose OK` |
| 离线打包 | `python studio.py pack tshirt-d --version V4` | `releases/tshirt-d-V4/tshirt-d-V4-offline.zip`（9,636,033 bytes，sha256 `e4d2b6f44bba9a1aea169013618f77ea75092becdcd8741c0d0e5ecea280808a`），内置 `decode-lesson.mp4` / `decode-silent.mp4` 通过 |
| 离线包解压复验 | 解压到干净目录后运行 | 8 个文件；解压 `lesson.mp4` `ffmpeg -xerror` 全量解码通过；解压 `index.html` 上 `verify_web.py` 与 `test_viewer_keyboard.py` 通过；解压 `replay.py` 在全新 Blender 5.2.5 重放 49 步、exit 0、无 `.incomplete` |
| 性能探针 | `python perf/perf_probe.py --json courses/tshirt-d/evidence/perf_probe.json` | exit 0，L0 全契约 0 violation，L1 8 个探针全部 ok（最终合并后复跑：P07 50688 行快照净渲染 5.9 ms；P08 `history.scan_steps` 斜率 0.557 与基线一致） |

构建/打包/浏览器原始记录见 `evidence/build_verify.txt`、`evidence/pack_verify.txt`、`evidence/web_ops_check.txt`、`evidence/viewer_keyboard_check.txt`。

## 7. 同机位四版截图证据

统一使用 `courses/tshirt-d/tools/render_compare.py`：同一 Workbench matcap、同一米色材质、同一分辨率 900×720、同一相机参数；B 基线取提交 `1d5b7b2` 的干净导出，B2 取 `course-tshirt-b2`、C 取 `course-tshirt-c`、D 取最终构建模型。

- `courses/tshirt-d/evidence/compare_B_B2_C_D_views.png`：4 行（B/B2/C/D）× 4 列（正面 / 侧面 / 背面 / 斜视）。
- `courses/tshirt-d/evidence/compare_B_B2_C_D_details.png`：4 行 × 4 列（领口 / 腋下 / 袖口 / 控制网格）。
- `courses/tshirt-d/evidence/web_hud_d.png`：真实构建页面的 1440×832 浏览器截图，显示真实 MP4 帧与第 13 步 HUD 完整标题。

## 8. 改动清单

- `courses/tshirt-d/tshirt-d.json`：正式 D 课程（49 步 6 章）。
- `courses/tshirt-d/tools/audit_blend.py`：D 拓扑/厚度/自交/跨对象重叠审计。
- `courses/tshirt-d/tools/render_compare.py`、`compose_compare.py`：四版同机位八类截图与拼图。
- `courses/tshirt-d/tools/verify_web.py`：真实构建页面 MP4/HUD/溢出检查与截图。
- `tests/test_tshirt_d.py`：D 静态预算 + Blender 导出/检查 + 拓扑审计 + 原生重放 Hausdorff 回归契约。
- `tests/test_primitives_stress.py`：PIVOT/BEND/MODAPPLY 压力测试矩阵。
- `engine/export.py`、`engine/scene.py`、`engine/mesh_ops.py`、`engine/film.py`、`engine/timeline.py`、`engine/check.py`：合并主线 `FILL`/`DELETE_FACE`、`modifiers`/`rays`/`stacks.json` 与 PIVOT/BEND/MODAPPLY/DEL/fabric/FACE near 能力；对象模式 pivot、`cursor` 字段、MODAPPLY guard。
- `docs/COURSE-REUSE-AUDIT.md`、`tools/course_reuse_audit.py`、`tools/audit_blend.py`：C 路审计报告与工具。
- `courses/catalog.json`：登记 tshirt-b / tshirt-b2 / tshirt-c / tshirt-d。
- `README.md`：补充命令说明（`FILL`/`DELETE_FACE`、`cursor`、`modifiers`/`rays`、pivot/bend 硬化）与正式版 D 小节。
- `run_tests.py`：把 `tests/test_primitives_stress.py`、`tests/test_tshirt_d.py` 加入默认门禁。
- `courses/tshirt-d/evidence/`：审计、指标、性能探针、测试/构建/打包/浏览器记录、对照拼图与截图。

## 9. 复现命令

```bash
cd /home/user/motion-studio-tshirt-d
# 1. D 契约与完整默认测试
/opt/python3.12/bin/python tests/test_tshirt_d.py --blender /home/user/blender-5.2.5-linux-x64/blender
/opt/python3.12/bin/python run_tests.py --keep-going --blender /home/user/blender-5.2.5-linux-x64/blender

# 2. D 完整构建（真实视频渲染）
/opt/python3.12/bin/python studio.py build tshirt-d --blender /home/user/blender-5.2.5-linux-x64/blender

# 3. 成片全量解码与独立审计
ffmpeg -v error -xerror -i build/tshirt-d/output/tshirt-d/lesson.mp4 -f null -
/home/user/blender-5.2.5-linux-x64/blender -b --factory-startup --python-exit-code 1 \
  --python courses/tshirt-d/tools/audit_blend.py -- \
  build/tshirt-d/output/tshirt-d/model.blend courses/tshirt-d/evidence/audit.json D

# 4. 离线打包并复验（示例新版本 V5，V4 已存在）
/opt/python3.12/bin/python studio.py pack tshirt-d --version V5
mkdir -p /tmp/tshirt-d-pack && unzip -q -o releases/tshirt-d-V5/tshirt-d-V5-offline.zip -d /tmp/tshirt-d-pack
ffmpeg -v error -xerror -i /tmp/tshirt-d-pack/lesson.mp4 -f null -
/opt/python3.12/bin/python courses/tshirt-d/tools/verify_web.py /tmp/tshirt-d-pack/index.html /tmp/tshirt-d-web --chromium /usr/local/bin/chromium
/opt/python3.12/bin/python tests/test_viewer_keyboard.py /tmp/tshirt-d-pack/index.html --chromium /usr/local/bin/chromium
rm -rf /tmp/tshirt-d-replay && /home/user/blender-5.2.5-linux-x64/blender -b -t 2 --factory-startup \
  --python-exit-code 1 --python /tmp/tshirt-d-pack/replay.py -- --output /tmp/tshirt-d-replay

# 5. 四版同机位截图（B 基线需先导出干净提交 1d5b7b2）
/home/user/blender-5.2.5-linux-x64/blender -b --factory-startup -t 2 \
  --python courses/tshirt-d/tools/render_compare.py -- <model.blend> /tmp/compare/<TAG>
/opt/python3.12/bin/python courses/tshirt-d/tools/compose_compare.py /tmp/compare courses/tshirt-d/evidence

# 6. 性能探针
/opt/python3.12/bin/python perf/perf_probe.py --json courses/tshirt-d/evidence/perf_probe.json
```

## 10. 方法选型判断逻辑（教学补充）

前文证明了“怎么做出这件 T 恤”，本节补“为什么选整体弯曲，以及什么时候不选”。内容不是一段说明文字，而是可对账的结构化来源：[`selection.json`](selection.json)（与课程 JSON 同目录，避免改动课程源与既有成片/离线包回执）。

- **判断顺序**：目标形态能否用少数全局参数从平面裁片整体得到 → 整体弯曲；必须逐列精确匹配实测数据 → 逐列搬点；边界本身是反复调参的设计曲线 → 曲线建模；形变主要由物理力决定 → 布料模拟（只作造型参考，不产出最终拓扑）。
- **方法对照**：整体弯曲（`tshirt-d`，推荐）、逐列搬点（`tshirt-b`，对照基线）、曲线建模与布料模拟（仓库内无对照课程，只写适用边界与失效信号，不列实测数字）。
- **数字不手抄**：步数、数值输入字符（命令里的数字字符数）、手动选点（`VERT` 步数 / 顶点目标数）由 `scripts/course_library.py` 的 `selection_stats` 从各课程 JSON 实时统计，在静态站课程页 `#method-selection` 渲染（`scripts/site_build.py`）；`selection.json` 进入站点构建回执 `site-manifest.json` 的 `inputs`。
- **门禁**：`tests/test_method_selection.py`（已加入 `run_tests.py` 单元门禁与 CI fast gate）校验：来源结构完整、推荐方法指向本课、每条“仓库对照课程”的论断锚定到真实命令（D 有 `BEND Z 180` + `PIVOT CURSOR`、第 2 章无 `VERT`；B 无 `BEND` 且 `VERT` 显著更多；C 同属弯曲方法）、B2/C/D 的 `evidence/metrics.json` 与课程源重算一致（B 的历史 57 步基线 `1d5b7b2` 不在比对范围）、课程页实际渲染出这些数字与可见课程链接、坏文件 fail closed。
- **边界面**：本次只改教学来源、静态站课程页与测试，未改动 `tshirt-d.json`、成片视频、跟练页与 V4 离线包回执；视频内不出现该段文字。

### 10.1 入口与手机端阅读（2026-12-22 第二轮）

- **课程目录入口**：`courses/index.html` 的「短袖 T 恤 D（正式版）」卡片新增 `.method-entry` 入口，链接到 `tshirt-d/index.html#method-selection`，并展示由课程源实时统计的对比句「整体弯曲 49 步 · 手动选点 2 步 6 点；逐列搬点 64 步 · 手动选点 9 步 44 点」。学习者入口不再看不到这轮改动。
- **详情页醒目入口**：课程页在操作量标签与摘要之间渲染 `.method-callout`（`方法选型：整体弯曲 vs 逐列搬点 →` + 同一对比句），锚点为稳定的 `#method-selection`，其他课程或文档可直接链接。
- **非互斥说明**：`selection.json` 新增 `combine`，在判断顺序下方说明四种方法是解决不同问题的工具、可组合使用，不是「低级 → 高级」的等级。
- **手机端读数**：改进前 390 px 下五列被压到 54–81 px/列、表高 2179 px（逐字换行）；改进后 ≤640 px 时对照表按 `data-label` 改为 4 张纵向堆叠卡片，页面与表格横向溢出均为 0（`selection-390.png`、`selection-420.png`；桌面 1280 px 仍为表格 `selection-1280.png`；目录卡片入口 `courses-index-card-390.png`）。
- **复现检查**：`python courses/tshirt-d/tools/verify_selection_reading.py --chromium /usr/local/bin/chromium --shots <dir>`，三档全部 PASS：`390/420 tshirt-d row=block overflow=0`、`1280 tshirt-d row=table-row overflow=0`、三档 `index cardHref=tshirt-d/index.html#method-selection`。
- **未改动**：`tshirt-d.json`、成片、跟练页与 V4 离线包回执保持不变；视频与跟练页仍未写入方法论文本。

## 11. 提交记录

- `77ee16a`：合并最新 `origin/master`（4a2448b）并解决 README/engine 冲突，保留 `DEL`+`FILL`+`DELETE_FACE`、`topology`+`modifiers`/`rays`、fabric/原语能力。
- `2709b5a`：带入 B 路原语硬化测试 `tests/test_primitives_stress.py`。
- `a3c0fce`：cherry-pick C 路全课程复用审计报告与工具。
- `5641c82`：把 `tests/test_primitives_stress.py`、`tests/test_tshirt_d.py` 纳入默认测试门禁。
- `aeea88f`：`courses/catalog.json` 登记四门 T 恤课程。
- 更早的 D 课程本体：`5368c2e`（`Add formal T-shirt D course and regression contract`）；B2 `3814d9f` / `23381aa`；C `1cce3bd` / `42c9b06`；contract `2e8c3eb`；B 基线 `1d5b7b2`；B 路 `9a85bdb`；C 路审计原提交 `725570d`。
- `bd1cf12`：合并 `origin/master`（091cd99，含 B 修订、goblet 重组与静态快照常驻 VBO），解决 engine/文档冲突并补回 B 路改动。
- `2f20b3f`：V2 最终文档与证据。
- `905cd7e`：合并 `origin/master`（3159891，tests/ 目录重组、cage 投影更新、B 修复），把新增测试迁入 `tests/` 并更新门禁路径。
- `b04709f`：合并 `origin/master`（1b0717f，viewer 选区解耦/静态场景共享、原生重放容差校准与意图变异门禁），保留 D 门禁；此后完成最终 build、pack V4 与全量验证。
- 本报告、README、工具与最终证据提交为本分支最终提交（合入 `origin/master` 后见远端提交历史）。
- 本报告、README、工具与最终证据提交为本分支最终提交（合入 `origin/master` 后见远端提交历史）。

## 12. 未解决风险

1. **D 与 B2 存在 0.25 mm 级表面差**：来自按预算将数值字面量裁剪到 3–4 位小数（`0.4398`、`0.571`），拓扑、开口、厚度与轮廓一致；如课程未来要求与 B2 位级一致，可恢复 6 位小数但数值字符会超出 140 预算。
2. **工程验证边界**：BEND/PIVOT/MODAPPLY 压力测试与 D 回放均通过 Blender 后台 API/全新进程验证，不等于人工 GUI 逐键操作录屏；真实课程拍屏验收仍建议抽查 `. → 3D 游标`、修改器面板与 `Ctrl+A → 应用修改器` 的界面文案。
3. **壁厚分布尾部**：中位数 2.87 mm、p90 2.97 mm，但腋下/接缝处少量射线达 min 0.31 mm / max 58 mm；这是粗控制网格与 3 mm 实体化在转角处的局部折叠/交叠，单物体非流形与自相交仍为 0。
4. **C 路审计快照范围**：审计基于 `e2c13db` 的 7 门主课程，未覆盖随后合入的 `lamp`、`goblet_fill`、`goblet/variants` 及 T 恤课程；增量补契约时可复用同一工具重跑。
5. **装配契约缺失**：6/7 门旧课程存在跨物体设计性穿插，当前 `topology` 只校验单物体；建议后续单独设计允许重叠白名单/间隙契约，而不是把装配关系硬塞进单物体字段。
6. **离线包与发布**：`releases/tshirt-d-V4/` 为本地离线构建产物（未入 Git）；对外分发与发布仍需单独授权，`--share`、`--full` 等 opt-in 测试未包含在默认套件中。

## 13. 专家判断卡、负样本普查与通用探头（专家层 · 第二轮）

课程步骤覆盖操作层、`selection.json` 覆盖方法选型（理解/设计层）；本节补专家层：**动手前先判断什么、看什么信号才继续、失败时怎么诊断与修复**，并建立“第二层质量保障”——不只验证模型满足预设指标，还用真实负样本验证**检测指标本身是否足够**。

### 13.1 第一轮（`d4e7240`）与第二轮的关系

第一轮只做了 2 张卡（第 4、5 章）和 1 个边界环探头（单轴跨度）。第二轮按评审意见做三件事：

1. **先把剩余高风险章节普查一遍**：对第 1/2/3/4/5/6 章各造候选错误，在真实 Blender 上跑完整导出 + 章节契约；**只有“现有门禁全部放行、专家一眼能看出错”的候选才值得写卡**。不为覆盖率写卡。
2. **把已验证的探头抽象成通用工具** `scripts/loop_probe.py`：判断卡不再内嵌探头参数，而是顶层 `probes` 表 + 卡片用 `probe` 引用（同一探头可服务多张卡）。
3. **用真实负样本给每个新指标举证**：开口签名、焊缝顶点带、收腰比、壳厚度，每一项都先有实测变异证明旧契约会放行、新探头能拦住。

### 13.2 普查结论：哪些章节有盲区，哪些没有

普查命令：`python3 scripts/judgment_gate.py --course tshirt-d --survey --blender <blender> --json courses/tshirt-d/evidence/negative_survey.json`（约 46 秒，8 个候选）。

| 候选（第 1/2 章） | 改了什么 | 结果 | 实测拦截信息 |
| --- | --- | --- | --- |
| `ch1-short-plane` | 起始平面 `S X 0.4398 → 0.30` | 契约拦住 | `Chapter 1 衣身 size [0.6, 0.0, 0.68] != [0.8796, 0.001, 0.68]` |
| `ch1-fewer-arc-cuts` | `CUT 5 → CUT 3` | 步骤断言拦住 | `Step 18 LOOP expected a ring of 6 edges, got 4` |
| `ch1-fewer-row-cuts` | `CUT 4 → CUT 2` | 步骤断言拦住 | `Step 22 LOOP expected a ring of 6 edges, got 3` |
| `ch1-misaligned-edge` | 左边缘 `G X 0.4398 → 0.30` | 契约拦住 | `Chapter 1 衣身 center [0.3, 0.0, 0.34] != [0.4398, 0, 0.34]` |
| `ch2-wrong-depth` | 椭圆纵深 `S Y 0.571 → 0.75` | 契约拦住 | `Chapter 2 衣身 size [0.28, 0.42, 0.68] != [0.28, 0.32, 0.68]` |
| `ch2-off-center` | 对中 `G Y -0.16 → -0.08` | 契约拦住 | `Chapter 2 衣身 center [0.14, 0.0799, 0.34] != [0.14, 0, 0.34]` |
| `ch2-bend-150` | `BEND Z 180 → BEND Z 150` | 契约拦住 | `Chapter 2 衣身 size [0.3309, 0.358, 0.68] != [0.28, 0.32, 0.68]` |
| `ch2-no-bend-apply` | 删 `MODAPPLY` | 导出失败 | `ValueError: No face matches normal filter`（后续选面直接找不到目标） |

**8/8 非存活（7 契约拦截 + 1 导出失败），0 个存活**。结论：第 1、2 章风险已经被尺寸/中心/步骤断言覆盖，不写判断卡；普查脚本与结果固化为证据，将来若这些章节契约放宽，`--survey` 可复跑发现回归。

第 3/4/5/6 章的候选普查共 30+ 个，确认 6 类旧契约盲区，全部转成卡片 `failures`（见 13.4）：

| 盲区 | 典型变异 | 旧契约为何放行 | 新探头抓它的信号 |
| --- | --- | --- | --- |
| 领口宽窄 / 平领 | `S XY 0.36→0.45`、删 `G Z -0.065` | 包围盒、边界数、Euler 全不变 | 领口 48 边环跨度 `0.241×0.129×0.065`、Z 向高差 `0.020`（应为 `0.065`） |
| 下摆收窄 / 不收腰 | `S XY 0.98→0.85`、`S XY 0.93→1.0` | 同上 | 下摆环 `0.455×0.260`；腰部最窄截面 ÷ 下摆宽 `1.014`（应为 `0.968`） |
| 肩线不抬 / 袖筒不收窄 | 删 `G Z 0.035`、删 `S Z 0.70` | 同上 | 袖口 24 边环 Z `0.091`（应 `0.115`）/ `0.164` |
| 中线不焊 / 缺镜像 | `MIRROR 0.001→MIRROR`、删 `MIRROR 0.001` | 尺寸层能拦，但假若尺寸碰巧不变就漏 | 连通分量 `2`、中线带内顶点 `88`（应 `45–55`）、多出 96 边环 |
| 壳厚 1 mm / 8 mm | `SOLIDIFY 0.003→0.001 / 0.008` | 尺寸只差 0.001–0.004 m，远小于 0.02 容差；边界 0、Euler -4 全不变 | 中位厚度 `0.0010` / `0.0080` 米（应 `0.003 ± 0.0008`） |

### 13.3 通用探头 `scripts/loop_probe.py`

纯标准库，输入是 `engine/export.py` 写出的 `wire.json` + `mesh.json` 快照；探头在 `judgment.json` 顶层 `probes` 里声明式定义，`evaluate_probe(wire, snaps, lesson, probe)` 独立执行每项检查并逐项报告：

| 探头键 | 量什么 | 实现要点 |
| --- | --- | --- |
| `loops` | 边界环签名：边数、X/Y/Z 三向跨度、可选中心、期望个数 | 三角形边使用次数 = 1 即边界边；边界顶点度不为 2（捏合/开放分叉）直接报错；按签名顺序贪心认领环，**未认领的环报 `unexplained boundary loops`** |
| `components` | 三角形连通分量数 | 并查集；未焊接镜像 = 2 |
| `seam` | 中线带内顶点数（`axis` + `band`，可选 `min/max`） | 焊接后中线只有一层顶点（实测 50），未焊 88，缺镜像 44 |
| `waist` | 收腰比 = 高度带内最窄切片宽 ÷ 下摆宽 | 沿 `across` 轴 0.02 米分箱、只算 ≥20 顶点的切片；实测对照 0.9681、不收腰 1.0139 |
| `thickness` | 壳厚度 = 参考章求值面每顶点到最终壳最近顶点距离 × 2 的中位数 | 0.02 米网格邻域搜索；实体化偏移 0 时理论值精确等于厚度；实测对照 0.0030、变异 0.0010/0.0080（1734 采样） |

`judgment.json` v2 用两个共享探头覆盖 4 张卡：

- `openings-after-weld`（第 5 章快照，48 步后）：`components 1`、`seam X ±0.004 → 45–55`、下摆 48 边 ×1 `0.5243×0.2994×0.0 ±0.02`、领口 48 边 ×1 `0.1926×0.1034×0.065 ±0.015`、袖口 24 边 ×2 `0.029×0.1182×0.1149 ±0.015`、`waist ratio 0.9681 ±0.015`。被第 3、4、5 章三张卡引用。
- `shell-thickness`（第 6 章快照，参考第 5 章）：`thickness median 0.003 ±0.0008`。被第 6 章卡引用。

### 13.4 判断卡覆盖：4/6 章（66.7%），12 个负样本 12/12 检出

`courses/tshirt-d/judgment.json`（schema 1，v2 结构：`probes` + `cards`）现有 4 张卡：

- `collar-hem-waist`（第 3 章）：领围收 0.36、前领下移 0.065/0.030、下摆 0.98、腰线 0.93、肩线抬高 0.035；5 个失效：`tshirt-wide-collar`、`tshirt-flat-collar`、`tshirt-narrow-hem`、`tshirt-no-waist`、`tshirt-no-shoulder-lift`。
- `shoulder-sleeve`（第 4 章）：3 个失效：`tshirt-cuff-closed`、`tshirt-half-sleeve`、`tshirt-no-sleeve-taper`。
- `mirror-weld`（第 5 章）：2 个失效：`tshirt-mirror-unwelded`、`tshirt-mirror-missing`。
- `shell-thickness`（第 6 章）：2 个失效：`tshirt-thin-shell`、`tshirt-thick-shell`。

真实 Blender 门禁：`python3 scripts/judgment_gate.py --course tshirt-d --blender <blender> --json courses/tshirt-d/evidence/judgment_gate.json`（约 78 秒）。对照课通过、2 个探头 2/2；12 个变异全部拦住（契约 3 + 仅探头 9），且 12/12 都触发探头失败（契约与探头双层独立报警）：

| 变异 | 改了什么 | 由谁拦住（`caught_by`） | 实测输出 |
| --- | --- | --- | --- |
| `tshirt-wide-collar` | `S XY 0.36 → 0.45` | 探头 | 领口环 0 个匹配（同为 48 边的是 `0.241×0.129×0.065`） |
| `tshirt-flat-collar` | 删 `G Z -0.065` | 探头 | 领口环 0 个匹配（同为 48 边的是 `0.193×0.103×0.020`） |
| `tshirt-narrow-hem` | `S XY 0.98 → 0.85` | 探头 | 下摆环 0 个匹配（同为 48 边的是 `0.455×0.260×0.000`） |
| `tshirt-no-waist` | `S XY 0.93 → 1.0` | 探头 | `waist ratio 1.0139 (expected 0.9681 +/- 0.015)` |
| `tshirt-no-shoulder-lift` | 删 `G Z 0.035` | 探头 | 袖口 24 边环 0 个匹配（Z 向 0.091） |
| `tshirt-cuff-closed` | 删 `DEL` | 契约（探头同时失败） | `Chapter 4 衣身 topology.boundaries 1 != expected 2` |
| `tshirt-half-sleeve` | 肩侧 `FACE` 只留 1 个 `near` | 探头 | 袖口 24 边环 0 个；`unexplained boundary loops: [16, 16]` |
| `tshirt-no-sleeve-taper` | 删 `S Z 0.70` | 探头 | 袖口 24 边环 0 个匹配（Z 向 0.164） |
| `tshirt-mirror-unwelded` | `MIRROR 0.001 → MIRROR` | 契约（探头同时失败） | `Chapter 5 衣身 size [0.881, 0.316, 0.696] != [0.882, 0.296, 0.694]`；探头另报分量 2、带内 88 |
| `tshirt-mirror-missing` | 删 `MIRROR 0.001` | 契约（探头同时失败） | `Chapter 5 衣身 size [0.4405, 0.316, 0.696] != ...` |
| `tshirt-thin-shell` | `SOLIDIFY 0.003 → 0.001` | 探头 | `median thickness 0.0010 m (expected 0.003 +/- 0.0008, samples 1734)` |
| `tshirt-thick-shell` | `SOLIDIFY 0.003 → 0.008` | 探头 | `median thickness 0.0080 m (expected 0.003 +/- 0.0008, samples 1734)` |

- **覆盖率**：4/6 章 = 66.7%；12 个声明变异、12 个有效、12 个检出，检出率 100%，存活 0，导出失败 0，注册表与卡内失效双向一致。
- **第二次发现（新增盲区）**：第 6 章实体化厚度 1 mm / 8 mm 通过全部 6 章旧契约——尺寸差只在 0.001–0.004 米级、边界 0、非流形 0、Euler -4 都不变。新增厚度探头直接量第 5 章求值面到最终壳的中位距离 × 2，变异中位数精确等于被改的厚度（0.0010 / 0.0080），对照 0.0030。
- **第 3 章同理**：领口过宽、平领、下摆收窄、不收腰、肩线不抬 5 个变异全部通过旧契约；共享的 `openings-after-weld` 探头一次覆盖第 3/4/5 章（分别在镜像后第 5 章快照读下摆/领口/袖口/收腰）。

### 13.5 门禁与复现

```bash
# 卡片负样本门禁（约 78 s；重写 evidence/judgment_gate.json）
python3 scripts/judgment_gate.py --course tshirt-d --blender /path/to/blender \
  --json courses/tshirt-d/evidence/judgment_gate.json
# 无卡章节普查（约 46 s；重写 evidence/negative_survey.json）
python3 scripts/judgment_gate.py --course tshirt-d --survey --blender /path/to/blender \
  --json courses/tshirt-d/evidence/negative_survey.json
# 单元门禁（不依赖 Blender）
python3 -m unittest tests.test_loop_probe tests.test_judgment_cards -v
python3 run_tests.py --fast
```

- `tests/test_loop_probe.py`（新增，已进 `run_tests.py` 单元门禁与 CI fast gate）：合成网格覆盖 5 类探头数学（含 `measure_thickness` 0.001/0.003/0.008、`waist_ratio` 0.80、`seam_count` 闭区间、`connected_components`、环签名匹配/中心/计数/重复认领/未解释环/捏合边界）与判定器契约（无检查项永远不 ok、缺失对象、按章读快照、失败信息只列失败项）。
- `tests/test_judgment_cards.py`（改写适配 v2）：加载器 fail-closed（卡 + `probes` 交叉引用、未引用探头、各类非法字段）、卡锚定真实章节标题、探头章序不早于依赖它的卡、12 个卡变异 + 8 个普查候选与注册表对账且每个变异只改它那一个章节、已记录 `judgment_gate.json` 与卡/探头阈值不漂移（含契约 3 / 仅探头 9 / 探头 12 的精确分层）、`negative_survey.json` 无存活、课程页在方法选型与章节之间渲染探头阈值、坏文件停建。
- **边界面**：未改 `tshirt-d.json`、`engine/check.py`、成片视频与离线包；`scripts/loop_probe.py` 是 `scripts/` 下新增的纯标准库工具，只读导出快照。

### 13.6 遗留与风险

1. **未覆盖的评审建议**：评审提到的组合签名 `S=(E,ΔX,ΔY,ΔZ,C,N,P)` 中 `N`（法线方向特征）尚未实现——目前开口环用三向跨度 + 中心 + 计数，已能区分上述变异，但没有独立量“袖口朝向/袖筒扭曲”；`waist` 目前是单切片最小宽度，未处理扭曲。
2. **组合变异尚未入库**：半幅袖 + 错误垂坠、袖口封闭 + 镜像、中线不焊 + 非对称、正确尺寸 + 错误连通这几类“两个错误互相掩盖”的变异没有做为独立变异注册；当前 12 个变异都是单点变异。探头按 `and` 全部满足才通过，理论上组合错误也会被至少一项抓，但尚未实测举证。
3. **覆盖仍非 100%**：第 1、2 章按普查结论不写卡（8/8 被旧契约/导出拦住）；这是“按风险写卡”的结果，不是遗漏。若未来 `tshirt-d.json` 放宽第 1/2 章契约，应重跑 `--survey` 复查。
4. **判断卡正文仍人工撰写**：数字来自真实课程步骤与本次实测；尚无“AI 生成判断卡 → 负样本门禁判卷”的自动链路（评审也建议暂不自动通过）。
5. **消费端未接**：静态课程页已渲染新探头描述；AI 课程生成、自动验收尚无消费判断卡的代码。
