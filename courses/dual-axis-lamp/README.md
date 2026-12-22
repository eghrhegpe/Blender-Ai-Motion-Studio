# 双轴调节台灯实验

> 实验记录：31 步、6 章的隐藏微课，不是实体连杆、独立双轴心或机械装配教程。

[课程源](dual-axis-lamp.json) · [专项验收](../../tests/test_dual_axis_lamp.py) · [命令参考](../../docs/COMMANDS.md)

用底座和立柱固定灯头支点。编辑模式把灯头几何移到 +Y 而不移动物体原点；物体模式先绕全局 Z 35°，再绕全局 X −30°，最后仅选择局部 +Y 前端面绕固定游标 X 20°。两个全局轴通过同一支点；课程不模拟两级独立机械铰链。

## 真实缺口及修复

- 原生 Blender 4.3.2 三个端点本来就正确；旧 Film 普通中点模式复合旋转仍按 Euler 分量插值，第二次转向的中间顶点偏离 4.07 mm。
- 原选区和 Film 各自沿弦插值；编辑旋转在动作开始前还会提前显示终态，实测最大位置偏差 80.98 mm。现在无修改器且确认原生端点及角点对应关系的游标旋转使用同一条圆弧，选区、模型和 web_track 保持一致。修改器表面保留旧近似路径。
- 轴心标注使用物体原点而非网格 AABB 中心；跟练页底部从课程读取实际初始游标，不再一律说原点。

验证：真实 Blender 端点、固定物体/未选点、18 个 Film/overlay 采样（峰值误差 29 nm）、48 个序列化跟练中间帧均通过。倒角修改器反例验证安全回退；前一门折叠支架专项全部通过。该实验未增加 DSL。

## 复现

```sh
python -m pip install --group runtime
python tests/test_dual_axis_lamp.py --blender blender
python tests/test_folding_stand.py --blender blender
python studio.py preview dual-axis-lamp --blender blender
python studio.py build dual-axis-lamp --blender blender
python tests/test_dual_axis_lamp.py --film build/dual-axis-lamp/preview/dual-axis-lamp.json --artifact build/dual-axis-lamp/output/dual-axis-lamp/lesson.ir.json
```

只看课程形态用 preview 即可；正式 build 生成跟练页和视频。本轮最终本机构建 2512 帧，实际 lesson.ir.json 的 48 个中间帧通过独立核验，与同源 Blender 快照一致。最终还用 Chromium 158 headless 对真实 index.html/MP4 做 9 次视频 seek，读取实际播放器消费的 pose 与序列化轨道逐项相同，三步各三个不同 WebGL 截图，无页面或 WebGL 错误。播放器验收需安装 dev 依赖并有可用 Chromium，命令如下：

```sh
python -m pip install --group dev
python tests/test_dual_axis_lamp_browser.py build/dual-axis-lamp/output/dual-axis-lamp/index.html --browser chromium
```

没有公开发布、Blender GUI 手动跟练、其他 Blender 版本或灯具物理安全验证。局部编辑的中间法线着色仍是近似，未开发多轴心切换、父子联动或连续碰撞。
