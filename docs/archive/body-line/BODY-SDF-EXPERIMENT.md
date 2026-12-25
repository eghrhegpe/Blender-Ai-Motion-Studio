# 体素 / SDF 人体建模路线复现：单腿 B vs C 对照（实验记录）

[项目首页](../../../README.md) · [文档索引](../../INDEX.md) · [证据分区索引](../../index.d/evidence.md)

> **实验记录（2026-12-22）**：在 Anny 中性素体的右腿上复现「解析 SDF → 等值面网格」路线，并对照
> 「一次性先验」与「参考网格梯度拟合」两路。结论只对本仓库固定脚本与固定参考网格成立，未接入正式判定。

## 一句话结论

体素法和解析 SDF + Marching Cubes 是同一个数学家族（隐式场 → 等值面）。单腿实测：一次性写参数已经能
到轮廓 IoU 0.80，加入参考网格梯度拟合后 IoU 0.87 / Chamfer 5.3 mm / 截面宽度误差 2.7 mm，
但拟合会漂移语义关节（膝盖参数跑到大腿中段），且输出拓扑是均匀三角面、不可直接绑定。

## 原理对照：截图里的「体素法」和猜测差在哪

- Blender 的 Voxel Remesh（雕刻/修改器/`voxel_remesh`）用 OpenVDB 把输入几何转成**窄带水平集（SDF 体素格）**，
  再提取等值面，输出均匀四边面网格（见 Blender Manual「Retopology / Voxel」「Remesh Modifier」）。
  推测截图作者的做法是：LLM 写脚本摆几十个椭球/胶囊/圆环并集，然后 `voxel_remesh` 到一个很小的体素尺寸；
  「364 万面」是分辨率刻度（全身约 0.7 mm 体素），不是形态精度的证明。
- 本次复现没有用 Blender 的 voxel remesh，而是**解析 SDF**：椭球 + 变半径圆锥胶囊 + 多项式平滑并集
  （`tools/body_sdf/sdf.py`），在 numpy 网格上求值后用 `skimage.measure.marching_cubes` 提取三角网格。
  两者共享「隐式场 → 等值面」这一步；区别是解析 SDF 的参数可微、可直接做梯度拟合，而 voxel remesh
  的输入是已经摆好的网格，不能直接对参数求导。
- Blender 手册明确说明 voxel remesh 的拓扑是均匀网格，不适合要变形/动画的角色——所以「体素法出高模」
  和「可绑定拓扑」之间必须隔一层重拓扑或标准拓扑贴合。

## 复现方式（从零）

```bash
python -m pip install --group body-sdf
# Linux CPU (other platforms: select the official PyTorch wheel)
python -m pip install "torch==2.16.0+cpu" --index-url https://download.pytorch.org/whl/cpu
python -m unittest tests.test_body_sdf -v    # 独立专项门禁，不下载人体模型
python -m pip install "anny==0.6.2"       # 仅完整研究实验需要
python tools/body_sdf/export_anny.py body-sdf/meshes/anny_neutral_quads.ply     # 首次约 20s-1min（解析资产缓存到 /tmp/anny_cache）
python tools/body_sdf/leg_experiment.py --anny body-sdf/meshes/anny_neutral_quads.ply --out body-sdf/run4 --iters 600
python -m unittest tests.test_body_sdf -v                                      # 9 项单元门禁
```

`leg_experiment.py` 会写出 `leg_gt.obj`、`leg_B.obj`、`leg_C.obj`、`metrics.json`、`compare.png`
（蓝 = 仅参考有，红 = 仅生成有，灰 = 重合）。Anny 中性素体实测：13,718 顶点 / 13,710 四边面 / 104 骨骼 /
6 个形态参数（gender/age/muscle/weight/height/proportions）；代码 Apache-2.0，MakeHuman 资产 CC0。
参考腿：`z < -0.05 m` 且 `x > 0.01 m` 的右侧连通区域，3,237 三角面（四边面三角化后），高 0.81 m。

普通 `--fast` 和 `--all` 不引入 Torch；独立的 Body SDF CPU 工作流在 SDF 源码、专项测试或依赖变化时执行全部九项断言。手动运行同样不会因 Torch 缺失而静默跳过。

## 两路定义与结果（体素 2.5 mm，拟合 600 步）

| 路线 | 做法 | IoU 正面 | IoU 侧面 | 截面宽误差 正/侧 (mm) | Chamfer 均值 / P95 (mm) | 三角面 | 耗时 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B | 按解剖常识一次性写 25 个 SDF 参数 | 0.804 | 0.760 | 11.7 / 12.3 | 10.98 / 22.46 | 151,478 | 0.75 s |
| C | 同一先验，用参考表面 4,096 点 ±3 mm 内外探针做 Adam 拟合 | 0.870 | 0.838 | 2.7 / 10.5 | 5.30 / 16.48 | 148,744 | 12.0 s（含拟合） |

拟合损失 0.0207 → 0.0107。C 相对 B：正面 IoU +0.066，Chamfer −52%，正面截面宽误差 −77%。

## 发现与坑

1. **B 路起点不差**：没有看参考网格拟合过，25 个参数就拿到 0.80 轮廓 IoU——「椭球 + 变半径胶囊 +
   平滑并集」确实是描述肢体的合格基座。
2. **C 路拟合会漂移语义关节**：`knee_z` 从 −0.455 滑到 −0.230、`knee_r` 0.056→0.064、`foot_pitch`
   0→−0.356 rad。几何误差降了，但「膝盖」参数不再在膝盖位置——如果下游要靠参数调比例，必须加
   关键点/解剖位置约束，否则拟合只买到几何、不买到可控性。
3. **模型容量是上限**：脚趾完全缺失（椭球脚，`compare.png` 脚尖蓝色）、膝后与小腿肚局部过冲
   （侧面 Chamfer P95 仍有 16.5 mm）。继续加原语或换带 SDF 的骨架/胶囊树比调优化器更有效。
4. **拓扑不可绑定**：marching cubes 每腿 15 万三角面，均匀网格、无关节环线。C 路的最后一公里应是
   「高模 → 贴合标准四边面素体（例如同一 Anny 网格 / shrinkwrap）→ rigcheck 检查」，而不是直接交三角面。
5. **求导实现坑（已修）**：用 `torch.as_tensor([t1,t2,t3])` 拼位置向量会切断 autograd，只有半径参数
   有梯度，表现为「拟合 100 步后损失冻结、只动了两个参数」。改为 `torch.stack` 后 C 路才真正生效（见
   `tools/body_sdf/sdf.py::_v`）；另有 `sd_ellipsoid` 中心点退化、`sd_round_cone` 接 float 半径报错，
   已由 `tests/test_body_sdf.py` 守住。
6. **Chamfer 采样噪声**：6 万点下同网格自比 Chamfer 约 1–2 mm，比较时不要把 <2 mm 的差异当结论。

## 未解决风险 / 没做的部分

- **A 路（GPT 按键序列）没跑**：本仓库引擎（`engine/command_catalog.py`）暂无导入基网格/雕刻类动词，
  A 路需要先写一门腿部跟练课，未在本轮预算内。
- 参考腿是 Anny 写实人体比例，不是二次元素体；风格化比例下的基座参数需另写先验。
- 没做全身体素面数与耗时外推，也没接入标准四边面贴合与 rigcheck；没入库任何 Anny 网格到仓库。
- 拟合对 `RADIUS_RANGE` 的夹取、探针数量（4,096）与 ±3 mm 偏移敏感，未做敏感性扫描。

## 文件

- `tools/body_sdf/sdf.py` — 25 参数单腿解析 SDF（椭球/圆锥胶囊/平滑并集，torch 可微）
- `tools/body_sdf/metrics.py` — 轮廓 IoU（精确三角形光栅化）、截面宽度、Chamfer
- `tools/body_sdf/leg_experiment.py` — 切腿、B/C 两路、指标 JSON、红蓝对照图
- `tools/body_sdf/export_anny.py` — Anny 中性四边面素体导出
- `tests/test_body_sdf.py` — 9 项单测（原语符号/边界、平滑并集、可微性、IoU/截面/Chamfer）