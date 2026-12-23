# 角色脚本能不能在别的云端复用：实测清单

[项目首页](../README.md) · [文档索引](INDEX.md) · [证据分区索引](index.d/evidence.md) · [R10 膝部基线](BODY-R10-KNEE-BASELINE.md) · [资产盘点](CHARACTER-ASSET-INVENTORY.md) · [R9 角色](R9-CHARACTERS.md)

> **状态：实测记录（2026-12-23）**。问题："其他云端能不能直接用这些脚本生成角色？" 答案分两半：**测量/验收脚本可以，只要有 Blender 和资产；生成角色的脚本可以，但必须自带模板且模板结构固定。** 下面是模拟环境的实测，不是估计。

## 0. 结论表

| 入口 | 依赖 | 新云端实测 | 判定 |
| --- | --- | --- | --- |
| `tools/character_asset_inventory.py` | 仅 Python 标准库 | 在纯克隆上扫出 9 个 `.blend`、**0 个 VRM/GLB、0 个带头资产** | ✅ 直接可用 |
| `workbench/body-gt/r_knee_baseline.py` | Blender 5.x + 角色 `.blend` | 资产改名换路径后，五档读数与仓库内**逐位相同** | ✅ 可用（自带资产） |
| `workbench/r-experiments/probe_character_r9.py` | Blender + 模板 `.blend`（+ VRM 插件用于导出 VRM） | 72.8 s 生成 3 个角色；GLB 57 键、三个表情回读通过；`--factory-startup` 下 **不出 VRM**；**换 unified 模板也跑通**（151.1 s 含渲染，数字与 round4 逐项相同） | ✅ 可用（需自带模板） |
| `workbench/r-experiments/probe_face_*.py`、`run_mpfb_mvp.py` | 额外插件（MPFB 在 `user_default` 扩展目录） | 未在模拟环境验证 | ⚠️ 插件依赖 |

## 1. 怎么模拟"另一台云端"

```bash
git archive HEAD | tar -x -C /tmp/cloud-sim        # 只给版本控制里真实存在的东西
cp /somewhere/jk-girl-unified.blend /tmp/cloud-assets/character.blend   # 改名 + 换路径
```

结果：克隆 **118 MB**，`workbench/body-gt/` 下 9 个 `.blend`（全是课程/道具），**没有任何角色或头部模型**——这就是"另一个云端说没有"的物理原因，不是它偷懒。

## 2. 膝部测量：换路径、换文件名，数字不变

```bash
cd /tmp/cloud-sim
blender -b /tmp/cloud-assets/character.blend \
  --python workbench/body-gt/r_knee_baseline.py -- --out out/r10 --only-metrics
```

| 屈膝 | s2_min | s2_p05 | s1_max | <0.3 占比 | 膝带自交 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0° | 1.000 | 1.000 | 1.000 | 0 | 0 |
| 30° | 0.391 | 0.578 | 1.323 | 0 | 0 |
| 60° | 0.028 | 0.335 | 1.577 | 0.039 | 0 |
| 90° | 0.163 | 0.413 | 1.734 | 0.022 | 36 |
| 120° | 0.186 | 0.422 | 1.782 | 0.022 | 30 |

与 [R10](BODY-R10-KNEE-BASELINE.md) 的记录一致到小数点后三位。脚本里没有绝对路径：资产由 Blender 命令行给，输出目录由 `--out` 给，`tri_intersect` 从脚本同级目录导入。

## 3. 生成角色：能跑，但有两个硬条件

```bash
blender -b --factory-startup --python workbench/r-experiments/probe_character_r9.py -- \
  --vrm /tmp/cloud-assets/template.blend \
  --workdir out/r9 --evidence-dir out/r9/evidence --out out/r9/r9.json
```

实测 **72.8 s**，三个角色各自：

| 角色 | 形态键 | 身份误差 | 颌宽 | GLB 回读 | VRM |
| --- | ---: | ---: | ---: | --- | --- |
| SweetOval | 57 | 0.000179 mm | 111.31 mm | ✅ 57 键 + Joy/Surprised/Blink | ❌ `vrm.ok=false` |
| CoolSharp | 57 | 0.000179 mm | 100.75 mm | ✅ | ❌ |
| GenkiRound | 57 | 0.000179 mm | 128.82 mm | ✅ | ❌ |

数字与 R9 原始记录完全相同（`docs/media/evidence/r9-characters/r9-characters.json`），说明这条管线是确定性的、可迁移的。

**两个硬条件：**

1. **必须自带模板**（已缓解，2026-12-23）。模板（`jk-girl-cc0.blend`，18 MB）不在版本控制里，这条无法靠代码解决。但"只认 `Face`/`Hair001`/`Body`/`Armature` 四个名字"的限制已经去掉：新增 `workbench/r-experiments/rig_semantics.py` 按结构解析槽位，`jk-girl-unified.blend`（头发叫 `Hair`，另有 `Hair_Strand_L`、`Bow_Asym`、`Boot_L/R`）现已跑通，三个角色与 round4 逐项相同（颌宽 111.31/100.75/128.82、头发顶点 6762/10028/8679、57 键、身份误差 0.000179 mm）。换模板时另有两个坑：模板若停在姿态里，身份误差会假性读成 98.51 mm（清姿态后归零）；面部若挂 Geometry Nodes 描边，测量前要屏蔽非 ARMATURE 修改器。
2. **VRM 需要插件，`--factory-startup` 下没有**。实测里 GLB 正常、`.vrm` 一个都没产出，脚本如实写 `vrm.ok=false` 而不是假装成功。要去 VRM，得用普通 `blender -b`（本机装了 `io_scene_vrm` 4.10.7）。

## 4. 要在新云端真正"生成一个可用角色"，需要准备

| 项 | 说明 |
| --- | --- |
| Blender 5.2.5 LTS | 脚本用 slotted Action API（4+），更老的版本不行 |
| 角色模板 `.blend` | 带 `Face`/`Body`/`Hair001`/`Armature`，57 个面部键；这是许可与体积原因不入库的资产 |
| VRM 插件 4.10.7 | 只有导出/回读 VRM 时需要；不要加 `--factory-startup` |
| 磁盘 | 每个角色 ≈18 MB blend + 13 MB glb + 20 MB vrm；3 个角色约 150 MB |
| 内存 | 本轮 4,648 v 角色峰值很低；Anny 那侧（13,718 v + 面罩）在 8 GB 机器上需避免并发 4 个几何检查 |

## 4.5 换模板实测（2026-12-23）

```bash
blender -b <template.blend> -t 2 --python-exit-code 1 -P workbench/r-experiments/probe_character_r9.py -- \
  --vrm <template.blend> --workdir out --evidence-dir ev --out r9.json [--only SweetOval] [--skip-evidence]
```

| 角色 | 颌宽 round4 / unified | 头发顶点 | 形态键 | 身份误差 | VRM |
| --- | --- | --- | --- | --- | --- |
| SweetOval | 111.31 / 111.31 | 6762 / 6762 | 57 / 57 | 0.000179 mm | 19 材质 |
| CoolSharp | 100.75 / 100.75 | 10028 / 10028 | 57 / 57 | 0.000179 mm | ok |
| GenkiRound | 128.82 / 128.82 | 8679 / 8679 | 57 / 57 | 0.000179 mm | ok |

`--only` / `--skip-evidence` 是这次新加的两个开关：前者只跑指定角色，后者跳过渲染/拼图/表演片段，用来做快速可移植性验证（单角色 13 s）。

## 4.6 三个面部脚本也接上了解析（2026-12-23）

`probe_face_shaping.py` / `probe_face_sliders.py` / `probe_face_characters.py` 原来都直接 `bpy.data.objects["Face"]`。现在统一走 `rig_semantics.resolve_bpy()`，并且先调 `neutralise_pose()`（清残留姿态）+ `mute_deformers()`（屏蔽 MToon 描边几何节点）再做测量——这两步是换模板能跑通的前提，不是可选项。

unified 模板实跑，结果与 round4 原记录**逐项相同**：

| 检查 | round4 | unified |
| --- | --- | --- |
| 面部形态键 57 → 68（新增 11 个滑块），原键全部保留 | ✅ | ✅ |
| 皮肤独占顶点 / 眼 / 眉 / 嘴顶点数 | 780 / 778 / 110 / 386 | 780 / 778 / 110 / 386 |
| 材质、贴图、拓扑未变 | ✅ | ✅ |
| 三个角色的面部指标（面/眼/眉 + 位移量） | 基线 | **0 项数值差异** |
| 中性求值误差 `neutral_evaluated_max_diff_mm` | — | 0.000119 mm |

证据：`docs/media/evidence/face-sliders/face-sliders-unified-template.json`、`docs/media/evidence/face-characters/face-characters-unified-template.json`；守护测试 `tests/test_rig_semantics.py::CrossTemplateEquivalenceTest`（纯 Python，逐个数值比对两份记录）。

## 5. 边界（别过度承诺）

- 这些脚本**不是**"一条命令从零造角色"：它们做的是"在已有模板上做受控编辑 + 量化验收"。没有模板就什么也生成不了，这是许可与资产策略问题，不是脚本问题。
- 膝部测量脚本只测**左膝膝带 230 个三角**，不含服装、脸、头发；换资产拓扑后绝对值不可比。
- `probe_face_shaping.py` 依赖 MPFB 扩展装在本机 `user_default`，新云端要另装，未验证。
- 确定性只对**同一 Blender 版本 + 同一模板**成立；跨版本（4.3 → 5.2）的形态键数值未回归。