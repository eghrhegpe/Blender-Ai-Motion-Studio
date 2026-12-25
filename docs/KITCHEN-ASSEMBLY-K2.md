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

### 已生成教程的实际检测（V01 → V02）

使用已交付的 97.9 秒 / 2,937 帧 V01 视频及其离线包，不重新渲染。软件解码环境下实测（非跨机器承诺）：六个成品 SHA-256 校验 0.011 s、ZIP CRC 0.022 s、ffprobe 0.134 s、整片解码 1.734 s、降采样整片黑帧扫描 4.095 s（均三次中位数）。片头、3 章末和片尾的五张实际视频帧抽取 0.905 s（两次中位）；28 步各一帧 5.240 s（一次）。图像抽取时间不包括 AI 阅读和语义判断。

- 将 SOLID 厚度改为 3.6mm、底面升高 10mm、取消盆底填充：原生 Blender 均实际执行成功，几何检查分别以外廓、中心、边界环失败（0.85–1.12 s）；改错材质颜色、把 1.2mm 标题写成 8mm 均未被几何门禁捕获。
- 对**有效编码**视频插入 19.4–19.8s 全黑段：完整解码仍通过，五图和每步各一图均未采到；整片 blackdetect 发现 19.4–19.833s。结构有效不等于教学画面无缺陷。
- 逐步抽查 V01 还发现物体模式圆环在第 2–4 步缩放、应用缩放、移动时丢失（几何检查已绿）。修正只为无面、无修改器的活动网格保存真实线边，渲染复用同一已计算的世界坐标；不是新建检测器或更改模型。真实修改前后 28 个快照对象/变换一致，双向最近顶点误差 ≤0.00000012mm、1µm 量化三角集合一致；独立重建有浮点微差，不能宣称全部序列化字节相同。

复核方法（先构建，再检查实际 MP4 和抽取指定时间，源课程几何用既有 preview）：

```bash
python studio.py preview breakfast-tray
python studio.py frames breakfast-tray --frame 255 346 439
ffprobe -v error -show_streams -show_format build/breakfast-tray/output/breakfast-tray/lesson.mp4
ffmpeg -v error -xerror -i build/breakfast-tray/output/breakfast-tray/lesson.mp4 -f null -
ffmpeg -hide_banner -i build/breakfast-tray/output/breakfast-tray/lesson.mp4 -an -vf 'scale=360:202,blackdetect=d=0.1:pix_th=0.10' -f null -
```

反馈分层：工程过程中使用原生几何检查和逐步图；最终成片应再验文件完整性、可解码、整片异常及每步画面。不能把黑帧扫描或截图通过当作完整语义/美术验收。渲染成本 75.19s 是 V01 历史实测，并非这次成品审查成本。

V02 已实际重新生成 2,937 帧视频并完整解码（有声 1.80s、静音 1.39s），ZIP 校验 0.04s。下面是两版实际编码后同帧，不是示意图。只在左侧模型视口内统计橙色像素，三帧从 0/0/24 变为 861/957/932，确认圆环恢复可见（像素颜色计数不等价于一般几何准确率）。

![V01 与 V02 的第 2–4 步实际同帧比对](media/evidence/kitchen-k2/breakfast-tray-wire-before-after.webp)

## 无头生产工具竞争实验

[同一真实水槽的 A/B/C 独立实验和复现脚本](../workbench/headless-comparison/README.md) 比较现有正式教程、直接 bpy/bmesh、Blender Replay 与 blender-mcp。发现原生建模只占很少时间；通用网格检查无法取代领域判据；后者的低成本多视角有实际价值，但当前环境未证实 MCP 传输且 Replay 无头事件覆盖不完整。保留正式教学执行链，后续按实际创作任务选择快速观察路径，不新增 DSL 或强制外部依赖。

## 创作优先：早餐茶壶

![象牙白瓷、青釉盖与胡桃木把钮的茶壶实渲染](media/evidence/kitchen-k2/teapot-hero.webp)

![实际三视角：壶盖独立抬起、空腔、出水口](media/evidence/kitchen-k2/teapot-geometry.webp)

![茶壶连同既有金属托盘、杯子、花器直接进入晨光厨房](media/evidence/kitchen-k2/breakfast-tea.webp)

本次不用教学流程限制创作。独立原生 Python 脚本复用 Goblet 截面与腔体几何知识、Mug 环形把手、Tap 曲线扫掠和 K1/K2 装配验证思想，不复制已有资产几何、不新增引擎命令或第二 DSL。Blender 4.3.2 原生 Exact Boolean 离散实体并集及差集生成壶身，四个操作数保持隐藏、可重新编辑；壶盖独立，木钮是壶盖的孩子。原生求值物体侧向外廓约 240.1 × 127.0 × 115.2mm（壶身与盖；含木钮总高约 115.92mm），设计内腔到 Z=80.96mm 的截面体积估计约 726mL，**不是实测装水容量、真实流体模拟或食品安全证明**。

- 壶身 11,169 求值顶点、10,760 面，Euler -2，非流形/边界边 0。三件可见部件的非相邻三角面相交均 0；壶身 Boolean 输出仍有 54 个面积 < 10⁻¹²m² 的微小三角面（不声称规整四边面）。独立、可选 Weld 0.1µm 试验减少至 9 个，最大双向顶点差约 0.000017mm，未应用到交付以保持渲染网格精确同源；后续低模拓扑整理可视实际出口需求做。
- 壶嘴从内腔到出口的整条中心折线在真实求值网格中零命中，最小中心线间隙约 6.43mm；关闭内孔布尔差集的实际负控命中 2 次。壶口中心射线可进入内腔，壶盖与壶身 BVH 三角表面重叠候选数为 0；壶盖抬高65mm，钮同步误差约 0.0000024mm。这里验证通道及可编辑动作，不保证任意姿态密封或倾倒行为。
- 原生建模和上述检查约 1.32s（进程内，不含构思、Blender 冷启动、后续布光）。三次低成本预览 1.54/0.94/0.86s；实际产品 Cycles 图 32.91s、餐桌图 68.44s。渲染使用 CPU 且本构建无 OIDN，存在可见噪声；未为更漂亮的数字降低画质冒称提速。
- 原 K2 真实餐桌追加原生茶壶集合，不重建茶壶。静止摆放约 1.05s，茶壶底与台面高度差 0；与其他桌面物件的世界 AABB 已分离（没有重叠候选），不等于全室或连续运动碰撞证明。放置、重开逐件实际匹配误差 0mm。产品和厨房图取自壶盖父子关系修正前闭合模型；独立重开签名证明全部可见产品网格、228 件场景可见网格及材料槽名称逐字节一致，所以修正仅影响编辑交互，不改变闭合图像。

[实测完整读数](media/evidence/kitchen-k2/teapot-report.json)。路径不是预制建模器，仅为一个可追溯创作样件。

```bash
blender -b --factory-startup -t 2 --python-exit-code 1 -P workbench/kitchen-assembly/teapot_study.py -- --out /tmp/teapot-new --preview --hero
blender -b -t 2 --python-exit-code 1 -P workbench/kitchen-assembly/audit_teapot.py -- --model /tmp/teapot-new/breakfast-teapot.blend
# 前置：已按 K2 及早餐托盘章节生成 morning-kitchen-tray.blend。
blender -b -t 2 --python-exit-code 1 -P workbench/kitchen-assembly/place_teapot.py -- --kitchen /tmp/tray-place/morning-kitchen-tray.blend --teapot /tmp/teapot-new/breakfast-teapot.blend --out /tmp/k2-tea
```

教学是可选出口。本轮没有把已有 .blend 事后转写成任意快捷键故事。真正可传承的知识是闭合外体并集、独立空腔差集、穿通扫掠、可拆盖定位与真实空间验证；未来如果有人确实要跟学，再将这些语义整理为课程。

## Arachne 静态茶壶竞争实验（独立工具，未集成）

Arachne 固定 [98fadbc](https://github.com/AvroraCL/arachne/commit/98fadbc2e0644cb3e0315d434a4040a67e03001e)，GPL-3.0-only，Linux x64 从源码构建（Rust 1.100.1 / Node 24.24.0 / Blender 4.3.2）；未复制第三方实现、未添加生产依赖。冷构建 Rust 322s。原茶壶源稿无 UV，真实 Arachne CLI `project open` 明确拒绝；先对**已求值副本**做 Blender Smart UV，再执行正式命令。

![原生、三角交换与 Arachne 重建壶盖实际对照](media/evidence/kitchen-k2/arachne-shape-comparison.webp)

- 原生壶盖有 1,440 四边面 + 2 个封盖多边形；GLB 为 3,068 三角。调用 Arachne 源码 `evaluateMesh(autoQuad)` 约 0.24s，生成独立 6,200 四边面副本（GLB 12,400 三角；其私有 face groups 保留四边面）。工具主动将副本向 X 移动 1.15 倍宽度，图中移回原位并复用源材料；对齐后双向顶点到表面最大误差 <0.00004mm。普通 Blender GLB 导入无法读回四边面语义。原始 GLB 默认导入壶身有 1,448 条边界边（法线/UV/材质拆点，不是可见洞）；merge_vertices 后 680，0.1µm 焊接后仍有 3 条非流形边（含 2 条边界）。独立新壶盖 0.1µm 焊接可恢复闭合，但不恢复原来的边环。不能使用交换网格替代原生源稿。

![Arachne 实际双图层涂装，导入贴图到 Blender 的同灯光成片](media/evidence/kitchen-k2/arachne-paint-comparison.webp)

- 真实 CLI 打开 UV 副本 0.753s，新增蓝釉底色和凸边浅色釉层分别 0.006/0.009s；1024² 颜色贴图 2.548s。原生 `.arcd` 402,528B，重开 0.642s，两个图层、颜色、遮罩保留，颜色贴图 SHA-256 逐字节相等。过期修订负控退出 4 / conflict。归档的源 GLB 二进制以及访问器、网格、节点等字段与输入一致。对原 UV 副本使用 Arachne 输出的 color/roughness 贴图在 Blender 渲染；没有调用需要工作台进程的 Arachne GLB 最终交付接口。不能将该结果外推到 VRM、动画、MToon、完整无损 `.blend` 往返或复杂美术工作。

[实测记录](media/evidence/kitchen-k2/arachne-teapot-report.json)。复现（先生成上一节茶壶，另克隆 Arachne，保持隔离）：

```bash
# Arachne: clone, checkout 98fadbc2e0644cb3e0315d434a4040a67e03001e, npm --prefix workbench/console ci --ignore-scripts
# 从 Arachne 仓库内执行 cargo build --locked --release -p arachne-cli -p arachne_paint，manifest 在 workbench/console/native-paint/Cargo.toml。
blender -b /tmp/teapot-new/breakfast-teapot.blend -t 2 --python-exit-code 1 -P workbench/kitchen-assembly/arachne_teapot_geometry.py -- /tmp/tea-exchange
node workbench/kitchen-assembly/arachne_teapot_quad.mjs /path/to/arachne /tmp/tea-exchange
blender -b /tmp/teapot-new/breakfast-teapot.blend -t 2 --python-exit-code 1 -P workbench/kitchen-assembly/arachne_teapot_roundtrip.py -- /tmp/tea-exchange
# 在临时目录，使用 Arachne 编译出的 CLI；将 ID 替换成 project open 返回的 project。
arachne --json --data-dir /tmp/tea-paint project open /tmp/tea-exchange/uv.glb --material 0
arachne --json --data-dir /tmp/tea-paint --project ID material fill --slot 'Warm ivory porcelain' --layer 'Petrol blue porcelain glaze' --color '#456B85' --roughness .28 --if-revision 0
arachne --json --data-dir /tmp/tea-paint --project ID material fill --slot 'Warm ivory porcelain' --layer 'Lighter convex glaze' --color '#AFC8CB' --roughness .36 --edge-width 2 --if-revision 1
arachne --json --data-dir /tmp/tea-paint --project ID material preview --slot 'Warm ivory porcelain' --channel color --size 1024 --output /tmp/tea-exchange/paint-color.png
arachne --json --data-dir /tmp/tea-paint --project ID material preview --slot 'Warm ivory porcelain' --channel roughness --size 1024 --output /tmp/tea-exchange/paint-roughness.png
arachne --json --data-dir /tmp/tea-paint --project ID project save --output /tmp/tea-exchange/teapot-paint.arcd
```

决策：Arachne 已适合独立静态涂装和高层非破坏性编辑参考；优先把贴图结果挂回源资产或专用 UV 副本，而不是替换主资产和教学引擎。仅当有真实作品需要时重复使用，不建立额外的适配平台。

### 壶身四边面：从拒绝到可回挂（2026-12-24 补充）

上一轮只有壶盖跑通，壶身 UV 副本被 `autoQuad` 拒绝，报「选区含非流形边或相反的面绕序」。这次定位了原因并跑通整件身体。

- **根因不是绕序翻转**。按 Arachne 的 `editVertexIds` 位置合并后实测：同向共享边 0 条、被 3 个以上面共享的边 0 条、边界 384 条（两种材质各自的接缝）。真正触发 `boundary()` 的是 28 个退化三角形——布尔结果里有 46 个面积 < 10⁻¹² m² 的薄片，float32 写进 GLB 后其中 28 个三角的三个角落到同一顶点 id，被 `previous[0].id===a.id` 判成非流形或反向绕序。
- **修复只删这些零面积面**，跑在已求值副本上，源 `.blend` 和源网格都没改：46 个面被删，顶点数 11,169 不变，最小面面积从 0 升到 1.05×10⁻¹² m²，双向最近点表面误差 0。
- `autoQuad` 还要求节点只有单材质。1,152 个青釉面（占 4.46% 面积）并入同一材质槽后导出；回挂时按最近源三角面恢复，恢复出的青釉面积比 4.46% 与源一致。
- 22,296 三角 → 44,906 四边面，`evaluateMesh` 1.413 s。输入 GLB 的 SHA-256 前后一致（`f9e47cfd…`）。
- 普通 glTF 导入只拿得回 89,744 个三角，四边语义读不回。**不要自己在 Python 里按 face groups 重推环**——第一版这么做，44,906 组里丢了 88 组（顶点量化规则与 Arachne 的 `editVertexIds` 不一致，边界边数判错，环断）。改用 Arachne 自己的 `loadPart` 导出它解析好的面拓扑（`arachne_body_faces.mjs`），Blender 按这份索引建面：**44,906 个面，100% 四边**，退化面 0，非流形边 0，边界边 76；表面误差 源→四边 1.86×10⁻⁵ mm、四边→源 0.0146 mm。
- **仍未做**：边界 76 条来自 UV 副本自身的 38 条接缝，不是新洞，但没做缝合；GLB 最终交付接口（要工作台进程）、动画/VRM 都没碰。

### 贴图往返：UV 能沿用，面内插值有偏差（2026-12-24 补充，修正上一版）

上一版写的是「autoQuad 输出 UV 重叠 10 倍、不能直接用」——那是我的 bug：导出面表时按 3D 顶点 id 去重，把 UV 接缝两侧的角点压成了同一个 UV。改成按（顶点 id, UV）去重后结论反过来了：

- 输出 UV 面积和 **0.4511**，与输入完全一致；512² 光栅重叠 **0%**；UV 岛 49 个，展开规整。
- 逐角点比对：44,716 个角点能按位置匹配回输入，UV 差 ≤3×10⁻⁸；其余 134,908 个角点是四边化插入的新点。
- 真正的缺陷在面内：每面最大内角误差中位 2.14°、P90 15.11°、P95 19.16°、最大 50.05°；>10° 的面占 **19.0%**，>20° 占 4.16%。四边形双线性插值顶替了三角形线性插值，曲率大和 UV 岛边界处偏得最多。
- 视觉上就是棋盘和 UV 渐变在面内出现马赛克；纯色底涂看不出来。
- 涂装往返：CLI（cargo 1.100.1，release 6m55s）打开四边网格 `generatedUV false`，两层 fill 0.006/0.009 s，1024² color 预览 3.25 s。米白底涂均匀、没有条纹；青色 edge-wear 仍只在壶口和壶底成碎点，没成带。
- **结论更正**：UV 可以直接沿用，不必重展；细节纹理受那 19% 面的插值偏差影响；edge-wear 遮罩要按四边密度重做。

![autoQuad 输出的 UV 展开：49 个岛，0% 重叠](media/evidence/kitchen-k2/arachne-quad-uv-layout.webp)

![同一 UV 贴 8×8 棋盘，面内出现马赛克（与 19% 面 >10° 的内角误差一致）](media/evidence/kitchen-k2/arachne-quad-checker.webp)

![Arachne 两层纯色涂装贴回四边网格的实际渲染](media/evidence/kitchen-k2/arachne-quad-paint.webp)

[读数](media/evidence/kitchen-k2/arachne-quad-uv-paint.json)。用 Blender Smart UV 重展也能做（44,906 面 80.8 ms，重叠 0.006%，91% 内部边 UV 连续），但既然原 UV 面积与输入一致，重展不是必需。

### 那 19% 偏差面长在哪（2026-12-25 补充）

按几种维度切开同一批面，看误差跟什么走：

| 切法 | 分组 | 面数 | 平均误差 | >10° 占比 |
| --- | --- | --- | --- | --- |
| 非平面度（Q1 最平 → Q5 最不平） | Q1 | 8,982 | 1.61° | **1.64%** |
| | Q5 | 8,981 | 6.09° | **25.83%** |
| UV 岛边界 | 是 | 7,791 | 7.01° | 29.46% |
| | 否 | 37,115 | 4.56° | 16.82% |
| 区域 | 壶嘴 | 6,302 | 5.88° | 25.20% |
| | 壶身 | 26,286 | 5.48° | 21.33% |
| | 把手 | 5,368 | 3.59° | 10.39% |
| | 底 | 6,950 | 3.35° | 11.31% |
| 曲率 | <10° | 38,415 | 5.19° | 20.03% |
| | 10–30° | 5,687 | 3.75° | 12.73% |

- **非平面度是主因**：最平的四分之一只有 1.64% 超 10°，最不平的四分之一到 25.83%。双线性 UV 插值要求四边形共面，四边面一旦翘曲，面内 UV 就跟三角形插值对不上。
- UV 岛边界比内部差 13 个点；壶嘴（弯曲 + 岛多）最差，把手、底部最好。
- 曲率不是主因：曲率大的面反而好于平坦面——真正相关的是"这个四边面自己平不平"，不是周边弯不弯。
- 线性相关系数很低（非平面度 0.015、曲率 −0.036），说明是阈值型关系：过了某个翘曲量才开始崩，不是均摊到每个面。

![面内 UV 角度误差热力图：蓝 <2°、青 2–5°、绿 5–10°、黄 10–20°、红 >20°](media/evidence/kitchen-k2/arachne-quad-uv-error.webp)

误差在图上呈条带：壶身中部的环带和壶嘴的纵向条。直觉上"把这些翘曲面退回三角、或细分成更小的面"能压下去，实测三种修法都失败，见下一节。

### 退三角、细分、重展 UV 都没用（2026-12-25 补充）

拿 8,539 个误差 >10° 的面做三种修复，度量口径不变（每面 3D 内角与 UV 内角的偏差）：

| 方案 | 面数 | 构成 | p50 | >10° 占比 |
| --- | --- | --- | --- | --- |
| 原始 | 44,906 | 100% 四边 | 2.14° | 19.02% |
| 退三角 | 53,445 | 36,367 四边 + 17,078 三角 | 3.14° | **31.55%** |
| 细分（cuts=1, grid_fill） | 70,933 | 68,744 四边 + 1,825 五边 + 359 三角 + 5 六边 | 8.71° | **47.76%** |
| Smart UV 重展 | 44,906 | 100% 四边 | 2.15° | 18.93% |

三角化本应让面内 UV 变成仿射、误差归零，实测反而升到 31.55%。bmesh 诊断确认 UV 层没丢（`['UVMap']`，三角角点的 UV 仍取原四边角点），所以不是插值丢数据，而是**角点 UV 与 3D 角点本身不构成相似形**：三角化只是把"四边形双线性的偏差"换成"沿对角线的偏差"，面数还涨了 19%。细分同理，`grid_fill` 还在部分区域退化成 1,825 个五边面和 5 个六边面，拓扑更脏。

Smart UV 重展几乎没有变化（19.02% → 18.93%，66ms），说明这 19% 不是"UV 排布排得不好"，而是平面展开对翘曲面固有的角度畸变——换任何展开算法都消不掉。

![Arachne UV 与 Smart UV 重展的 8×8 棋盘对照，右侧为局部放大 3 倍：两者都是大块棋盘加面内噪点](media/evidence/kitchen-k2/arachne-quad-checker-vs-rewrap.webp)

棋盘对照也印证这点：Arachne 的 UV 和重展后的 UV 观感一样，都是大块棋盘 + 面内细碎噪点，纹理尺度逐面跳变。也就是说，这套四边网格能承载大色块涂装（上一层里的米白底涂是均匀的），但承载不了棋盘、edge-wear 细线这类高频细节。

到此的判断是：UV 侧的误差不是可修的 bug。**这个判断在当天晚些时候被推翻，见下一节。**

### 复核：19% 是度量选错，四边化没有引入额外畸变（2026-12-25 晚）

前面两节用的指标是"每个多边形的最大内角误差"（3D 内角对 UV 内角）。这个指标有两个硬伤：

1. 三角化、细分会改变统计对象本身。一个坏四边面切成四个坏面，占比就从 19% 涨到 31%，即使实际表面畸变一点没变。
2. 对非平面四边面，3D 内角之和本来就不等于 360°，平面 UV 展开无论多准都无法同时保住三个内角。这个量必然非零，它测的是"面平不平"，不是"纹理变形多少"。

换成渲染器真正看到的度量：按 Blender 实际绘制的三角面（`loop_triangles`）展开，对每个三角算 UV 雅可比 \(J=\partial(u,v)/\partial(x,y)\)，SVD 后取 \(K=\sigma_{\max}/\sigma_{\min}\)，按 3D 面积加权。\(K=1\) 表示没有方向性拉伸。

| 网格 | 渲染三角 | K 均值 | K p50 | K p95 | K p99 | K>2 面积占比 |
| --- | --- | --- | --- | --- | --- | --- |
| 源 Smart UV 副本 | 22,287 | 1.20 | 1.166 | 1.492 | 1.62 | 0% |
| Arachne 四边 44,906 | 89,687 | 1.20 | 1.166 | 1.492 | 1.62 | 0% |
| Arachne 四边 60,008 | 120,016 | 1.20 | 1.166 | 1.492 | 1.62 | 0% |

按源面重心投影到四边表面配对（22,262 对、22,268 对）：K 中位差 0.000，绝对差 p95 0.001，比值 p90 1.00。

结论变了：**四边化没有引入任何额外 UV 拉伸**，UV 映射与源副本逐点等价。19% 是那个指标不适用于非平面四边面的读数，不是资产缺陷。K 均值 1.20 是茶壶曲面在 Smart UV 下的固有各向异性，跟四边化无关，也跟"面尺寸限制"无关——所以上一节"限制面尺寸能压误差"的推论同样作废。

### 几何与 UV 分域重建：76 条边界边是拆点造出来的（2026-12-25 晚）

Arachne 的 `c.id` 来自 `editVertexIds(pos)`，是按位置量化合并后的**几何顶点身份**；Blender 导出 GLB 时因 UV 接缝复制出的重复顶点会被它合回去。之前导出面表用 `id|uv` 当键，等于给每个 UV 接缝再造一个几何顶点，把真实边界放大了两个数量级。

现在面表分成两个域：`vertices`（按 id，一份几何顶点）+ `faces[].indices` + `faces[].corner_uvs`（每面角点 UV）。Blender 侧 `from_pydata` 建几何、逐 loop 赋 UV。

| 网格 | 几何顶点 | 边界边（分域） | 边界边（旧 id+uv） | 非流形 | 青釉 precision / recall |
| --- | --- | --- | --- | --- | --- |
| 44,906 | 44,932 | **76** | 8,260 | 0 | 100% / 100% |
| 60,008 | 60,084 | **190** | 9,354 | 0 | 100% / 100% |

分域后边界边数与 Arachne 内部 `boundary()` 完全一致（76、190），UV 接缝改由 8,028 个角点、4,061 个顶点承载。76 条的来源也清楚了：源 GLB 38 条边界，四边化在边界上插中点，一条拆成两条。

材质恢复补了空间验证：面积比 4.46% 相同只能证明总量对，按源面重心投影比对材质标签，青釉区 precision 100%、recall 100%，说明位置也对。

### GLB 交付通路（2026-12-25 晚）

Arachne 导出的 `n0p0-quad.glb` 走普通 glTF 导入：K 分布与内部一致（1.20 / 1.166 / 1.433 / 1.492 / 1.62），UV 无损；但四边面在 GLB 里退化成三角（89,691 个），glTF 本身不表达 n-gon。要拿到四边拓扑只能走面表重建这条内部通路。

### GLB 单文件往返：面组和顶点组都写在 GLB 里（2026-12-25 晚）

上面那节说"GLB 交付会丢掉四边拓扑"，这只对普通 glTF 导入成立。Arachne 自己把两份信息写进了 GLB：

- `primitives[].extras.arachneFaceGroups`：每个三角属于哪个多边形（89,812 项，值形如 `[0,0,2,2,4,4,...]`）
- `accessors[POSITION].extras.arachneVertexGroups`：每个 accessor 顶点属于哪个几何顶点（179,624 项）

Blender 的 glTF 导入器会丢掉 primitive extras，所以直接导入只能拿回三角。`arachne_glb_quads.py` 自己解析 GLB，按面组把三角拼回多边形，按顶点组恢复几何身份，全程不依赖外部 JSON，也不需要 Node。

顶点身份这里有个坑，值得记下来：`loadPart` 里 `const ids = weld || useAccessorIds ? null : editVertexIds(pos)`——**有 weld 表时用的是 weld 表，不是位置哈希**。我先按位置 float32 位模式合并，结果比 Arachne 多合并 49 个顶点，48 个四边面塌成三角（四个角里两个坐标相同）。改用 `arachneVertexGroups` 后完全对齐。

| 网格 | 面数 | 四边率 | 顶点 | 边界边 | 非流形 | 退化 |
| --- | --- | --- | --- | --- | --- | --- |
| 44,906 | 44,906 | 100% | 44,932 | 76 | 0 | 0 |
| 60,008 | 60,008 | 100% | 60,084 | 190 | 0 | 0 |

这两行与面表重建那节逐项相同，说明两条路等价：一条要 Node + JSON 面表，一条只要 GLB 本身。

UV 同样对得上（44,906 档配对 22,268 对、60,008 档 22,262 对）：中位差 0.000、绝对差 p95 0.001、比值 p90 1.00；60,008 档相关系数 1.0。

注意 `arachne_uv_stretch.py` 比较前要先 AABB 对齐（`--align`）：`autoQuad` 把四边副本摆在源网格旁边，不对齐时最近点全错，会读出"中位差 −0.132"这种假差异。

```bash
# 一份 GLB 在手，重建四边并验收（不需要 Arachne 源码或 Node）
blender -b --factory-startup -P workbench/kitchen-assembly/arachne_glb_quads.py -- \
    n0p0-quad.glb /tmp/quads/arachne-quads.blend
blender -b /tmp/quads/arachne-quads.blend -P workbench/kitchen-assembly/arachne_uv_stretch.py -- \
    /tmp/quads "Arachne quads from GLB" body-export.glb --align
```

### 第三件资产：一件上衣（2026-12-25 晚）

茶壶是硬表面、有边界、有材质接缝。拿衣服再试一次，用的是项目里 `collar-knowledge-assets.blend` 的 `Tops`：闭合曲面、2,066 三角、自带 UV、单材质。

`arachne_asset_export.py` 是这次新写的通用导出（对象名当参数，已有 UV 就不再重展，只按面积阈值删薄片，输出仍叫 `body-export.glb` 以便复用后面的脚本）。

| 步骤 | 读数 |
| --- | --- |
| 导出 | 2,066 三角，未删薄片（最小面 1.5e-6 m²），UV 保留原样，表面误差 0.0 / 0.0 mm |
| autoQuad | 2,066 → **4,302 四边（100%）**，边界 0（闭合曲面），198ms |
| GLB 重建 | 4,302 面、4,304 顶点、边界 0、非流形 0、退化 0、UV 冲突 0 |
| UV 拉伸 | 源 K p50 1.172 / p90 3.545 / p95 4.382；四边 p50 1.166 / p90 3.567 / p95 4.382 |

UV 分布对得上，所以四边化没有额外拉伸。但这件衣服的原 UV 本身就不平（17.6% 面积 K>2，峰值 21），和茶壶的 1.20 不是一个量级——这是原资产 UV 的问题，不是交换引入的。

**早先这节写的是"输出相对源是 Z 镜像"，依据是包围盒一致、平移重合 0%、Z 取反重合 21%。这个归因是错的，已撤回。** 理由和复核过程见下一节。位置重合率本身不可靠：`autoQuad` 会移动顶点，茶壶也只有 24.8% 的顶点位置与源重合；包围盒在反射下不变是反射的性质，不能当证据。

- `autoQuad` 会**移动顶点**，所以"按位置核对 UV 身份"这个思路不成立，UV 保真只能靠 K 分布来验。
- 朝向必须校验，但校验要在世界坐标下做（源对象可能带旋转），而且不能拿位置重合率当判据。

### 修正后的判断

- 拓扑、UV、材质三方面，四边化都没有造成损失，之前的"19% 面内偏差"和"三种修复都失败"两节请以本节为准。
- GLB 交付本身能带四边拓扑：面组和顶点组都在 GLB 的 extras 里，`arachne_glb_quads.py` 能单文件恢复，只是要走自解析而不是普通 glTF 导入。
- 恢复后的网格在世界坐标下与源一致：三件资产都不需要朝向修正，"上衣被镜像"是上一轮比较方法的错（见下一节）。换资产时仍要跑一遍空间检查，但检查必须应用源节点变换，不能比位置重合率。
- 60,008 面这一档需要先把 1e-12 级薄片清到 1e-10 再喂给 `targetFaces`，否则 `refine` 阶段报"选区包含退化面"。

修复探针脚本在 `workbench/kitchen-assembly/arachne_body_uv_repair_probe.py`，读数在 `docs/media/evidence/kitchen-k2/arachne-quad-uv-repair.json`。

UV 与涂装的复现（接上一节，`body-quad.blend` 由 `arachne_body_quad_rebuild.py` 产出）：

```bash
blender -b /tmp/tea-quad-groups/body-quad.blend -t 4 -P workbench/kitchen-assembly/arachne_body_uv_quality.py -- /tmp/tea-uv
blender -b /tmp/tea-quad-groups/body-quad.blend -t 4 -P workbench/kitchen-assembly/arachne_body_export_quad.py -- /tmp/tea-quad2/quad.glb
arachne --json --data-dir /tmp/arc-body2 project open /tmp/tea-quad2/quad.glb --material 0
arachne --json --data-dir /tmp/arc-body2 --project ID material fill --slot '材质 1' --layer 'Base glaze' --color '#E8E2D6' --roughness .38 --if-revision 0
arachne --json --data-dir /tmp/arc-body2 --project ID material fill --slot '材质 1' --layer 'Blue rim band' --color '#456B85' --edge-width 3 --if-revision 1
arachne --json --data-dir /tmp/arc-body2 --project ID material preview --slot '材质 1' --channel color --size 1024 --output /tmp/tea-quad2/quad-color.png
```

```bash
# 前置：/tmp/teapot-new/breakfast-teapot.blend（teapot_study.py --preview）
# Arachne 侧（本轮用 Blender 5.2.5 + Node 24.24.0 实测，顶点数与原记录一致）：
#   git clone https://github.com/AvroraCL/arachne && cd arachne
#   git checkout 98fadbc2e0644cb3e0315d434a4040a67e03001e
#   npm --prefix workbench/console ci --ignore-scripts
blender -b /tmp/teapot-new/breakfast-teapot.blend -t 4 -P workbench/kitchen-assembly/arachne_body_export.py -- /tmp/tea-single --single
node workbench/kitchen-assembly/arachne_body_quad.mjs /path/to/arachne /tmp/tea-single
node workbench/kitchen-assembly/arachne_body_faces.mjs /path/to/arachne /tmp/tea-single/n0p0-quad.glb 1 /tmp/tea-single/quad-faces.json
blender -b /tmp/teapot-new/breakfast-teapot.blend -t 4 -P workbench/kitchen-assembly/arachne_body_quad_rebuild.py -- /tmp/tea-single/quad-faces.json /tmp/tea-quad-groups
# 普通 glTF 导入路径（只拿得回三角，用于对照）：
blender -b /tmp/teapot-new/breakfast-teapot.blend -t 4 -P workbench/kitchen-assembly/arachne_body_import_check.py -- /tmp/tea-single/n0p0-quad.glb /tmp/tea-check
```

这些脚本都只读源 `.blend`、写 `/tmp`，没有把 Arachne 加进依赖，也没改引擎。`arachne_body_export.py` 的 `--single` 是 Arachne 单材质要求导致的交换副本处理，去掉它就能复现被拒绝的原始状态。

[实测记录](media/evidence/kitchen-k2/arachne-body-quad.json) 含导出、autoQuad、face-group 重建与普通导入路径四段读数。

### 镜像异常结案：责任在比较层，不在 Arachne（2026-12-25 深夜）

上一节把上衣的"空间对应异常"判成 Z 镜像。这个结论撤回了。按审核意见做了四组独立检查，结论是 `autoQuad` 输出在世界坐标下与源一致，问题出在**比较时没有应用源对象的节点变换**。

先看节点数据，这是整件事的起点：

| 资产 | 源 mesh 节点 | 四边 mesh 节点 |
| --- | --- | --- |
| 茶壶 | 无变换 | 无变换 |
| 上衣 `Tops` | `rotation [0, -1, 0, 7.5e-8]`（绕 Y 180°） | 无变换 |
| 身体 `Body` | `rotation [0, -1, 0, 7.5e-8]` | 无变换 |

上衣和身体来自同一个 `.blend`，两个对象都带 180° 绕 Y 的世界旋转。Arachne 读 GLB 时把节点变换烘进顶点，写回的网格是**世界坐标**；源 mesh 的 accessor 里是**局部坐标**。上一轮的比较脚本直接拿两边 accessor 比，等于凭空插入一个 180° 旋转，再叠加"衣服左右近似对称"，就表现成"平移重合 0%、Z 取反重合 21%"。

同一批数据在两种帧里比较，差别是压倒性的（双向曲面距离，采样点为三角重心，mm）：

| 资产 | 比较帧 | identity p50 / p95 / max | Z 反射 p50 / p95 / max |
| --- | --- | --- | --- |
| 茶壶 | 局部＝世界 | 0.000 / 0.0002 / 0.0055 | 0.000 / 0.0002 / 0.0055 |
| 上衣 | 局部 | 13.84 / 39.45 / 56.16 | 0.17 / 1.25 / 17.86 |
| 上衣 | **世界** | **0.11 / 0.60 / 1.52** | 13.83 / 39.44 / 55.08 |
| 身体 | 局部 | 11.39 / 78.20 / 126.61 | 0.066 / 0.42 / 1.13 |
| 身体 | **世界** | **0.065 / 0.42 / 1.13** | 11.39 / 78.20 / 126.61 |

两件服饰的 Z 反射一列在局部帧里反而很低，低到和世界帧的 identity 一个量级，原因不难拆：180° 绕 Y 旋转等于 `(x, z) → (-x, -z)`，只翻 z 再按质心对齐，剩下的差就是一个 x 翻转。身体左右对称，x 翻转几乎不改变距离（0.066 vs 0.065）；上衣不那么对称，就差出 50%（0.17 vs 0.11）。**上一轮判成镜像的读数，就是这两件事叠出来的**，这也是它不能算证据的原因。

有符号体积 `V = 1/6 Σ p0·(p1×p2)` 在 identity 帧下三件资产符号与量级都对得上：

| 资产 | 源 V (m³) | 四边 V (m³) | 差 |
| --- | --- | --- | --- |
| 茶壶 | 2.0412e-4 | 2.0412e-4 | 0 |
| 上衣 | 1.7473e-2 | 1.7469e-2 | −0.022% |
| 身体 | 3.2689e-2 | 3.2684e-2 | −0.015% |

Z 反射帧下 V 翻号是反射的必然结果，不能拿来当绕向证据，两件事分开看。

**责任层定位结论**：Arachne 输出（世界坐标）正确；`arachne_glb_quads.py` 的固定轴转换 `(x, -z, y)` 行列式为 +1，是旋转不是镜像；错的是上一轮把局部坐标和世界坐标放在一起比。给恢复脚本加了 `--align-to-source`，读源节点世界矩阵求逆，把结果落回源对象局部空间，重建出的网格可以直接替换源对象而不带一层旋转。

### 面组拼接改成硬校验，不再静默降级

之前 `nxt[a] = b` 会覆盖同一顶点的多条出边，环拼不成就退回"按三角形顺序去重"的兜底。那种兜底会把一个拓扑上说不清的面组变成一个看着正常的面，正是这轮要消掉的东西。

现在的判据（`arachne_glb_quads.py`）：同一方向被两个三角使用、三角形有重复角、两个三角没有恰好共享一条边、共享边数量不是 1、边界边数不是 4（针对两三角组）、某顶点多条出边或多条入边、边界顶点出入不配套、环走不通、环边数对不上、环内顶点重复、3D 上边界自交，任一条成立就**拒绝拼接**并归入自己的失败类，不建面。

两个实现细节值得记下来：

- 自交检测必须做在 3D。先写成"投到环自己的平面再判线段相交"，结果茶壶 16 个非平面四边面被误拒——第四个角投影到对角线另一侧是这里的正常形状，不是缺陷。改成直接算两条线段在 3D 的最短距离，误拒清零。
- 有 48 个四边面的两个角在 float32 下坐标完全相同，但 `arachneVertexGroups` 明确把它们当作两个顶点。按坐标合并就等于又用位置猜拓扑，所以保留四个角、记为 `coincident_corners_collapsed`，只报警不修改。

负控在 `tests/test_arachne_glb_quads_negative.py`：在一个合成 GLB 里放 1 个合法四边形和 3 个坏组（同向共享边、无共享边、自交），断言只有合法组被建面、三个坏组各自归到自己的类。`python3 tests/test_arachne_glb_quads_negative.py` 通过。

### 边界逐边核对：38→76 不再是推论

上一轮说"源边界边被插中点拆成两段"只是推论。按审核意见改成不比顶点身份、只比边界拓扑和曲线几何，三件资产一起过：

| 资产 | 源边界 | 输出边界 | 连通分量 | 闭环 | 总长度 (m) | 双向距离 max |
| --- | --- | --- | --- | --- | --- | --- |
| 茶壶 | 38 | 76 | 10 → 10 | 10 → 10 | 0.046725 = 0.046725 | 0.0000 mm |
| 身体 | 142 | 284 | 8 → 8 | 6 → 6 | 2.046414 = 2.046414 | 0.0169 mm |
| 上衣 | 0 | 0 | — | — | — | 闭合，另验曲面距离 |

茶壶源最短边 0.001042 m 对输出的 0.000521 m，正好一半，加上总长一位不差、双向距离为 0，中点拆分这件事可以关掉了。身体同理：分量、闭环、端点（都是 0）全部一致；方向一致性在源和输出上同为 false（源本身就有一处边界不满足一入一出），说明输出如实保持了源的状态，没有额外修补。

上衣是闭合曲面，0 边界只能证明输出闭合，朝向靠上面的有符号体积和曲面距离判，不能靠边界数。

### 三件资产的统一四层基准

新脚本 `workbench/kitchen-assembly/arachne_roundtrip_audit.py`，同一套逻辑跑茶壶、身体、上衣，一份 JSON 出四层读数。

第一层，拓扑合法性（必须成立）：

| 资产 | 源三角 | 重建面 | 四边率 | 边界 | 非流形 | 拒收 | 退化四边 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 茶壶 | 22,296 | 44,906 | 100% | 76 | 0 | 0 | 48 |
| 身体 | 7,732 | 15,960 | 100% | 284 | 0 | 0 | 0 |
| 上衣 | 2,066 | 4,302 | 100% | 0 | 0 | 0 | 0 |

第二层，空间正确性：见上面的世界帧距离表和体积表。三件资产在世界帧 identity 下双向距离 max 不超过 1.52 mm，绕向一致。

第三层，属性正确性（UV 用渲染三角雅可比奇异值比 K，面积加权）：

| 资产 | 源 K p50 / p95 / K>2 面积 | 四边 K p50 / p95 / K>2 面积 | UV 值覆盖率 |
| --- | --- | --- | --- |
| 茶壶 | 1.166 / 1.492 / 0% | 1.166 / 1.492 / 0% | 100% |
| 上衣 | 1.172 / 4.382 / 17.61% | 1.166 / 4.382 / 17.42% | 100% |
| 身体 | 1.242 / 1.927 / 3.71% | 1.234 / 1.915 / 3.26% | 100% |

身体的 K 均值从 1.328 升到 1.569，但 p50、p90、p95、p99 全部略降（p99 2.435 → 2.317）。两个方向不一致，我不把它解释成改善或恶化：均值被小面积三角拉起，分位数说明最差的那一端没变坏。这一条留作"当前数据不能证明"，等有更细的面积分层统计再说。

第四层，真实资产回归：三件都过，但三件结构不同（有边界硬表面、有边界人体、闭合服饰），所以"通过"的意思是各自的结构约束都成立，不是三件读数相同。

性质分档，按这一轮实际能证明的程度：

| 性质 | 判定标准 | 当前结论 |
| --- | --- | --- |
| 四边面合法 | 面组闭环、无重角、无自交 | 必须成立，三件全过 |
| 非流形边 | 输出不得多于源 | 必须成立，三件全 0 |
| 边界拓扑 | 分量 / 闭环 / 端点一致 | 必须成立，三件全过 |
| 边界曲线 | 总长与双向距离 | 允许容差，max ≤ 0.0169 mm |
| 曲面位置 | 世界帧双向距离 | 允许容差，max ≤ 1.52 mm |
| 面绕向 | 闭合曲面体积同号 | 必须成立，三件同号 |
| UV 拉伸 | K 分位数对照 | 允许误差，三件无明显劣化 |
| UV 身份 | 顶点位置不变 | **不能证明**，autoQuad 会移动顶点 |
| 均值型 K 指标 | 均值不变 | **不能证明**，身体均值升、分位数降 |

### 复现

```bash
# 三件资产各跑一次审计（GLB 里同时含源 mesh 与四边 mesh）
blender -b --factory-startup -P workbench/kitchen-assembly/arachne_roundtrip_audit.py -- \
  /home/user/arachne-lab/work/quad-run/n0p0-quad.glb /home/user/arachne-lab/work/quad-run
blender -b --factory-startup -P workbench/kitchen-assembly/arachne_roundtrip_audit.py -- \
  /home/user/arachne-lab/work/tops/n0p0-quad.glb /home/user/arachne-lab/work/tops
blender -b --factory-startup -P workbench/kitchen-assembly/arachne_roundtrip_audit.py -- \
  /home/user/arachne-lab/work/body-asset/n0p0-quad.glb /home/user/arachne-lab/work/body-asset

# 硬校验重建，落到源对象局部空间
blender -b --factory-startup -P workbench/kitchen-assembly/arachne_glb_quads.py -- \
  /home/user/arachne-lab/work/tops/n0p0-quad.glb /home/user/arachne-lab/work/tops/quads.blend --align-to-source

# 负控
python3 tests/test_arachne_glb_quads_negative.py
```

第三件资产的源在 `/home/user/motion-studio-sockboots/build/collar-knowledge/collar-knowledge-assets.blend`，对象 `Body`：

```bash
blender -b <该 blend> -P workbench/kitchen-assembly/arachne_asset_export.py -- Body <outdir> --single
node workbench/kitchen-assembly/arachne_body_quad.mjs <arachne-root> <outdir>
```

`arachne_asset_export.py` 两处按审核意见改了：删掉恒真的 `keep_uv = '--keep-uv' in args or True` 和文档里的 `--keep-uv`；`surface_error_mm` 改名 `export_prep_surface_error_mm` 并显式标注 `scope: export preparation only`，它只覆盖导出准备阶段（清理前后），不覆盖 autoQuad 和 GLB 重建。
### 第四到第六件资产：裙子、领片、靴子（2026-12-26 凌晨）

上一轮只跑了三件。要判断这套基准是不是只在特定形状上成立，又补了三件，覆盖它没覆盖到的结构：裙子有大量边界和褶皱，领片小而闭合、面数少，靴子是唯一一件原本没有 UV、还带三个材质的。

| 资产 | 结构 | 源三角 | 四边 | 四边率 | 边界 | 非流形 | 拒收 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 裙 `Skirt` | 开放、1 条闭环边界、褶皱 | 700 | 1,468 | 100% | 120 | 0 | 0 |
| 领片 `Collar_HumanRoute` | 闭合、原来 144 四边面 | 288 | **144** | 100% | 0 | 0 | 0 |
| 靴 `Boot_R` | 闭合、3 材质、原无 UV | 2,956 | 6,198 | 100% | 0 | 0 | 0 |

领片这一行值得单独看一眼：原资产本来就是 144 个四边面，导出成 288 个三角，Arachne 处理完又回到 144。这是六件资产里唯一面数完全回到原始值的，也是"恢复拓扑身份"最直接的一次验证。

空间和属性（世界帧 identity，双向曲面距离 mm）：

| 资产 | p50 / p95 / max | 有符号体积 | K p50 源 → 四边 |
| --- | --- | --- | --- |
| 裙 | 0.114 / 0.497 / 1.309 | 0.039102 → 0.039065（−0.096%） | 1.732 → 1.741 |
| 领片 | 0.000 / 0.0001 / 0.0001 | 1.6753e-5 → 1.6753e-5（0） | 1.073 → 1.073 |
| 靴 | 0.015 / 0.161 / 0.534 | 3.08435e-4 → 3.08271e-4（−0.053%） | 1.070 → 1.071 |

裙子的边界：60 → 120 条，1 个连通分量、1 个闭环、无端点，总长 1.248491 m 两边完全相等，双向距离 0.0183 mm。这条边界长 1.25 m、围着整圈裙摆，是所有资产里最长的一条，中点拆分在这里同样成立。

靴子的材质从 3 个合并成 1 个（`--single`），所以**材质归属在靴子上不能证明**：合并是为了满足 Arachne 的单材质要求，回挂时没有按源面恢复标签。前五件资产都是单材质，没有这个问题，靴子是第一个暴露它的。这条要记进"不能证明"一栏，不能因为其它读数漂亮就当成材质也过了。

另外靴子的节点旋转是 `[0, 1, 0, 7.5e-8]`，方向和上衣、身体、裙子那三件的 `[0, -1, 0, 7.5e-8]` 相反。六件资产里五件带 180° 旋转，全部靠世界帧比较才对上；这说明"必须在世界帧比较"不是某一件资产的特殊情况。

### 有 UV 层不等于 UV 有意义

领片第一次跑的时候 K 全是 `None`。查下来是 `Collar_HumanRoute` 的 UVMap 里每一个 loop 都在 `(0, 0)`，唯一值只有 1 个。导出脚本当时的判据是 `len(mesh.uv_layers) > 0`，于是把这层恒定的 UV 原样交给 Arachne，Arachne 又原样带回来，整条链路的 UV 都没有信息量，但报告上"有 UV、未重展"，看着是正常的。

改法：导出前数 UV 唯一值，`<= 2` 就当作没有 UV，走 Smart UV 投影，报告里分开写 `had_uv` 和 `uv_unique_values_before`。领片重展后 UV 唯一值 320，K 1.135 / p50 1.073，源和四边完全一致。

审计这边同步改了：K 算不出来时不再返回 `None`，而是给 `{'tris': 0, 'note': 'no triangle had an invertible uv jacobian'}`，并加 `uv_degenerate_src` / `uv_degenerate_quad` 两个布尔。这样"UV 退化"和"UV 正常但拉伸偏大"在报告里能分开，不会被同一个空值盖住。

这两处都是读数据时看出来的，不是推测：唯一值 1、K 全空、重展后唯一值 320，三个数能互相印证。

### 六件资产汇总

| 资产 | 源三角 | 四边 | 四边率 | 边界 | 非流形 | 世界帧 max | 体积差 | 材质 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 茶壶 | 22,296 | 44,906 | 100% | 76 | 0 | 0.0055 mm | 0 | 单 |
| 上衣 | 2,066 | 4,302 | 100% | 0 | 0 | 1.52 mm | −0.022% | 单，100%→100% |
| 身体 | 7,732 | 15,960 | 100% | 284 | 0 | 1.21 mm | −0.015% | 单，100%→100% |
| 裙 | 700 | 1,468 | 100% | 120 | 0 | 1.36 mm | −0.096% | 单，100%→100% |
| 领片 | 288 | 144 | 100% | 0 | 0 | 0.0001 mm | 0 | 单，100%→100% |
| 靴 | 2,956 | 6,198 | 100% | 0 | 0 | 0.81 mm | −0.053% | 3 材质，面积误差 ≤0.01 个百分点 |

六件的四边率、非流形、拒收都是同一个结果，边界数一律是源的 2 倍或同为 0，这是中点拆分的直接后果。世界帧最大偏差 1.52 mm 出现在上衣，六件的体积差都在 0.1% 以内且同号。

性质表补两条：

| 性质 | 判定标准 | 当前结论 |
| --- | --- | --- |
| UV 层有信息 | 唯一值 > 2 且 K 可算 | 必须成立；领片原本不成立，重展后成立 |
| 多材质归属 | 面积占比逐材质对照，混合面组必须报出来 | 成立；靴子 Leather 76.68→76.669、Sole 20.592→20.602、Cuff 2.728→2.729，mixed 0 |

### 复现（新增三件）

```bash
blend=/home/user/motion-studio-sockboots/build/collar-knowledge/collar-knowledge-assets.blend
for obj in Skirt Collar_HumanRoute Boot_R; do
  out=/home/user/arachne-lab/work/$(echo $obj | tr 'A-Z' 'a-z')
  mkdir -p $out
  blender -b $blend -P workbench/kitchen-assembly/arachne_asset_export.py -- $obj $out --single
  node workbench/kitchen-assembly/arachne_body_quad.mjs <arachne-root> $out
  blender -b --factory-startup -P workbench/kitchen-assembly/arachne_roundtrip_audit.py -- $out/n0p0-quad.glb $out
  blender -b --factory-startup -P workbench/kitchen-assembly/arachne_glb_quads.py -- $out/n0p0-quad.glb $out/quads.blend --align-to-source
done
```

裙子 700 三角整条链路约 2 秒，靴子约 6 秒，都不需要重编 Rust。领片第一次跑必须用旧版导出脚本才能复现 K 全空的状态：把那版的 `had_uv = len(mesh.uv_layers) > 0` 判据放回去即可。
### 逐面材质恢复：材质槽数量不是证据（2026-12-26）

靴子在导出时走 `--single`，把 3 个材质槽压成 1 个。改之前只统计了每种材质有多少个面（`material_faces`），这个计数救不回来任何东西：四边化之后一个四边形对应两个源三角，计数无法说明哪个四边形原来是什么材质。

通路改成把标签本身写进 GLB：

- 导出前在 `if single` 之前捕获 `material_names_before` 与 `face_material_before`——放在之后就会被清零成全 0。
- `arachne_glb_material_extras.py` 的 `annotate_materials()` 解析 GLB，把 `arachneSourceMaterialNames` 与 `arachneSourceTriMaterials` 写进 mesh 0 primitive 的 extras，再重写 GLB。
- 回挂时对每个输出三角取重心，用 `BVHTree` 查源多边形，拿到源三角的材质索引。

回挂时有一个坐标坑：glTF 是 Y-up，Blender 是 Z-up，重心必须先 `(x, -z, y)` 才能查到源面。不转的时候 Cuff 那 80 个面一个都命中不了，报告出来是 Sole 1533 / Leather 1423，看起来像"材质丢了"，其实是全查错了位置。

对齐方式也要注意：用面积加权质心对齐时受 autoQuad 细分不均影响会偏 5 mm，材质边界处的标签会来回翻；改用包围盒中心。另外 `--align-to-source` 会把 `verts` 变回局部空间，而材质查询要的是世界坐标，所以单独留一份 `verts_world` 只给材质用。

结果：

| 材质 | 源面积占比 | 四边面积占比 |
| --- | --- | --- |
| V02 Leather | 76.68% | 76.669% |
| V02 Sole | 20.592% | 20.602% |
| V02 Cuff | 2.728% | 2.729% |

`mixed_material_groups` 0、`unresolved_faces` 0、对齐位移 `[-0.102249, 0, 0]`。

跨材质负控在 `tests/test_arachne_glb_quads_materials.py`：三个并排四边形，左全 A、右全 B、中间跨边界，源 6 个三角材质 `[0,0,0,1,1,1]`。断言 3 个面、材质名 `["A","B"]`、`mixed_material_groups == 1`、`unresolved_faces == 0`、面积和 100、A 的 `faces_per_material` 2 与 B 的 1。

中间那块只有两个三角、一个 A 一个 B，投票是平票。平票取第一个三角的材质，并且把它记进 `mixed_examples`——测试把 2/3 这个数字钉住，就是为了让这条规则改动时立刻失败。如果调用方不能接受这种任意归属，看到 `mixed_material_groups > 0` 就应该自己拆面组，而不是相信面积占比。

### 回退：源 mesh 也有 faceGroups，选择判据选错了（2026-12-26）

重跑时领片从 144 面变成 288 面，材质也变成 `None`。Arachne 侧是正常的：输出 mesh 144 个四边面、`face_kinds {4:144}`、边界 0，输出 GLB 的 mesh 1 有 144 组 × 2 三角。

问题在重建时的 mesh 选择。原来的判据是"faceGroups 去重后数量最多的那个"，但 Arachne 现在也会给**源** mesh 写 faceGroups——源是 288 个三角，就是 288 组，比输出的 144 组还多，于是选中了源 mesh 当四边结果，288 个三角各自成面，材质 extras 也不在它的 primitive 上，于是 `material: None`。

判据改成先比"最大的组有几个三角"，再比组数：源 mesh 每组 1 个三角，输出每组 2 个。改完之后领片回到 144 面、材质 100%。

这个 bug 之前没暴露，是因为茶壶（44,906 组 > 22,296 组）和靴子（6,198 > 2,956）按旧的判据碰巧也选对了。领片是所有资产里唯一面数减半的，所以只有它会踩到。

### 六件重跑（2026-12-26）

六件都在同一套四层审计下重跑，全部 100% 四边、非流形 0、拒收 0：

| 资产 | 四边率 | 世界帧 max | 边界边 源→输出 | K 均值 源→输出 | K p95 源→输出 |
| --- | --- | --- | --- | --- | --- |
| 茶壶 | 100% | 0.0055 mm | 38→76 | 1.20→1.20 | 1.492→1.492 |
| 上衣 | 100% | 1.52 mm | 0→0 | 1.688→1.678 | 4.382→4.382 |
| 身体 | 100% | 1.21 mm | 142→284 | 1.328→1.569 | 1.927→1.915 |
| 裙 | 100% | 1.36 mm | 60→120 | 1.717→1.712 | 2.32→2.292 |
| 领片 | 100% | 0.0001 mm | 0→0 | 1.135→1.135 | 1.414→1.414 |
| 靴 | 100% | 0.81 mm | 0→0 | 1.116→1.116 | 1.327→1.326 |

身体的 K 均值仍从 1.328 升到 1.569，而 p50 到 p99 全部下降。按目前的数据这解释不了，也不打算靠猜：要判断得把面积分成小/中/大三档分别报 `K_area = ΣA_iK_i / ΣA_i`，看是不是极少数小面积三角拉高了算术均值。这条优先级低于材质和多层服饰。

### 复现（材质与领片修复）

```bash
export PATH=/opt/nodejs/24/bin:$PATH
blend=/home/user/motion-studio-sockboots/build/collar-knowledge/collar-knowledge-assets.blend
for obj in Tops Body Skirt Collar_HumanRoute Boot_R; do
  out=/home/user/arachne-lab/work/$(echo $obj | tr 'A-Z' 'a-z' | sed 's/collar_humanroute/collar/')
  mkdir -p $out
  blender -b $blend -P workbench/kitchen-assembly/arachne_asset_export.py -- $obj $out --single
  node workbench/kitchen-assembly/arachne_body_quad.mjs /home/user/arachne-lab/src $out
  blender -b --factory-startup -P workbench/kitchen-assembly/arachne_glb_quads.py -- $out/n0p0-quad.glb $out/arachne-quads.blend --align-to-source
  blender -b --factory-startup -P workbench/kitchen-assembly/arachne_roundtrip_audit.py -- $out/n0p0-quad.glb $out/audit
done
python3 tests/test_arachne_glb_quads_negative.py
python3 tests/test_arachne_glb_quads_materials.py
```

看 `material` 块里的 `area_share_src_pct` 与 `area_share_quad_pct` 是否逐材质对上；`mixed_material_groups` 不为 0 时，`mixed_examples` 里会给前面 200 条的面号。

### 第七件：百褶裙，以及备齐 runtime 的四个坑（2026-12-26）

`courses/n29-native-pleated-skirt` 本身就是 Arachne 原生生成的：16 个褶、4 个部件、1,976 个三角、三个材质带。它比前面六件都难——褶皱造成曲率剧烈变化，顶口和下摆是两个独立闭环，材质分区落在褶皱面上。

**runtime 备齐**。生成器 `native_studio.py` 假设的目录布局和源码树不一样，四处都要对齐：

| 生成器要的路径 | 源码树里实际的位置 | 处理 |
| --- | --- | --- |
| `<runtime>/workspace/workbench/console` | `src/workbench/console` | `<runtime>/workspace` 软链到 `src` |
| `<runtime>/runtime/node/bin/node` | `/opt/nodejs/24/bin/node` | `<runtime>/runtime/node` 软链到 `/opt/nodejs/24` |
| `console/arachne-paint-tools`、`console/libarachne_paint.so` | `console/native-paint/target/release/` | 在 console 目录建三个软链（含 `arachne` CLI） |
| `<runtime>/runtime/browser/chrome-headless-shell` | 没有 | 建模操作不用浏览器，留空目录即可 |

少了 `arachne-paint-tools` 时服务直接退出，日志只说“缺少 Rust 工作台工具”，不会告诉你去哪找；它和 `libarachne_paint.so` 必须同目录，`workbench-version` 会拿内核路径去校验。

**入口是 `create_skirt.py`，不是 `n29-native-pleated-skirt_build.py`**。两个文件内容几乎相同，但 `SkirtStudio.op()` 用 `inspect.stack()` 过滤 `create_skirt.py` 这一帧来记录源码位置，从 `_build.py` 跑会在第一步 `sources[0]` 上抛 `IndexError`。

生成耗时 4 秒、12 步，产出 `final.glb`：4 个节点（裙身、腰头带、两个扣脚），裙身一个 mesh 带 3 个 primitive（navy 1,024 / mint 128 / ivory 128 三角）。

**裙身四层审计**：

| 层 | 结果 |
| --- | --- |
| 拓扑 | 1,280 三角 → 2,712 四边，100%，非流形 0，拒收 0 |
| 空间 | 世界帧双向 max 0.991 mm；Z 反射 19.17 mm；行列式 +1/+1；有符号体积 0.022354582 → 0.02235454 m³（−0.0002%） |
| 边界 | 源 128 边 / 2 分量 / 2 闭环 / 0 端点 / 总长 4.265359 m；输出 256 边 / 2 分量 / 2 闭环 / 0 端点 / 总长完全相等；方向一致；曲线双向距离 max 0.0259 mm |
| 属性 | 三段材质面积 95.234→95.233、2.587→2.587、2.18→2.18 个百分点；`mixed` 0、`unresolved` 0；UV 值共享 715 个、覆盖 100%；K 均值 8.659→8.653、p95 43.515→43.516 |

两个闭环都还在，而且每个都从中点拆成了两倍边数——这说明拼接没有把顶口和下摆连成一个环，也没有把褶皱的窄面漏掉。

K 值 8.659 不是四边化造成的：源 UV 自己就这么拉（p95 43.5、`K>2` 面积占 85.74%），四边化后 85.94%，差 0.2 个百分点。百褶裙的 UV 是 Arachne 自己展的，它的褶皱面在 UV 上被压得很扁。要改的话是 UV 展开策略的问题，不是往返链路的问题。

**复现**：

```bash
# 1. 备 runtime（一次性）
R=/home/user/arachne-lab/runtime-n29
mkdir -p $R/runtime/browser
ln -sfn /home/user/arachne-lab/src $R/workspace
ln -sfn /opt/nodejs/24 $R/runtime/node
cd /home/user/arachne-lab/src/workbench/console
for f in arachne arachne-paint-tools libarachne_paint.so; do
  ln -sf native-paint/target/release/$f $f
done

# 2. 生成（入口必须是 create_skirt.py）
python3 courses/n29-native-pleated-skirt/create_skirt.py --runtime $R --out /home/user/arachne-lab/work/pleated

# 3. 转 .blend 并取裙身
blender -b --factory-startup --python-expr "
import bpy;bpy.ops.import_scene.gltf(filepath='/home/user/arachne-lab/work/pleated/final.glb')
bpy.ops.wm.save_as_mainfile(filepath='/home/user/arachne-lab/work/pleated/pleated.blend')"

# 4. 四边化往返
d=/home/user/arachne-lab/work/pleated/skirtbody
blender -b /home/user/arachne-lab/work/pleated/pleated.blend -P workbench/kitchen-assembly/arachne_asset_export.py -- "曲线放样 0" $d --single
node workbench/kitchen-assembly/arachne_body_quad.mjs /home/user/arachne-lab/src $d
blender -b --factory-startup -P workbench/kitchen-assembly/arachne_glb_quads.py -- $d/n0p0-quad.glb $d/arachne-quads.blend --align-to-source
blender -b --factory-startup -P workbench/kitchen-assembly/arachne_roundtrip_audit.py -- $d/n0p0-quad.glb $d/audit
```

腰头带（384 三角）和两个扣脚（各 156 三角）还没跑，它们和裙身是独立节点，多部件装配关系（腰头带叠在褶顶外侧）需要单独看。
