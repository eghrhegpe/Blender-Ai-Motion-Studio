# 从两端尺寸反求中心

[教学视频](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/flange-replay-lesson.mp4) · [九步正式课程](../../../courses/bench-flange/bench-flange.json) · [实际调用](trace.json) · [完整零件](../mechanical/)

打开空场景，游标归零，用米，变换中心设为中点。Shift+A 添加默认平面，Tab、A。先猜测将它放到哪里，才能使左下角落在 (−12, −10) mm，右上角落在 (144, 96) mm。

1. 平面边长 2 m。X 跨度 156 mm，输入 S X 0.078。Y 跨度 106 mm，输入 S Y 0.053。每次回车确认。
2. 沿 X、Y 分别平移到端点平均值，G X 0.066，再 G Y 0.043。编辑模式下网格移动，物体原点留在世界原点。
3. E Z 0.012，Tab。检查底面仍在 Z=0，顶面在 12 mm。若长度只有 78 mm，检查初始边长。如果中心没动，检查是否只改了物体原点。

**变体**　左端不动，右端再伸出 8 mm。先心算再重做。新跨度 164 mm，S X 0.082，G X 0.070。只改缩放会让左端也移动 4 mm。

## 从仓库根目录复做

```bash
d=workbench/benchmark-to-tutorial/replay
tmp=$(mktemp -d)
blender -b --factory-startup --python-exit-code 1 -P "$d/record.py" -- --out "$tmp/recorded"
python engine/native_replay.py courses/bench-flange/bench-flange.json --out "$tmp/run.py"
blender -b --factory-startup --python-exit-code 1 -P "$tmp/run.py" -- --output "$tmp/model"
python "$d/verify.py" "$tmp/model/topology.json"
# 可选，传入 Arachne 的 workbench/console 目录
node "$d/bridge.mjs" /path/to/arachne/workbench/console
```

录制脚本将新的真实调用证据写到临时目录，逐项对照正式课程操作，不改写唯一课程源或历史记录。它临时给 op-recorder 加入 transform，按实际向量补回单轴缩放方向（由共享转换器处理），另写中文解释。记录的是九次 operator 调用，不含鼠标或真实键盘输入。回放退出编辑模式前，8 个顶点与录制值逐点相差小于 0.0001 mm，6 个面绕序一致。Arachne 另取上下边环，用 bridgeEdges 生成的 4 个侧面与 Blender 一致，未比较布尔切孔。

正式课程以 `courses/bench-flange/bench-flange.json` 为唯一来源，使用现成课程发布链；历史视频仅保留为实验证据。

```bash
python studio.py check bench-flange
python studio.py preview bench-flange
python studio.py build bench-flange --encode fast
```
