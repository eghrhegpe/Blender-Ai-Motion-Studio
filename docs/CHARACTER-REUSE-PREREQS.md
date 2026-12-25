# 角色脚本能不能在别的云端复用：实测清单

[项目首页](../README.md) · [文档索引](INDEX.md) · [证据分区索引](index.d/evidence.md) · [R10 膝部基线](archive/body-line/BODY-R10-KNEE-BASELINE.md) · [资产盘点](CHARACTER-ASSET-INVENTORY.md) · [R9 角色](R9-CHARACTERS.md)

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

与 [R10](archive/body-line/BODY-R10-KNEE-BASELINE.md) 的记录一致到小数点后三位。脚本里没有绝对路径：资产由 Blender 命令行给，输出目录由 `--out` 给，`tri_intersect` 从脚本同级目录导入。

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
## 6. R10–R12 实测：三个角色美术管线在裸克隆上能复现多少

R9 的实测只覆盖"生成三个角色"。R10–R12 换了新的入口——每个角色一个 probe，输入是 **R9 的产物**而不是模板。这一节在 `git archive HEAD` 出来的裸克隆（121 MB，无 `build/`）里重测了一次。

| 入口 | 裸克隆实测 | 判定 |
| --- | --- | --- |
| `python3 -m unittest tests.test_character_r10 r11 r12` | 24 项 0.002 s 全绿 | ✅ 但见下面第 2 条 |
| `python3 studio.py check hair-bob` | `4 chapters, 16 steps, 10 commands` | ✅ 纯静态，不需要 Blender |
| `docs/R10..R12` + `docs/media/evidence/*` | 报告、四视图、对照图、mp4、json 全在 | ✅ 结论可看、可核 |
| `blender -b build/round7/r9-characters/SweetOval/SweetOval.blend -P probe_character_r10...` | 5 s 后 `Cannot read file ... .blend: No such file or directory`，Blender 退出码 **1**，一个文件都不产出 | ❌ 输入缺失 |

四个输入（都在 `/build/`，被 `.gitignore` 第 13 行整体忽略）：

| 角色 | 文件 | 体积 | sha256 前 16 位 |
| --- | --- | ---: | --- |
| 模板 | `build/round4/jk-girl-cc0.blend` | 18.3 MB | `706863690eb8ee7c` |
| SweetOval | `build/round7/r9-characters/SweetOval/SweetOval.blend` | 18.7 MB | `e0d820b7a228ef25` |
| CoolSharp | `build/round7/r9-characters/CoolSharp/CoolSharp.blend` | 18.4 MB | `da468ab8d19efe54` |
| GenkiRound | `build/round7/r9-characters/GenkiRound/GenkiRound.blend` | 18.6 MB | `708045ca77c72bfd` |

### 1. 失败点比 R9 更深一层

R9 只缺模板。R10–R12 缺的是 **R9 的产物**，也就是链条变成 `模板 → R9（3 资产）→ R10/R11/R12`，**中间那一环也不在仓库里**。所以"只靠本项目"要复现一个新的粉色 bob，实际需要：模板 + 跑一次 R9（72.8 s）+ 再跑 R10（约 100 s）。少任何一环，probe 都会在 Blender 打开文件的阶段死掉。

裸克隆里 `probe_character_r10` 的失败表现在日志第 ~40 行、被 MPFB 的初始化刷屏埋住，退出码是 1 但看不清原因——这是加 `scripts/check_character_inputs.py` 的直接动机：

```bash
python3 scripts/check_character_inputs.py            # 8 行表格，缺什么、怎么补
python3 scripts/check_character_inputs.py --json     # 机器可读
python3 scripts/check_character_inputs.py --stamp    # 只有它能写 docs/media/evidence/character-inputs.json
```

裸克隆上的输出（实测）：

```
 missing              build/round4/jk-girl-cc0.blend  rebuild: CC0 JK base, imported once from the round-4 kit
 ...
4 of 8 not reproducible here: docs, evidence, tests and `studio.py check` still work, the probes need the inputs above
```

它比体积更重要的用途是**认字节**：sha256 对不上会报 `mismatch` 而不是"跑出另一套图还看不出来"。同一模板 + 同一 Blender 下三个角色的渲染是确定性的（R11 抽库时 13560 v / 1326.5 mm 零变化可作旁证），换一个 18 MB 的近似模板就不保证了。

### 2. 24 项测试绿，不等于"能重建"

这几项测试读的是**已经提交的** `docs/media/evidence/r1x-*.json`，不是新跑出来的结果。所以它们证明的是"报告里的数字与证据一致"，**不证明"证据能由当前脚本再生成一次"**。脚本被改坏、证据留在原地，测试照样全绿——这是本轮之前真实存在的盲区。

新加的 `tests/test_character_repro.py`（8 项）只能堵住其中一半，且必须是便宜的一半（不拉 Blender）：

- probe 的 sha256 与 manifest 记录不符 → 报 `drift`，测试红，提示"改了脚本就重跑再 `--stamp`"；
- 四个输入各有一条 rebuild 说明，空说明直接失败（没有重建路径的输入是死路）；
- 每个 probe 的 docstring 必须写明 `blender -b <asset>` 与 `--skip-anim`，否则别人不知道复现成本能压到 60 s；
- `--fetch` 的往返：包里的字节对不上就必须整包拒绝，且不留半成品。

**堵不住的那一半照实说**：没有任何检查能证明"这些数字当初确实由这个脚本产出"，除非再跑一次并逐位比对。这是证据式交付的固有上限，不是漏做。

### 3. 提交的意义（按可验证性分三层）

| 层 | 提交了什么 | 换机器后还剩什么 |
| --- | --- | --- |
| 方法 | 共享库 `character_hair.py` + 3 个 probe（各 ~500 行）+ 4 个输入指纹 | 能读、能改、能对着报告重做；需要自备 4 个 `.blend` |
| 数值 | `docs/media/evidence/r1x-*/r1x-*.json`（顶点数、发梢高度、键数、VRM 状态、耗时） | 结论可核对，且被 33 项测试钉住（r9 9 项 + r10 10 项 + r11 7 项 + r12 7 项）；不含可执行资产 |
| 门禁 | 81 项 unittest、`doc_contract --check`、`studio.py check`、`courses/hair-bob` | 全部在裸克隆上绿——这是"提交"最硬的价值：**别人不用信任我，跑一遍就知道文档有没有漂** |

一句话：**提交保证的是"方法可读、数值可核、门禁可跑"，不保证"资产可再生"。** 后者要 74 MB 二进制（4 个输入）+ 每角色 ~33 MB 的 glb/vrm，`/build/` 被忽略是体积与许可的选择，不是遗漏。

### 4. 资产搬运已经做成可执行的两条命令（实测）

```bash
python3 scripts/check_character_inputs.py --pack dist/character-inputs.tar.gz   # 74 MB 输入 -> 一个包
python3 scripts/check_character_inputs.py --fetch character-inputs.tar.gz --into /some/repo
```

`--pack` 实测 **3.6 s → 73.7 MB（sha256 `a536af3d…`）**，四个 `.blend` 打进去是一个 tar.gz，附带一份 manifest 副本。`--fetch` 先把每个成员解到临时目录、逐字节对 sha256，**全对才落盘**；有一个不对就整包拒绝、一个文件都不写：

```
  rejected build/round4/jk-girl-cc0.blend: want 706863690eb8ee7c… got 02800f0742d99b36…
nothing written
```

**74 MB 基本压不动**（实测：74.1 MB → 73.7 MB，省 0.5%）——`.blend` 内部已经压过。换 `xz -6` 单个文件只到 86%（18.68 → 16.10 MB，全包约 63 MB，多花 30 s 和一个外部依赖），不值得。所以"压缩后再传"这个直觉在这里是错的，包就是这么大。

搬运方式和代价：

1. **GitHub Release 附件**（推荐，已可用）：`--pack` 出的包直接挂 release asset，另一台机器 `--fetch` 一条命令补齐并自动校验。仓库仍然只有文本。
2. **Git LFS**：每次 clone 都要拉 74 MB，且配额会被后续渲染产物继续吃掉。
3. **自备模板 + 跑 R9**（现状，不需要搬运）：链条已在 §6.1 写清，`--only SweetOval --skip-evidence` 只要 13 s。

### 5. 重跑到底有多"同"：三份证据各重跑一次

在**同一台机器、同一 Blender 5.2.5** 上，把 R10/R11/R12 各用 `--skip-anim` 重跑一遍，和提交的证据逐字段比对（`scripts/diff_character_evidence.py`）：

| 对象 | 结果 |
| --- | --- |
| 几何/材质/姿态/服装/VRM 全部数值 | **逐字段完全相同**（R10 13560 v / 1326.5 mm；R11 13380 v / 1031.0 mm；R12 13336 v / 1169.0 mm） |
| 渲染图（10 张） | 逐像素最大差 **1/255**，均值 0.000；其中 2 张完全一致 |
| `.blend` | **不是逐字节相同**（R10 差 520 B、R11 差 20 B、R12 差 33 B）——Blender 把会话状态写进文件 |
| 耗时 | 156.8 s（含待机）→ 66.4 s（`--skip-anim`） |

结论：**输出哈希不能当复现判据**（正确重跑也会变），但**数值可以**。所以 `scripts/diff_character_evidence.py` 按路径分级：`generated_at_utc` / `seconds` / `outputs`（容器大小）/ `animation.skipped` 这些允许浮动，其余必须完全相同，不一致就退出码 1。

### 6. 这套门禁当场抓到过一次真事

`probe_character_r9.py` 在本轮之间被改过（`8acf239`，把 `Face`/`Hair001`/`Body` 从写死名字改成按结构解析）。`check_character_inputs.py` 立刻报 `drift`，测试变红。处理方式是文档里写的顺序：**先在副本目录重跑**（`--workdir /tmp/r9check`，不碰 R10–R12 的输入资产），确认 57 键 / 0.000179 mm / 6762 顶点 / 发梢 1362.6 mm 全部与提交证据一致，再 `--stamp --note "为什么"` 重新盖章。`--stamp` 只在人看过 diff 之后才应该运行，`--note` 把当时的判断留在 manifest 里，下一个人能看到"这次漂移是被审过的"。
