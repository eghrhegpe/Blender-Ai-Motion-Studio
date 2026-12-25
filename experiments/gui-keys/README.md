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

## 2. `f9_panel.py`：`F9 → 顶点数 → 6` 目前**测不通**

```sh
bash experiments/gui-keys/f9_panel.sh; cat /tmp/gui_probe/f9b.json
```

结果是 `{"verts":64,"dims":[2.0,2.0,2.0]}`：圆柱还是默认 32 边。`F9` 后直接键入、或者 `F9 → Tab → 6 → Enter` 都改不动边数，截图上光标处的“调整上一步操作”面板也没有出现。

含义：**catalog 里所有“F9 面板改参数”的按键（`CYL/CIRC vertices`、`RAD`、`CRAD`、`SPIN`、细分切割数）都还没有 GUI 级证据**，它们只是引擎与人类的说法一致，没有被真实界面验证过。下一步要么用真实 X 输入（xdotool）复测，要么改成“点击面板字段再输入”的路径。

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
| `F9` 面板改参数 | 未通过，键入不生效 | `f9b.json` |
| `FACE +Z` | 必须射线反查，投影面中心会被遮挡物截走 | `face_pick.json` |
| `LOOP boundary-top` | `region_to_loop` 语义不等价（48 边 vs 16 边） | `boundary.json` |