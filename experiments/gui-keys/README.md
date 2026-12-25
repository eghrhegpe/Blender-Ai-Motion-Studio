# GUI 按键保真实验（gui-keys）

回答一个问题：课程里自动生成的按键（`S → 0.045 → Enter`、`F9 → 顶点数 → 6`）到底能不能在真实 Blender 界面里做到课程写的结果。

这里是一组一次性实验脚本，不是测试子系统，也不进 CI 门禁。每个脚本都打印一段 JSON 结论，方便对账。

## 环境

```sh
export MOTION_STUDIO_BLENDER=/home/user/blender-5.2.5-linux-x64/blender   # 5.2.5 LTS
sudo apt install xvfb openbox imagemagick                                # 无头显示 + 截图
```

## 1. `s_scale.py`：`S → 0.045 → Enter` 能不能真的缩放

```sh
bash experiments/gui-keys/s_scale.sh; cat /tmp/gui_probe/s3.json
```

拿到 `{"scale":[0.04500001668930054,...],"dims":[0.07794231,0.09,0.09]}`，与 hex-cup 第 2 步的 `expect size [0.078,0.09,0.09]`（tol 0.002）一致。

要让事件真的落到 3D 视口，四个条件缺一不可，都是实测踩出来的：

1. `blender --enable-event-simulate`，否则 `Window.event_simulate` 直接不可用；
2. 先发一次 `ESC` 关掉启动画面，否则所有事件被 splash 吃掉；
3. 每个事件都带 `x, y = 3D 视口区域中心`（`area.x + area.width//2`），不带坐标时事件进不了区域；
4. 数字和文字键的 `PRESS` 必须带 `unicode="0"` 这类字符，`RELEASE` 带 unicode 会报 `Value: must be 'PRESS' when unicode is set`，不带 unicode 则数值输不进去（scale 停在 1.0）。

## 2. `F9 → 顶点数 → 6`：真输入能通，模拟事件打不开面板

### 2a. 模拟事件（`f9_panel.py`）：不通过

```sh
bash experiments/gui-keys/f9_panel.sh; cat /tmp/gui_probe/f9b.json
```

`{"verts":64,"dims":[2.0,2.0,2.0]}`：仍是 32 边。截图确认 `F9` 之后面板根本没出现（左下角只有一个 “Enter Add Cylinder” 的折叠提示）。`F9 → Tab → 6 → Enter` 同样无效。

但不能据此说“F9 教学错”，因为这一轮的对象是脚本用 `bpy.ops` 建的——没有 UI 侧的 redo 上下文。

### 2b. 真输入（`f9_real.py` + `probe_click.sh`）：通过，且几何对得上

```sh
bash experiments/gui-keys/probe_click.sh     # F3 → Add Cylinder → Enter → F9，截图面板
```

真键盘下 `F9` 会弹出 “Add Cylinder” 面板（Vertices 32 / Radius 1 m / Depth 2 m / Cap Fill Type N-Gon）。要点是**必须点一下面板里的「Vertices」输入框**再键入，光标在面板弹出位置 (592,470)，字段中心在 (812,526)，即 **相对光标 (+220, +56)**。点完键入 `6` 回车：

```
{"objects":["Cylinder"],"verts":[12],"dims":[[1.732,2.0,2.0]]}
```

12 个顶点 = 6 边，X 宽 1.732 = 2R·cos(30°)，与 catalog 里 `CYL` 的 “vertices=6 顶点朝 ±Y，X 宽 2R·cos(π/n)” 完全一致。所以课程首步 `Shift+A → 网格 → 圆柱体 → F9 → 顶点数 → 6 → Enter` 是可以照着做的，前提是“点顶点数框”这一步被写清楚（提示文案里已有 `点「顶点数」输入框`）。

### 2c. 为什么模拟事件不行：鼠标没坏，是弹窗特殊

`mouse_click.py`：两个方块，模拟 `LEFTMOUSE` 点视口中心，活动对象从 B 变成 A —— 模拟鼠标本身能选中物体。所以差别只在 F9 弹窗这一层：`event_simulate` 能让 F3 搜索框出现、能选中物体、能进变换模态，但没有让 F9 弹窗打开。

结论：**F9 类按键（`CYL/CIRC vertices`、`RAD`、`CRAD`、`SPIN`、细分切割数）的 GUI 校验必须走真实 X 输入（Xvfb + xdotool），不能只用 in-process 的 `event_simulate`。**

## 2d. 两步连跑（`gui_add_dump.py` + `s_scale.py`）

模拟事件下 `F3 → Add Cylinder → Enter` 能建出圆柱，随后 `S → 0.045 → Enter` 生效（`dims=0.09`），但中间的 F9 改不了边数，所以“6 边 + 0.045 缩放”要在真输入下才成立。

### 2e. 一键校验（`verify_hex_cup_gui.sh`）：PASS

```sh
MOTION_STUDIO_BLENDER=/home/user/blender-5.2.5-linux-x64/blender \
DISPLAY_NUM=93 bash experiments/gui-keys/verify_hex_cup_gui.sh
```

```
verts=12（要 12）dims=[0.07794, 0.09, 0.09]（要 [0.078, 0.09, 0.09]，tol 0.002）
PASS 首步按键可复现，几何与课程 expect 一致
```

也就是 hex-cup 第 1、2 步在真实界面里做完，几何与引擎逐项对上。脚本踩过的坑写在注释里：`xdotool key S` 发的是 Shift+S（会弹出游标饼菜单），必须用小写 `xdotool key s`；F9 面板字段要点击不能只悬停；`set -e` 下 `[ -f ] && break` 会提前退出，要写成 `if ...; then break; fi`。

## 3. `face_pick.py`：`FACE +Z` 是逆向选择问题，不是坐标投影

```sh
$MOTION_STUDIO_BLENDER -b --factory-startup -noaudio --python experiments/gui-keys/face_pick.py
```

场景：六棱笔筒 + 一个挡住视线的方块，相机 50 mm，960×540。

- 把目标面中心投影到屏幕，得到像素 `(480, 270)`，在这个像素点下去，`scene.ray_cast` 首个命中的是**遮挡块**（face 3），不是目标面；
- 反过来扫描全屏（步长 4 px），首个命中就是目标面（face 4）的像素有 **1479 个，占采样 4.56%**；
- 其中离投影点最近的可见像素 `(560, 284)`，点下去确实选中 face 4。

所以引擎能给教程算出“点这里能选中该面”，但必须做射线反查 + 遮挡判断，`bpy_extras.object_utils.world_to_camera_view` 只完成第一步。

## 4. `boundary_vs_loop.py`：`LOOP boundary-top` ≠ `Select Boundary Loop`

```sh
$MOTION_STUDIO_BLENDER -b --factory-startup -noaudio --python experiments/gui-keys/boundary_vs_loop.py
```

16 边圆柱删掉上下封盖，得到两端开放的筒：边界边分成两个环，各 16 条，z 分别在 +1 与 −1。

- `boundary-top` 的设计意图是 z 最大的那个环：**16 条边**；
- 全选后 `bpy.ops.mesh.region_to_loop()` 选中的是**48 条边**（两个环 + 竖边都被区域边界带进来），z 同时覆盖 −1 和 +1。

结论：`mesh.region_to_loop`（求选中面区域的边界）不能替换 `boundary-top`（在多个边界环里挑最高的一个），而且它在三套键位里都没有绑定快捷键，只能走 Select 菜单。

## 结论汇总

| 操作 | 结论 | 证据 |
| --- | --- | --- |
| `S 0.045` | 模拟事件可复现，几何与引擎一致（0.07794 vs 0.078，tol 0.002） | `s3.json` |
| `F9` 面板改参数 | 真输入通过（6 边、宽 1.732）；模拟事件打不开面板，校验须用 xdotool | `f9_real.json` / `f9b.json` |
| `FACE +Z` | 必须射线反查，投影面中心会被遮挡物截走 | `face_pick.json` |
| `LOOP boundary-top` | `region_to_loop` 语义不等价（48 边 vs 16 边） | `boundary.json` |
---

# 第二轮：F9 的 2×2 对照与边界环取点

上一轮把「F9 打不开面板」归因成 redo 上下文，只改了一个变量。这一轮把两个变量分别控制。

## F9 对照表（实测）

| 圆柱怎么来的 | F9 怎么按 | 面板 | 证据 |
| --- | --- | --- | --- |
| `bpy.ops` 定时器 | `event_simulate` | 不出现 | `f9_panel.py` → `verts=64` |
| `bpy.ops` 定时器 | xdotool | 不出现 | `f9_real.py` |
| 模拟 F3 搜索添加 | `event_simulate` | 不出现 | `cell3_sim_add_sim_f9.py` |
| 模拟 F3 搜索添加 | xdotool | 不出现 | `mini_sim_add_real_f9.py` |
| **真 F3 搜索添加** | **xdotool** | **出现**，改边数得 `verts=12` | `verify_hex_cup_gui.sh` |

所以不是「GUI vs API」，而是**操作必须由真实事件触发**：模拟事件跑出来的 operator 没有可调整的 redo 记录，真键盘按 F9 也调不出来。

## 更硬的限制：一个进程里不能混用两种输入

带 `--enable-event-simulate` 启动后，真实键鼠完全不打进窗口（`flagtest_real_input_with_flag.sh`：ESC 关不掉启动画面、F3 打不开搜索）。不加这个 flag，`Window.event_simulate` 又不能调。

结论：**同一次会话只能用一种输入方式**。要两种都用，必须在中间用 `.blend` 交接（见下面三段式）。这直接决定 GUI 校验的成本结构：F9 类步骤单独跑一段真输入会话。

## LOOP boundary-top 的取点（`loop_pick.py`）

16 边开放筒，边界环两个各 16 条（z=+1 / z=−1，与 `boundary_vs_loop.py` 一致）。把最高那个环的 16 条边逐条投影，边中点往环内挪 1.5%，再用射线确认落点确实打在本体上：

```
candidates 6 / 16      # 其余被遮挡、出画或落在背面
best edge 26  px(381.2, 126.0)  screen_len 200.6px  hit_face 8  offset 1.7cm
```

也就是说这一个环有一半的边在屏幕上根本点不到，必须先算再点，不能拿环上任意一条边当点击目标。真实 Alt+Click 的选中结果还没验（见下）。

## 整门课的三段式（进行到第 4 步）

同一次会话只能一种输入，所以拆成：真输入段（建体 + F9 + 缩放）→ `.blend` → 模拟段（应用缩放 + 移动 + 进编辑模式切顶视图）→ `.blend` → 真输入段（点面 + 内插 + 旋转 + 挤出 + 倒角）。

| 段 | 脚本 | 实测 |
| --- | --- | --- |
| A 真输入 | `phaseA_add_scale.sh` | `verts=12 faces=8 dims=0.077942×0.09×0.09 scale=0.045` —— 对上课程第 1、2 步 |
| B 模拟 | `phaseB_apply_edit.sh` | `scale=1.0`、`loc z=0.045`、进 `EDIT_MESH` 且切到顶视图 —— 对上第 3、4、5 步 |
| C 真输入 | `phaseC_edit_ops.sh` | 卡在「点选顶面」：`Alt+A` 能清空选区（`sel_f=0`），之后的单击没选中任何面，内插/挤出全部没生效 |

第 6 步是这个坑：编辑模式下的单击选择，模拟事件（`cell3`、`course_gui.py`）和真实 xdotool 单击（含 `mousedown`/`mouseup` 分离、`keyup alt control shift` 清修饰键）都没能让 `sel_f` 从 0 变成 1。对象模式的单击是好的（`mouse_click.py`：活动对象 B→A），所以问题限定在编辑模式的选择这一步，还没定位。
