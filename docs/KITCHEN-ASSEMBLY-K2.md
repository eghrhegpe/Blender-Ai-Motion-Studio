# K2 — 晨光厨房 Morning Kitchen

> 实验记录 · 2026-12-23。Blender 原生可编辑家居作品，不是装修施工方案或空间通用求解器。

![晨光厨房实际渲染](media/evidence/kitchen-k2/interior.webp)

![完整布局，一角切开示意](media/evidence/kitchen-k2/overview.webp)

延续 [K1](KITCHEN-ASSEMBLY-K1.md) 的青绿、浅木与白石配色，构建 4.2×3.8×2.7m 的 L 形厨房与四人餐区，带真实窗洞、木纹、原生材质和灯光。K1 水槽柜直接加载，使用现有课程原生回放 [chair](../courses/chair/chair.json) 38步、[cup](../courses/cup/cup.json) 21步、[goblet](../courses/goblet/goblet.json) 35步；四把椅子分享同一份网格，按家具尺度非等比调整。其余柜组、电器、餐桌、室内装饰均为独立原生 Blender 网格，不新增课程语言。224 个网格对象含室内、花叶和环境。

## 真实装配发现

| 结果 | 实测 |
| --- | --- |
| 转角抽屉柜局部宽度 | 750→900mm，沿世界 Y 而非 X；锚点位移 0mm、侧板18mm、深度600mm保持 |
| K1 固定部件 | 8 件局部网格坐标哈希保持，移入厨房后世界位置按预期变化 |
| 三段台面接缝 | 约1 / 1 / 2mm |
| 四把椅子与餐桌、彼此 | 实际网格 BVH 交叉对0；脚底约0m |
| 独立水槽门板×对侧门与相邻柜 | 0/30/60/90° 共16组，孤立K1后置门轴最坏201对相交；门轴前移20mm后0对，闭门顶点变化0mm |
| 接触负控 | 台面下压10mm，旧表面距离仍是0、接触通过；垂直装配接口实际重叠约10mm，正常0 |
| 重开 | 8件固定网格与场景局部核查读取一致 |

详见 [实际报告](media/evidence/kitchen-k2/report.json)。上述抽查不代表连续运动或全场景无穿模。电器是可编辑外观样件（烤箱、洗碗机有旋转轴，但未实现完整内部机械系统和运动验证）。台面、窗洞、家具的几何关系是真实构造；未完成室内人体工学、承重和安装规范验证。

## 复现

用 Blender 4.3.2。先按照 K1 文档生成水槽柜的 1050 版本，可使用 `--no-render`。然后：

```bash
mkdir /tmp/k2-replays
for c in chair cup goblet; do
  python engine/native_replay.py courses/$c/$c.json --out /tmp/k2-replays/$c.py
  blender -b -t 2 --python-exit-code 1 -P /tmp/k2-replays/$c.py -- --output /tmp/k2-replays/$c
done
blender -b -t 4 --python-exit-code 1 -P workbench/kitchen-assembly/morning_kitchen.py -- --sink /tmp/k1-result/cabinet-1050.blend --replays /tmp/k2-replays --out /tmp/k2-result
```

`--no-render` 快速输出模型与同样的几何证据；渲染版使用 Cycles。主图保存真实室内，概览隐藏一面墙/天花板和室外绿化以显示布局，保存的 .blend 不受影响。当前 CPU Blender 构建无 OIDN 支持，实际图未降噪。图来自修正前闭门场景，复验表明所有网格世界顶点一致（七个球形叶片三角序列在独立 Blender 重建时排序不同、无序三角集合一致）；门轴修正仅改变开门轨迹。

下一轮优先按用户决定完善可见场景；不要为延续研究自建通用装配框架。可将转角局部轴、插入电器尺寸、相邻门铰互扰作为陌生场景空间理解任务，不把已知公式自动施工当作 AI 推理盲测。

## 早餐托盘：创作即教程（K2 补充）

![同源正式托盘已摆入餐桌](media/evidence/kitchen-k2/breakfast-tray.webp)

[正式课程 JSON](../courses/breakfast-tray/breakfast-tray.json) 是这次作品从第一步开始的建模记录，不是后期转写。复用 15 种已有命令，一次原生建模结果直接生成可编辑资产、28 步/97.9 秒教学视频与离线包。最终正式构建约 82 秒（本机与应用图并行渲染），其中 Blender 原生导出约 2.9 秒。外廓约 322.4 × 222.4 mm，1.2 mm 薄壁在椭圆压缩之后生成；翻边为连续浅壁圆润轮廓，不是工业管式卷边。

在原 K2 场景中直接 Append 正式构建的托盘（只刚体变换、无重建；世界坐标误差约 0.00013 mm），原 Cup 1 杯子上移至实际盆底，托盘/桌面、杯子/盆底支持间距均为 0。应用图见上，独立课程封面 [实际视频帧](media/evidence/kitchen-k2/breakfast-tray-course.webp)，[放置证据](media/evidence/kitchen-k2/breakfast-tray-placement.json)。仅检查实际支持高度与同源几何，未声称全场景碰撞认定。

```bash
python studio.py build breakfast-tray
blender -b -t 2 --python-exit-code 1 -P workbench/kitchen-assembly/place_breakfast_tray.py -- --kitchen /tmp/k2-result/morning-kitchen.blend --tray build/breakfast-tray/output/breakfast-tray/model.blend --out /tmp/k2-breakfast
```
