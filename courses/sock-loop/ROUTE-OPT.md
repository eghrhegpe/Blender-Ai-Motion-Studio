# Route A：人类按键路线优化报告

> 分支：`exp/sock-a`。基线：`origin/master` `5a1e5df`；上一轮隐藏实验课（`f0d2dcd`）的课程内容已存在于当前工作树。
> 范围：只修改 `courses/sock-loop/`、`courses/boot-sole/` 及由文档契约生成的索引/台账；未改 `engine/**`、`docs/INDEX.md`、`docs/index.d/*`。
> 所有步数、字符数、包围盒、体积、拓扑、IoU 均由脚本从 JSON/Blender 产物生成；本文件只负责解释。

## 1. 结论速览

| 课程 | 基线步数 | 优化后步数 | 步数变化 | 数值字符 | 操作量（步+字符） | 章节步数（旧→新） |
|---|---:|---:|---:|---:|---:|---|
| `sock-loop` | 74 | **59** | **−15（−20.3%）** | 321→236（−85） | 395→295（−100，−25.3%） | `[9,9,12,10,15,7,12]` → `[5,6,6,10,13,7,11]` |
| `boot-sole` | 142 | **117** | **−25（−17.6%）** | 348→294（−54） | 490→411（−79，−16.1%） | `[24,8,19,32,28,31]` → `[23,8,17,23,27,19]` |

- 袜子进入假设区间 **45–60 步**，最终 **59 步**。
- 靴子未进入假设区间 **80–100 步**，最终 **117 步**；缺口分解见第 6 节。没有为了凑步数删除真实教学动作或引入鞋袜专用 DSL。
- 形体没有被“换模型”替代：袜子最大端点包围盒偏差 **1.7 mm**（Y 向），靴子鞋面最大 **0.2 mm**，鞋底/鞋跟/扣件包围盒端点差为 **0**。
- 袜子体积变化 **+0.046%**；靴面因合并一个无缩放的中间挤出环，体积 **−1.140%**，但五视角轮廓仍高度一致（正交侧/前视 IoU 见第 4 节）。
- 袜子细分后三角面 `6912→6400`，靴面 `6400→5888`；减少的是被合并的控制环/支撑边，不是修改器关闭。Preview 与 Blender 原生重放的逐对象质量 JSON 完全一致；材质槽、修改器栈、镜像/细分/实体化均保留。

## 2. 优化动作归因

### 2.1 袜子：74 → 59

| 来源 | 步数收益 | 真实按键/几何依据 |
|---|---:|---|
| 3D 游标放置 Y/Z | −2 G | 顶层 `cursor=[0,0.022,0.400]`，圆环直接落在袜口 Y/Z；X 仍由 `G X 0.085` 移动，因为物体原点必须保留在世界 x=0，否则最终 X 镜像会把左右脚重叠到同一侧。 |
| `S XY` / `S XZ` 合并 | −9 条缩放命令 | 保留环的 X/Y 或 X/Z 倍率在 2 mm 绝对误差内时，用一个轴集等比缩放；不满足时仍拆成单轴。初始袜口、小腿 3 圈、脚背/趾部 2 圈采用合并。 |
| 删除近似线性的小腿下段控制环 | −3（1 E + 2 S） | 原 `calf_low` 位于 `calf_max` 与 `shin_low` 之间；直接挤出到下一截面时，该环对应宽度偏差约 0.5 mm。标题、prep/result 已改为“跳过近似线性控制环”。 |
| 物体模式材质赋值 | −1 | 袜身材质在物体模式直接 `MAT 1`，再 `TAB` 选袜口面环；原流程的 `ALL` 被移除，但 `TAB` 仍保留给 `FLOOP`，因此只省 1 步。 |
| **合计** | **−15** | 命令计数：`G` 8→6、`S` 28→17、`E` 13→12、`ALL` 1→0。 |

袜子仍保留：7 章结构、16 点环、连续边环、脚踝两次 45° 转折、脚趾 n-gon 封口、镜像、细分、实体化、两槽材质和袜口面环选择。

### 2.2 靴子：142 → 117

| 来源 | 步数收益 | 真实按键/几何依据 |
|---|---:|---|
| 游标放置初始 Y | −1 G | `cursor=[0,-0.05,0]`；X 保持 0 以保证镜像平面。新增鞋跟/扣件时，相对 Y 位移相应改为 `G Y 0.082`、`G Y 0.072`，最终世界坐标与旧课一致。 |
| 合并无缩放的连续挤出 | −1 E | 原鞋面 `E Z 0.014` 后立即 `E Z 0.018`，中间没有缩放/旋转；合并为 `E Z 0.032`。端点高度不变，但少一圈同半径支撑边。 |
| `S XY` 合并 | −11 S | 靴面底围 0.96/0.97 差异对应约 0.5 mm，合并为 `S XY 0.965`；靴筒 9 组 X/Y 同倍率褶皱/翻边缩放全部合并；鞋跟 `S X 0.028`+`S Y 0.028` 合并。 |
| 物体模式材质赋值 | −12 | 鞋面、鞋底、鞋跟、扣件均改为物体模式 `MAT <slot>`；删除每物件的 `TAB/ALL/EXIT`。鞋跟仍沿用橡胶槽，扣件金属槽保留。 |
| **合计** | **−25** | 命令计数：`G` 12→11、`E` 14→13、`S` 37→26、`TAB` 9→5、`EXIT` 9→5、`ALL` 4→0。 |

靴底 7 组左右顶点缩放、后跟/前掌抬点、鞋底双面封口、外底倒角、鞋跟/扣件位移与倒角、镜像和修改器均未删除。

## 3. 七项必做实验结论

| # | 假设 | 实测结论 | 采用/放弃 |
|---:|---|---|---|
| 1 | 连续 `S X a`+`S Y b` 合并为 `S XY c` | 引擎支持 `S XY/XZ/YZ`；原生重放与 preview 均通过。`S XY` 是同倍率轴锁定缩放，不能表达两个独立倍率。袜子只在绝对误差 ≤2 mm 时用 `S XY`/`S XZ`；靴子的等倍率环直接采用。 | **有条件采用** |
| 2 | 整环 `S Z 0` 放平 | 原生 Blender 对平面环执行 `resize z=0` 可把所有 Z 收敛到中位数；但当前引擎数值校验在 `engine/scene.py` 拒绝 `0`，复现：`Invalid step 3 ... S Z 0`。未改 `engine/**`。 | **放弃（引擎缺口）**，留 `tools/route_opt_engine_gap.py` |
| 3 | Cursor Pivot | 顶层 `cursor` 可被导出/原生重放读取；物体模式绕游标缩放/旋转的中心误差小于 `3e-7 m`，`PIVOT MEDIAN` 可恢复。当前环缩放时 `MEDIAN` 已是环心，单独插入 `PIVOT CURSOR` 不省步；游标用于初始放置才有净收益。 | **部分采用**：只做初始游标，不引入额外轴心切换 |
| 4 | `SOFT`/`PG`/`PS` 比例编辑 | 探针测得 `PG Z 0.01 0.05` 选中点移动 0.010 m、邻近点最大约 0.00727 m；`PS 1.2 0.05` 也有平滑衰减。半径是当前网格的绝对欧氏距离。它们仍是“选择+变换”两步，不能把多个不同倍率的对称轮廓一次性变成等倍率操作；局部非对称褶可作为真实替代，但本轮不增加步数收益。 | **验证后不用于压缩步数** |
| 5 | 靴底镜像半模/局部轮廓/对称选择 | 7 组轮廓系数互不相同，且每对顶点以 x=CX 为中点；一个全局缩放无法分别保持。现有课程从完整 16 边环开始，没有“删半圈顶点”、实时对称选择或提前镜像编辑动词；在不新增 DSL/引擎能力的前提下，无法改成半模工作流。 | **放弃（能力缺口）** |
| 6 | 16 边 n-gon 改 Grid Fill/四边面 | 独立 16 边环探针：FILL 为 1 个 n-gon、细分后 32 三角面；Grid Fill 为 16 个四边面、25 顶点、128 三角面，自相交为 0。两者都有默认 UV 层，但都没有执行 UV 展开，接缝/岛质量未验证。引擎当前没有 Grid Fill 课程动词/按键序列，不能用原生脚本偷偷替换。 | **仅记录通用能力需求** |
| 7 | 其它人类习惯简化 | 游标初始放置、物体模式赋材质、合并无缩放挤出、删除近似线性中间环均已实测并写入教学文案。 | **采用** |

探针原始结果：`build/route-opt/probe.json`；引擎拒绝复现：`build/route-opt/engine-gap.json`。

## 4. 形体、拓扑与截图证据

### 4.1 包围盒与体积

数值由 `courses/sock-loop/tools/route_opt_report.py` 从质量探针 JSON 读取。

| 对象 | 最大端点偏差 | 体积变化 |
|---|---:|---:|
| `Sock_R` | **1.7 mm**（Y 向；X 1.4 mm、Z 0.9 mm） | `4.7897e-4 → 4.7919e-4 m³`，**+0.046%** |
| `Boot_Upper` | **0.2 mm**（X；Y 端点 -0.3/+0.1 mm，Z 0） | `3.8674e-4 → 3.8233e-4 m³`，**−1.140%** |
| `Boot_Sole` | 0 | 0 |
| `Boot_Heel` | 0 | 0 |
| `Boot_Buckle` | 0 | 0 |

说明：靴面体积差异来自合并中间挤出环和 0.965 均匀近似；最终端点包围盒仍在 2 mm 内。靴子鞋楦左右对称和既有外轮廓由 7 组成对缩放步骤保持，未做全局轮廓替换。

### 4.2 拓扑/修改器/材质

| 对象 | 顶点/面/四边/n-gon（旧→新） | 修改器 | 材质槽条目（含“未指定”占位；与旧课逐项相同） | 非流形/退化/自相交 |
|---|---|---|---|---|
| `Sock_R` | 224/209/208/1 → **208/193/192/1** | `MIRROR, SUBSURF, SOLIDIFY` 不变 | `未指定, M_Sock_Cotton, M_Sock_Cuff`（2 个真实材质） | 0/0/0；边界边 16（袜口） |
| `Boot_Upper` | 208/192/192/0 → **192/176/176/0** | `MIRROR, SUBSURF, SOLIDIFY` 不变 | `未指定, M_Boot_Leather`（1 个真实材质） | 0/0/0；边界边 32（鞋口） |
| `Boot_Sole` | 96/82/80/2，不变 | 无修改器 | `未指定, M_Boot_Leather, M_Boot_Sole`（2 个真实材质） | 0/0/0；边界边 0 |
| `Boot_Heel` | 96/98/90/0，不变 | `MIRROR` 不变 | `未指定, M_Boot_Leather, M_Boot_Sole`（2 个真实材质） | 0/0/0 |
| `Boot_Buckle` | 56/54/54/0，不变 | `MIRROR` 不变 | `未指定, M_Boot_Leather, M_Boot_Sole, M_Boot_Buckle`（3 个真实材质） | 0/0/0 |

细分后三角面数（评估网格）：袜子 `6912 → 6400`；靴面 `6400 → 5888`；鞋底 188、鞋跟 376、扣件 216 均不变。三角数下降对应删除的中间控制环，而不是关闭 `SUBSURF` 或改变修改器顺序。

### 4.3 五视角与轮廓叠图

- 旧截图：`build/route-opt/form-baseline/sock-loop/`、`build/route-opt/form-baseline/boot-sole/`
- 新截图：`build/route-opt/form-opt/sock-loop/`、`build/route-opt/form-opt/boot-sole/`
- 脚本化叠图：`build/route-opt/overlays/<course>/*-overlay.png`

自动轮廓 IoU 只把水平正交侧视/前视作为可靠分割口径；透视和顶视中地面受光且与黏土灰度接近，阈值分割会把地面误算为模型，因此不把这些视角的虚高 IoU 当作几何结论。

| 课程 | 侧视 IoU | 前视 IoU | 两视角均值 |
|---|---:|---:|---:|
| `sock-loop` | 0.9566 | 0.9593 | **0.9580** |
| `boot-sole` | 0.9928 | 0.9710 | **0.9819** |

IoU 差异主要来自截图抗锯齿、地面阴影和包围盒归一化；最终几何判定同时使用包围盒、体积、拓扑、修改器和原生重放。

## 5. 复现命令

```bash
cd /home/user/motion-studio-sock-a

# 1) 生成课程 JSON
python3 courses/sock-loop/tools/gen_sock.py
python3 courses/boot-sole/tools/gen_boot.py

# 2) 静态检查 + Blender preview
python3 studio.py check sock-loop
python3 studio.py check boot-sole
python3 studio.py preview sock-loop
python3 studio.py preview boot-sole

# 3) 质量探针（若 PATH 中没有 blender，使用项目实际二进制）
BLENDER=/home/user/bin/blender
$BLENDER -b build/sock-loop/preview/output/sock-loop/model.blend \
  --python courses/sock-loop/tools/mesh_quality_probe.py -- \
  build/route-opt/opt/probe/quality-sock-loop.json
$BLENDER -b build/boot-sole/preview/output/boot-sole/model.blend \
  --python courses/sock-loop/tools/mesh_quality_probe.py -- \
  build/route-opt/opt/probe/quality-boot-sole.json

# 4) Blender 原生逐键重放（不经 export.py）
python3 engine/native_replay.py courses/sock-loop/sock-loop.json \
  --out build/route-opt/native/sock-loop-replay.py
$BLENDER -b --factory-startup --python-exit-code 1 \
  --python build/route-opt/native/sock-loop-replay.py -- \
  --output build/route-opt/native/sock-loop

python3 engine/native_replay.py courses/boot-sole/boot-sole.json \
  --out build/route-opt/native/boot-sole-replay.py
$BLENDER -b --factory-startup --python-exit-code 1 \
  --python build/route-opt/native/boot-sole-replay.py -- \
  --output build/route-opt/native/boot-sole

# 5) 引擎外能力探针
python3 courses/sock-loop/tools/route_opt_engine_gap.py
$BLENDER -b --factory-startup --python courses/sock-loop/tools/route_opt_probe.py -- \
  build/route-opt/probe.json

# 6) 五视角截图与报告
$BLENDER -b --factory-startup --python scripts/form_shots.py -- \
  build/route-opt/form-opt/sock-loop build/route-opt/opt/sock-loop-model.blend
$BLENDER -b --factory-startup --python scripts/form_shots.py -- \
  build/route-opt/form-opt/boot-sole build/route-opt/opt/boot-sole-model.blend
python3 courses/sock-loop/tools/route_opt_report.py
```

报告产物：`build/route-opt/route_opt_report.json`。

## 6. 靴子未达 80–100 步的缺口分解

当前章节步数为 `[23,8,17,23,27,19] = 117`。若要进入 100 步，还需至少再减 17 步；本轮没有在不改变真实操作、不引入鞋袜专用动词的前提下找到这么多安全合并。

| 章节 | 剩余步数 | 主要不可压缩内容 |
|---|---:|---|
| 鞋底轮廓 | 23 | 初始圆环/半径/视角/编辑模式 4 步；X/Y 椭圆缩放 2 步；X 定位 1 步；后跟选择+移动 2 步；7 组左右顶点各“选择+缩放”14 步。7 个缩放系数均不同，且没有半模/对称选择能力。 |
| 鞋底厚度与封口 | 8 | 选环、挤出、封顶、选底环、封底、顶面选择、内插、上层挤出。 |
| 分件鞋面 | 17 | 边界复制、分离、退出、拾取、进入编辑等 6 个对象切换/选择步骤；一次挤出、均匀收分、挤出、平移、两段非等比缩放、后跟/前掌两组选择移动、重选整圈。 |
| 靴筒褶皱 | 23 | 9 个挤出高度环 + 9 个等倍率 XY 缩放 + 退出/镜像/细分/平滑/实体化 5 步。褶皱起伏依赖横向环，`SOFT/PG/PS` 不能在不增加选择和半径调参的情况下直接删除这些环。 |
| 鞋跟/倒角/扣件 | 27 | 两个独立物件的创建、缩放、应用、进入/退出、三次位移、倒角，以及鞋底底面选择/边界/倒角和扣件小倒角。 |
| 材质与镜像 | 19 | 4 次拾取、3 套材质新建/颜色/粗糙度（9 步）、物体模式赋材质 4 步、鞋跟/扣件镜像 2 步；每个独立物件至少需要一次拾取和材质赋值。 |

可能的后续引擎/通用能力收益（不在 A 路修改）：

1. `S Z 0` 零缩放校验修复后，整环放平可把前后两组 `VERT/G` 收敛为“选环 + 零缩放 + 平移”，预计可省约 2 步，但必须由 C 路修复并补测试。
2. 半模起形、顶点删除、编辑期镜像或对称选择可减少靴底 7 组成对选择/缩放，但这是通用建模能力，不应为鞋袜新增专用 DSL。
3. 通用 Grid Fill/四边封口命令可减少 n-gon 细分后的拓扑压力，但不直接减少当前课程步数；还需要 UV 展开/检查能力。
4. 若允许更激进地减少靴筒褶皱控制环，需要重新定义皮革褶皱教学目标并做逐环轮廓/表面距离验收；本轮只合并了无缩放的连续挤出，没有删除有形状作用的褶皱环。

## 7. 门禁结果

- `python3 studio.py check sock-loop` / `boot-sole`：通过。
- `python3 studio.py preview sock-loop` / `boot-sole`：几何检查通过，生成模型与帧。
- 原生重放：两门课均 `EXIT 0`；preview 与 native 的逐对象质量 JSON 完全一致。
- `python3 run_tests.py --fast`：首次实际跑完为 **923 tests，5 failures**，全部是文档生成产物过期（`selection.md`、`semantics-ledger.json`、`SEMANTICS-LEDGER.md` 等）。执行 `python3 scripts/doc_contract.py --write` 后重跑：**923 tests in 221.363s，OK**（日志 `build/route-opt/fast-tests-rerun.log`）。
- `python3 scripts/doc_contract.py --check --json`：写入后 `written=[]`，契约通过；quickref/命令文档余量测试包含在上述 fast suite 中并通过。
- 本轮未新增 Blender 测试、未改 `engine/**`，因此 Blender 测试顺序约束没有变化；现有 `tests/test_circle_vertices.py` 与 `tests/test_course.py` 均为 order 27，按文件名排序前者在前，`tests/test_course.py` 仍是 Blender 套件最后一项。

## 8. 未解决风险

- 靴子仍为 117 步，未达到 80–100 的实验假设；缺口是通用选择/镜像/封口能力与多物件材质流程，不是脚本漏合并。
- 靴面合并一个中间支撑环后体积下降 1.14%；虽然 bbox、IoU、细分三角数和自相交均通过，但如果课程要求严格保留原始鞋面体积/褶皱细节，可回退该 `E Z 0.014 + E Z 0.018` 合并，代价是 +1 步。
- 自动 IoU 对透视/顶视地面分割不可靠；本轮只把侧视/前视作为脚本化重叠指标，人工五视角截图仍需肉眼复核。
- `S Z 0`、半模镜像编辑、Grid Fill 均未在 A 路改引擎；相关最小复现和预期行为已留在工具探针与本文件。
