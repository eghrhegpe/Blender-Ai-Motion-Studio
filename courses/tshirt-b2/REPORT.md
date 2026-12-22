# T 恤方案 B2：造型优化对照报告

> **状态：已由正式版 D 取代（`courses/tshirt-d`，C 的方法 + B2 的造型）。** 本报告保留为造型基准的实验记录，课程源仍在仓库但不进学员课程库（`catalog.json` 中 `hidden: true`）。正式课见 [courses/tshirt-d/REPORT.md](../tshirt-d/REPORT.md)。

> 独立分支 `course-tshirt-b2`，基于 `course-tshirt-contract`（含通用 `topology` 验收契约与最新 `origin/master` 7d5ec5d 引擎优化）。基线 B 保留在 `course-tshirt-b`；A 仅作结构错误对照，不再优化。C 在独立分支 `course-tshirt-c` 验证方法优化。

## 1. 结论

B2 在**不推翻连续分支拓扑**的前提下，把 B 的“高领、水平袖、硬高光”改成更接近棉质短袖的造型：前低后高圆领、集成领边、肩线上抬、袖子下垂、下摆放宽、3 mm 壁厚与通用 `fabric` 低高光材质。结构验收契约全部保留并补全：

- 实体化前：1 个连通分量、4 个边界环（领口 48 边、下摆 48 边、左右袖口各 24 边）、Euler −2、非流形 0、自相交 0。
- 实体化后：1 个连续闭合壳、0 边界环、Euler −4、非流形 0、自相交 0；厚度中位数 **2.87 mm**（p90 2.97 mm），在目标 2.5–3 mm 区间。
- 第 3、4 章**不再要求 Y 轴对称**；第 5、6 章只保留 X 轴对称，匹配真实前低后高圆领。目标 ≤65 步达成（64 步）。

## 2. B / B2 / C 统一对照

| 指标 | B 基线 | B2 造型 | C 方法 |
| --- | --- | --- | --- |
| 步数（章节分布） | 57（10/19/15/8/4/1） | **64**（10/19/19/11/4/1） | **42**（10/7/12/8/4/1） |
| 跟练暂停点 | 334 | 382 | 188 |
| 手动 VERT 选择（步 / 顶点目标） | 7 / 42 | 9 / 48 | **0 / 0** |
| 数值字面量（token / 字符） | 38 / 204 | 44 / 231 | 24 / **106** |
| 控制网格规模 | 42v / 71e / 30f | 42v / 71e / 30f | 42v / 71e / 30f |
| 实体化前求值网格 | 1542v / 3016e / 1472f | 1734v / 3400e / 1664f | 1542v / 3016e / 1472f |
| 实体化前拓扑 | 1 分量 / 4 环 / Euler −2 | 1 分量 / 4 环 / Euler −2 | 1 分量 / 4 环 / Euler −2 |
| 最终求值网格 | 3084v / 6176e / 3088f | 3468v / 6944e / 3472f | 3084v / 6176e / 3088f |
| 最终拓扑 | 1 分量 / 0 环 / Euler −4 | 1 分量 / 0 环 / Euler −4 | 1 分量 / 0 环 / Euler −4 |
| 非流形边 / 自相交 | 0 / 0 | 0 / 0 | 0 / 0 |
| 体积 (m³) | 0.003827 | 0.002986 | 0.003827 |
| 包围盒 (m) | 0.8914×0.3001×0.6816 | 0.8816×0.3052×0.6964 | 0.8913×0.3001×0.6816 |
| 壁厚中位数 / p90 | 3.86 / 3.98 mm | 2.87 / 2.97 mm | 3.86 / 3.98 mm |
| 材质 | 默认 satin（高光偏塑料） | **通用 `fabric` 低高光** | 默认 satin |
| preview export / check / frames | 4.85 / 2.76 / 10.52 s | 5.06 / 2.68 / 11.03 s | 3.40 / 2.49 / 8.24 s |

> 数值字面量口径：课程 `cmd` 中所有数字 token 的字符总数（含负号与小数点）。C 相比 B：步数 −15（−26.3%）、暂停点 −146（−43.7%）、数值字符 −98（−48.0%）、手动顶点选择 42→0；最终几何与 B 的 native replay 最大差 0.0。

## 3. B2 具体改动

### 课程与参数

- 第二章保留 B 的 7 列 × 6 排半身控制网格与 19 步逐列弯曲（方法优化留给 C），每排加 `topology` 断言。
- 第三章：下摆 `S XY 0.98 / G X -0.0028`、腰线 `0.93 / -0.0098`、肩线 `0.96 / -0.0056 / G Z +0.035`、领围 `0.36 / -0.0896` → `E Z 0.016` 挤出集成领边 → `S Y 0.94` 前后内收；随后分两次 `VERT` 前领中央 4 点下降 0.065 m、两侧 2 点下降 0.030 m，形成前低后高圆领。
- 袖子：肩侧两块面沿 X 分段挤出并累计下垂约 0.063 m（约 20°），末端 `S YZ 0.96` 后 `DEL` 留袖口；袖口中心 z 从 B 的 0.458 降到 0.4305，开口高度从 0.1097 增到 0.1149。
- 最后 `MIRROR 0.001` 镜像焊接 → `SUB 2` → `SMOOTH` → `SOLIDIFY 0.003`。领口环 48 边且 z 范围 0.065 m（B 为平面 z 范围 0）；下摆宽 0.5243（B 0.4976，放宽约 5.4%）。
- 通用材质：`engine/gpu.py` 增加 `uniform float fabric`，把高光系数从 0.34 降到 0.055、指数 34→7、fresnel 0.13→0.022；`render(..., fabric=False)` 可选参数，`film.py`/`cut.py` 对顶层 `material == "fabric"` 传入；默认 satin/glaze 图像路径不变。README 已补充 `fabric` 与 B2 课程说明。

### 几何与多端验证

- `preview`：64 steps / 382 pause points / geometry OK。
- `audit_blend.py`（`evidence/audit.json`）：见上表；壁厚 449 条射线，中位数 2.87 mm，p90 2.97 mm，2–6 mm 占 77.1%。
- 原生跟练：`native_replay.py` → 全新 Blender 重放，3468 顶点，bbox 与 preview 完全一致；因修改器求值顶点顺序不同，Hausdorff 最大 1.2e-7 m、平均 2.5e-9 m（几何等价）。详见 `evidence/native_replay_check.txt`。
- 网页回放：`engine/page.py` 生成 64 步 `index.html` / `lesson.ir.json` / `lesson.meta.json`，每步 keys 分割数、hints、cue 行索引一致；Chromium `test_viewer_keyboard.py` 通过；新操作 FACE → DEL → MIRROR 逐步核对 HUD 标题与按键（见 `evidence/web_ops_check.txt`、`viewer_keyboard_check.txt`）。注：本轮按约束未跑完整 build 视频，浏览器测试用 30 fps 黑色占位 `lesson.mp4` 满足 readyState，真实 MP4 解码未验证。
- 默认测试套件：`python run_tests.py --keep-going` 全部 PASS（9 项，退出码 0；见 `evidence/tests_default.txt`）；未运行 opt-in `--browser/--full/--share/--research`。
- 性能：`perf_probe.py` L0 全契约通过（2.27 s，0 violation）；L1 八个探针全部 ok。L0 操作计数中 `history.scan_steps` 斜率 0.557 与 C 相同；`fabric` uniform 不引入额外扫描/重复计算/快照解析。

## 4. 复现与提交

```bash
cd /home/user/motion-studio-tshirt-b2
python studio.py preview tshirt-b2 --blender /home/user/blender-5.2.5-linux-x64/blender
python perf_probe.py --json /tmp/perf_b2.json
blender -b --factory-startup --python courses/tshirt-b2/tools/audit_blend.py -- \
  build/tshirt-b2/preview/output/tshirt-b2/model.blend /tmp/b2_audit.json B2
blender -b --factory-startup --python courses/tshirt-b2/tools/render_evidence.py -- \
  build/tshirt-b2/preview/output/tshirt-b2/model.blend /tmp/b2_frames B
```

- 功能提交：`e1426ef`（B2 课程 + 通用 fabric 材质）
- 合并最新 `origin/master` 与拓扑契约：`d04642a`
- 证据：`courses/tshirt-b2/evidence/`（`front/back/side/armpit/interior/wire_cage.png`、`compare_B_B2_C_views.png`、`compare_B_B2_C_material.png`、`audit.json`、`metrics.json`、`perf_probe.json`、`web_ops_check.txt`、`native_replay_check.txt`）。

## 5. 剩余风险

1. **B2 与 C 尚未合并**：B2 保留 B 的 19 步逐列弯曲，C 保留 B 的旧造型；最终正式课程若选“C 方法 + B2 造型”，需要把 B2 的造型步骤移植到 C 的 `BEND + PIVOT` 路线并重新跑全套验收。
2. **造型仍受粗控制网格限制**：7 列 × 6 排使肩线仍略斜、侧面袖窿偏方；已按用户要求停止继续造型迭代，没有加袖口卷边/胸袋/褶皱。
3. **交互式 Blender 按键未逐键录屏验证**：本轮原生回放通过 Blender 后台 API 完成，不等于 GUI 快捷键人工跟做；UI 键帽文案（`. → 3D 游标`、`扳手 → 添加修改器 → 简易变形`、`Ctrl+A → 应用修改器`）仍需教学验收。
4. **完整成片未跑**：只跑 preview、代表帧、审稿与浏览器 HUD 验证；正式 `build` 的 MP4 解码、打包与离线 ZIP 尚未验证。
5. **默认测试套件范围**：默认 `run_tests.py` 9 项全部 PASS；未运行 opt-in `--browser`、`--full`、`--share`、`--research`，完整成片与离线打包仍未验证。