# 育苗台特写 · 让人同时看见玻璃和里面的叶片

| 同机位白模 | 材质与透射 |
|---|---|
| ![白模](clay.png) | ![成片](finish.png) |

从 Wendystar 的[玻璃温室与花艺工作室][task]选取静帧 STILL_04 对应的育苗台（巡游镜头 07）。读图时先分清两种线索。罩子中央要透出叶片，弧形边缘要接住窄亮条，否则很容易看成没有玻璃。[GPT/6.2Astra 的公开说明][entry]记录了第 512 帧六机位出片和器皿折射策略。[其静帧 04][still]用暗背景衬肩部亮边，凝露提示表面所在。下面是我们用简化几何独立重做的一种解法。

## 跟练（Blender 4.3.2，米制）

1. 打开 [cloche.blend](cloche.blend)。在右上角切换视图层，视图层属性中仅为 Clay 勾选 Use for Rendering，F12。检查顶珠和下沿是否留在画内，右侧纸袋是否与罩子分开。Clay 通过材质覆盖生成，灯光、物体和机位不动。再仅启用 Finish 重渲。
2. 选 Cloche，在修改器检查向内实体化 1.8 mm，保留底口。材质 Bell glass 的 Principled BSDF 设 Transmission Weight 1、IOR 1.46、Roughness 0.048。暂改 IOR 为 1，再恢复，比较横梁穿过圆肩处的偏折。透射反弹设为 10，避免光线穿多层玻璃时提前终止。为在低采样下看清内部，罩和顶珠关闭阴影射线可见性，未模拟真实焦散。
3. 关闭 Window strip 的渲染开关，观察左肩亮条消失的位置。恢复这盏 95 × 550 mm、6 W 的矩形灯，将它沿 X 移动 50 mm，留意高光是否盖住叶片轮廓。西北暖阳从左后方投出斜光，淡紫环境色补暗部。托盘沿 X 排木纹，暖纸袋与幼苗形成色相对照。
4. Lesson 04 用 53 mm，焦点放在中心苗上方约 115 mm 高处，光圈 f/7。改为 f/2.8 对照纸袋图案与叶尖的清晰度，再选能读出幼苗且背景不争抢注意力的一档。首版 58 mm 下沿太挤，因此重拍时缩短焦距并稍向下瞄准。原题禁止重构机位，本练习采用独立布景。

**迁移练习**　另存副本，把罩变成半磨砂罩。复制玻璃材质供罩身独用，粗糙度从 0.18 起试，保留透明顶珠。只调条灯的位置与尺寸，固定相机和曝光。交两张对照，指出哪片叶子的边界最先模糊、哪一侧亮边仍连续，并解释为什么整体提亮不能恢复透射细节。

## 实验记录与授权

在本目录运行以下命令会重建并覆盖本例工程及两图，请先另存练习。脚本在新进程中重置场景，复用 BAMS 的 materials.wood 和 mk_lib 的轮廓、棱柱、倒角、网格、圆柱函数。以 128 点旋转环连接外皮，再加独立顶珠、黄铜座、分格盘、幼苗和纸袋。同材质椭球共享网格，修改单片叶形前先将网格转成单用户。

```sh
blender -b -t 2 --factory-startup --python-exit-code 1 -P build.py
```

实际运行 Blender 4.3.2，Cycles 双线程、24 采样、未降噪，暗部及玻璃仍有颗粒。两次渲染均记录 459 个对象、53 mm、壁厚 0.0018 m。Clay 用时 23.69 秒，Finish 用时 38.08 秒。重开工程确认默认启用 Finish、禁用 Clay，相机 Lesson 04。

只读核查了[原始白模][model]。Blender 4.3.2 无法读取，改用 bpy 5.1.2 禁用脚本加载后执行 [probe.py](probe.py)。实测 21020 个场景对象、17 台相机、STILL_04 焦距 85 mm、三个 MAT_Glass_Vessel 育苗罩包围盒均为 180 × 180 × 300 mm。可用 5.1.2 复核：

```sh
blender -b -t 2 --disable-autoexec greenhouse_whitebox.blend --python-exit-code 1 -P probe.py
```

原题要求独立作答、固定场景和镜头、六张 1080p 静帧及 1440 帧巡游工程。本次协作练习只做一个 704 × 396 静态局部，叶片和远景为简化形体。未找到该题独立量化评分表，上述观察项为教学自检，不参加排名。上游 [MIT][license] © 2026 Wendystar，许可全文见本专题上级目录。原文件未检出外部库、图像或文本块，不能据此判断所有素材的第三方权利。因此仅链接上游，未打包上游模型、参赛图像或代码。

[task]: https://github.com/Wendystar0628/AI-All-Round-Bench/blob/c083134787cb132a1cf887357833838cd430ae6f/topics/审美全能/题面/白模渲染/玻璃温室与花艺工作室.md
[model]: https://github.com/Wendystar0628/AI-All-Round-Bench/blob/c083134787cb132a1cf887357833838cd430ae6f/topics/审美全能/题面/白模渲染/玻璃温室与花艺工作室/greenhouse_whitebox.blend
[entry]: https://github.com/Wendystar0628/AI-All-Round-Bench/blob/c083134787cb132a1cf887357833838cd430ae6f/archives/aesthetics/GPT/6.2Astra/玻璃温室与花艺工作室/submission/README.md
[still]: https://github.com/Wendystar0628/AI-All-Round-Bench/blob/c083134787cb132a1cf887357833838cd430ae6f/archives/aesthetics/GPT/6.2Astra/玻璃温室与花艺工作室/submission/stills/04.png
[license]: https://github.com/Wendystar0628/AI-All-Round-Bench/blob/c083134787cb132a1cf887357833838cd430ae6f/LICENSE
