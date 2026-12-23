# BAMS · 日式现代厨房场景 · 第一阶段

这是一个可继续编辑的全房间场景，不是一段长课程。几何、灯光、材质和相机均在原生 Blender 中建立；同一组场景资产同时服务白模、日景、夜景三个 Scene。

## 坐标与概念布局

- 房间包络：`4.2 × 3.6 × 2.7 m`；原点在西南地面角，X 向东、Y 向北、Z 向上。
- 北侧 L 型主操作台：台面高 `0.90 m`、深 `0.60 m`；西墙回转段宽 `0.60 m`。
- 水槽中心：约 `(2.35, 3.30, 0.90) m`，外轮廓 `560 × 450 mm`；台面概念开孔 `532 × 422 mm`。
- 炉面中心约 `(0.85, 3.29) m`，冰箱中心约 `(3.72, 3.20) m`。炉面到水槽约 `1.50 m`，水槽到冰箱约 `1.37 m`，炉面到冰箱约 `2.87 m`。它们是本场景的方案尺寸，不是对某个品牌或日本法规的核验。
- 餐桌：`1.24 × 0.78 m`，中心 `(2.55, 1.10) m`。桌边与主台面前沿约留 `1.51 m`；椅背拉出后，仍预留约 `1.06 m` 的概念通道。
- 北墙窗位于水槽后方。场景前侧与东侧保持开敞，方便查看动线与家具关系。

通道尺寸只用于第一版的布局判断。可参考 [NKBA Kitchen Planning Guidelines](https://nkba.org/Products/978/) 的一般工作通道/通行道建议；它不是日本法规，也不能代替当地审查或家具厂商安装图。

## 交付文件

- [kitchen-first-pass.blend](kitchen-first-pass.blend) — 三个 Scene、独立对象集合和三组灯光/相机。
- [build_scene.py](build_scene.py) — 重新组装场景、材质与相机；依赖 `assets/` 中从 BAMS 水龙头和杯具课程生成的源 `.blend`。
- [sink-tutorial.md](sink-tutorial.md) — Blender 原生水槽建模步骤和等点数圆形排水孔过渡。
- [renders/kitchen-blockout.png](renders/kitchen-blockout.png) — 白模轴测。
- [renders/kitchen-day.png](renders/kitchen-day.png) — 日间整体材质。
- [renders/kitchen-eye.png](renders/kitchen-eye.png) — 人眼高度视角。
- [renders/sink-detail.png](renders/sink-detail.png) — 水槽、龙头与台面局部。
- [renders/kitchen-night.png](renders/kitchen-night.png) — 暖色夜景。

## 可编辑性和复用

Collections 按房间、橱柜台面、水槽与龙头、电器、餐桌椅、生活用品整理。门板、抽屉、五金、玻璃窗框、桌椅腿和电器门各自保留独立对象。水龙头 6 个组成件从 [既有水龙头教程](../../courses/tap/tap.json) 构建后附加；杯身和杯把从 [既有杯具教程](../../courses/cup/cup.json) 构建后缩放复用。

Day Scene 内预存轴测、眼高和水槽特写三台相机。夜景有独立暖色灯组，所有 Scene 共享家具与场景网格，便于尺寸调整后同步检查各种光线。

Blender 4.3.2 求值检查得到水槽包围盒约 `0.56029 × 0.45030 × 0.19098 m`；实体化后的网格有 0 条开放边界和 0 条非流形边。台面开孔后的台面范围为 `2.75 × 0.60091 × 0.05 m`。

## 重新生成

在仓库根目录运行：

```sh
blender -b --factory-startup --python workbench/kitchen/build_scene.py
```

渲染的 PNG 会写到 `workbench/kitchen/renders/`。场景渲染采用 Cycles；云端 Blender 发行版不包含 OpenImageDenoise，所以脚本使用 32 samples，并关闭 denoise。

## 当前阶段范围

现在包含房间白模、L 型柜体、台面开孔、1.2 mm 薄壁水槽、课程水龙头、冰箱体块、电磁炉、油烟机、餐桌椅和小型摆件。微波炉、冰箱内部分层、洗碗机开合、砧板与锅具、角色比例和手部接触尚未进入本轮精细化；这些将作为后续资产阶段。
