# N31 · SEABREEZE 海风高腰双褶短裤

与 N28 水手衫、N29 百褶裙、N30 领巾配套的第四件独立原创服饰。本课使用官方 Arachne 0.4.0 原生 CLI，从一个开放腰臀放样环开始，真实桥接前后裆部边、挤出左右腿环、收束腿口、塑造左右前褶和双色裤口。最终 15 次原生事务，两个可编辑部件（一体裤身、独立腰扣），976 三角面；不是两个腿筒和裙片摆在一起，不需要布尔拼合或外部网格导入。

[在线看制作过程](https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/n31-native-pleated-shorts/index.html) · [原生可编辑 ARCD](https://raw.githubusercontent.com/eghrhegpe/Blender-Ai-Motion-Studio/98fd2f74cdad86b4b2d864b1badeb6e467f7ae6d/course-n31-native-pleated-shorts-V1/final.arcd) · [最终 GLB](https://raw.githubusercontent.com/eghrhegpe/Blender-Ai-Motion-Studio/98fd2f74cdad86b4b2d864b1badeb6e467f7ae6d/course-n31-native-pleated-shorts-V1/final.glb) · [原生视图](https://raw.githubusercontent.com/eghrhegpe/Blender-Ai-Motion-Studio/98fd2f74cdad86b4b2d864b1badeb6e467f7ae6d/course-n31-native-pleated-shorts-V1/hero.png) · [真实三边界拓扑图](https://raw.githubusercontent.com/eghrhegpe/Blender-Ai-Motion-Studio/98fd2f74cdad86b4b2d864b1badeb6e467f7ae6d/course-n31-native-pleated-shorts-V1/topology-proof.png) · [真实前褶截面图](https://raw.githubusercontent.com/eghrhegpe/Blender-Ai-Motion-Studio/98fd2f74cdad86b4b2d864b1badeb6e467f7ae6d/course-n31-native-pleated-shorts-V1/pleat-proof.png) · [第 2 步原生桥接底视](https://raw.githubusercontent.com/eghrhegpe/Blender-Ai-Motion-Studio/98fd2f74cdad86b4b2d864b1badeb6e467f7ae6d/course-n31-native-pleated-shorts-V1/bridge-bottom.png)

## 制作与复现

- `create_shorts.py` 与绑定的 `n31-native-pleated-shorts_build.py` 字节相同；保留原始执行文件名和同目录四个原生辅助文件。真实 `bridgeEdges` 将一圈裤身底边变为左右两个腿环，`extrudeEdges` 延续新边环；后续仅在前褶区域先三角化、再原生顶点塑形，不把程序化顶点修改伪称为已验证 GUI 快捷键。
- `design.json` 保存原始截面与折褶设计；`validate_shorts_art.py` 检查实际最终导出网格的真实前褶、材料和扣脚；`audit_pants.py` 由独立检查器直接读取导出 GLB，不依赖设计参数；`plot_pants_topology.py` 用实际三角边和开放边界绘图；`plot_shorts_pleats.py` 绘制实际前褶截面。
- `events.json`、`timeline.json`、本课课程 JSON 使用现有程序化播放契约。作者报告、原生捕获、源前缀对比、影片与浏览器报告同目录保留。契约绑定事件文件，不代替独立 ARCD/运行时比对。参见[三类学习入口](../../docs/SITE.md#三种学习入口与证据边界)与[作品制作发布规范](../../docs/RELEASE-CI.md#作品制作与发布规范)。

使用官方 Linux Arachne 0.4.0 resources（runtime commit `9b5084f59ce06e45e129710192a976996c4f2f61`）。从仓库根目录运行，输出目录必须不存在；最终版须传 `--triangulate` 启用真实的局部三角化（检查工具需 NumPy，绘图另需 Pillow 和 DejaVu Sans 字体）：

```sh
python courses/n31-native-pleated-shorts/create_shorts.py --runtime /path/to/arachne/resources --out /path/to/new-output --triangulate
python courses/n31-native-pleated-shorts/validate_shorts_art.py /path/to/new-output
python courses/n31-native-pleated-shorts/audit_pants.py /path/to/new-output/final.glb --node 0 --out /path/to/new-output/topology-audit.json
python courses/n31-native-pleated-shorts/plot_pants_topology.py /path/to/new-output/final.glb --node 0 --out /path/to/new-output/topology-proof.png
python courses/n31-native-pleated-shorts/plot_shorts_pleats.py /path/to/new-output
```

原生建模及检查点 21.45 秒、真实修改 4.47 秒、含原生视图共 23.89 秒（单次本地实测）。最终存档的 16 个前缀（含空状态）与建模时保存的 GLB 逐一字节一致；15 个真实状态全部捕获，19.375 秒/465 编码帧/24fps；固定安全裁切放大 1.277 倍，全状态未裁掉模型，逐步解码首帧的最大 RGB8 缩略平均误差 0.994。主影片固定斜前视角，裆桥内侧被裤身遮挡；通过顶部链接的第 2 步底视原生实拍（独立于主影片，真实存档前缀、未插值；对应 `bridge-bottom-report.json`）及实际三边界拓扑图观察桥带、开放边界与真实分叉，不把镜头中不可见的桥面描述成已展示细节。为实际存档前缀复现影片，非原始键鼠录制，不宣称用户 GUI 逐步操作等价。

## 验收与边界

- 早期直接原生桥接探针（`bridge-audit.json`）实际为 V146 / E371 / F224，欧拉特征数 −1；三个边界环分为 32 个腰口点、两个 19 点裤脚。
- 最终裤身（node 0）独立检查 `v3-audit.json`：按原生逻辑顶点 ID 与独立 1 µm 位置焊接统计均为 V484 / E1385 / F900，单一连通分量，欧拉特征数 χ=−1；三个闭合边界环计数 [19,19,32]。零退化面、重复三角、非流形边/顶点链、同向共享边、非循环边界点。6177 个 AABB 候选三角对中，共面正面积重叠与超共享顶点非共面命中均为零（1e−7m 平面阈值、1e−12m² 投影重叠面积阈值）。这是静态数值证据，只涵盖裤身，非任意精度的碰撞证明。
- 真实左右前褶在 Y=239、268、285mm 三层截面测得反向回折（最大反向位移 5.68mm），最小对应褶深 7.98mm；原生面组材料统计主面料 748、象牙织边76、薄荷织边76 三角面。腰扣为独立部件，344 个外侧样本测得间隙约 0.73–4.46mm，非物理缝合。
- V1 前褶直接移动导致 3 条共享边同向；V2 全量三角化后拓扑通过但内裆出现硬折视觉；V3 仅褶区局部三角化与收紧塑形区域，保留其余四边面逻辑结构。已验证真实静态服饰资产，未经角色穿戴、权重绑定、布料模拟或连续碰撞测试。

- ARCD SHA-256: `25cddaf36d6760611fee1fc3e6e09a0aeaec7d9b4052b088c1622e669e55193d`
- GLB SHA-256: `72b965920fec366f568c5f66192a250d75c4c981e100cd295b57fc06f3d26938`
- 主影片 SHA-256: `bfbc11673fd223daa6e4df29da100b9e8fc1eb664d272a5bed26cdd36aa2f680`
- 源码 SHA-256: `5a481c46589a727726b00b10a343fb79647b1ee010d658f00a82520effcf701f`
