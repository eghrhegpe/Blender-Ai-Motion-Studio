# 人体素体 GT 探针：Anny 可运行性、引擎兼容边界与参考度量闭环

> 实验记录 · 2026-12-22 · 基线 `origin/master` 44c5778 · 分支 `feat/body-gt-probe` · 未接入正式课程或引擎

本报告只回答两个问题：**Anny 能不能在云主机上跑、它的素体长什么样**（Step 0），以及**仓库能不能对“任意候选模型 vs 参考素体”打出可复现的分数**（Step 1）。
它不是三路建模实验（A/B/C）的开始，也不是逆编译（GT → 按键序列）的立项；这两项都还没有动。

结论先行：

1. **Anny 0.6.2 可以在无 GPU 的 Linux 云主机上跑**（CPU torch 2.16.0+cpu，4 核 7 GB，warp CPU 后端）。
   `topology="anny-quads"` 导出 13,718 顶点 / 13,710 个面，**100% 四边面**、104 骨骼、6 个 phenotype 参数、254 个局部形变参数；
   Blender 5.2.5 导入后 0 游离点、0 非流形边、0 边界边（封闭流形四边面体）。
2. **Motion Studio 引擎现在无法把一个现成基网格送进场景**：68 条命令里只有 `ADD/CYL/TOR/CIRC/PLANE` 五种基本体，
   执行脚本 `engine/export.py` 每次都 `read_factory_settings(use_empty=True)` 从空场景起步，没有导入/打开/基网格命令。
   但引擎的编辑算子（按 `near` 选点、`SOFT` 比例编辑、`S` 缩放等）是通用 bmesh 操作——Blender 内对导入的 Anny 素体做
   “选膝部 44 个点 + 比例缩放 1.10”的冒烟测试通过，拓扑不变（这是探针，不是引擎改动）。
3. **参考度量闭环已落地为纯 Python 工具** `tools/body_metrics.py`（NumPy + Pillow，复用 `engine/geometry_math.TriangleBVH`）：
   4+1 正交视角剪影 IoU + 面积加权采样精确 Chamfer / P95 / Hausdorff，输出叠加差分图。
   自对照：均匀缩放 −5% 被 bbox 对齐完全抵消（IoU 1.0000，Chamfer 0.000‰）；身高 +1.3% 即降到 IoU 0.9891 / Chamfer 0.373‰；
   换拓扑（makehuman 拓扑同体型）IoU 0.9202、Chamfer 3.380‰、Hausdorff 100.4‰，最大偏差集中在脚趾区域（两套拓扑的脚部编辑不同）。

![Anny 中性素体四视图（Pillow 剪影重绘）](media/evidence/body-gt/anny_neutral_views.webp)

## 1. 授权核查（只查了仓库内可见文本）

| 资产 | 位置 | 文本 | 结论 |
| --- | --- | --- | --- |
| Anny 代码 | 仓库根 `LICENSE` | Apache License 2.0（NAVER Corp.） | 代码可商用/可改，保留声明 |
| MakeHuman 资产 | `src/anny/data/mpfb2/LICENSE.md`（PyPI 包内同路径） | CC0 1.0 Universal | 资产可自由复用/再分发 |
| `LICENSE_THINGS` | `pyproject.toml` 的 `license-files` 引用了它，但 git clone 与 PyPI 0.6.2 包里都**没有这个文件** | — | 上游缺文件，正式引入前需向 upstream 确认是否只是遗漏 |

其余拓扑（`smplx` / `smpl` / `soma`）属于非商业或第三方生态，本探针未使用、未安装 `anny[smpl]`。
NOVA-3D（VRoidHub 模型，逐模型授权）与 PAniC-3D 本轮**没有克隆、没有验证**，不在此报告结论内。

## 2. Anny 实测数据

来自 `docs/media/evidence/body-gt/anny_report.json`（`workbench/body-gt/probe_anny.py` 输出）：

| 拓扑 | 顶点 | 面 | 四边面占比 | 骨骼 | 身高 (m) | bbox Z (m) | 首次实例化 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `anny-quads` | 13,718 | 13,710 | 1.0 | 104 | 1.6252 | −0.866 ~ 0.759 | 冷 58.3 s / 热 1.9 s |
| `makehuman` | 19,158 | 13,742 | 1.0 | 104 | 1.6597 | −0.895 ~ 0.765 | 冷 14.7 s / 热 2.4 s |

- 首次实例化会解析 MakeHuman 资产并写 `~/.cache/anny`（实测缓存约 **2.0 GB**），之后单次前向 CPU 约 0.7–5.6 s。
- `phenotype_labels`：`gender, age, muscle, weight, height, proportions`（6 个）；`local_change_labels` 254 个，
  如 `l-upperarm-muscle-incr`、`measure-upperarm-circ-incr`、`l-lowerarm-scale-depth-incr`、`stomach-pregnant-incr`。
- `anny-quads` 与 `makehuman` 两个默认输出**不是同一张表面**：脚趾区偏差达 0.09–0.12 m（`anny-quads` 做了去除未引用顶点与局部网格编辑），
  选 GT 时必须固定其中一种并记录来源。
- 输出字典键：`rest_vertices, rest_bone_heads, rest_bone_poses, vertices, bone_poses`；本轮导出的 OBJ 未写 UV 与材质（`has_uv=false`），
  需要贴图坐标时另走 Anny 的 texture 教程。

## 3. 与 Motion Studio 引擎的兼容边界

| 检查 | 结果 | 依据 |
| --- | --- | --- |
| 引擎命令数 | 68 条，基本体只有 `ADD/CYL/TOR/CIRC/PLANE`，**无 IMPORT/OPEN/基网格命令** | `engine/command_catalog.py` |
| 场景起点 | `engine/export.py` 顶部 `bpy.ops.wm.read_factory_settings(use_empty=True)`，每一步只由命令创建/编辑对象 | `engine/export.py:8` |
| 导入 Blender 5.2.5 | 13,718 顶点 / 27,420 边 / 13,710 四边面；0 游离点、0 非流形边、0 边界边 | `docs/media/evidence/body-gt/blender_probe.json` |
| 通用编辑冒烟 | `bmesh` 选膝部 0.07 m 内 44 个点，开比例编辑（SMOOTH，半径 0.12）X 缩放 1.10：44 点移动、最大位移 4.6 mm、顶点/面数不变 | 同上（`workbench/body-gt/blender_probe.py`） |

**判定**：C 路（标准拓扑 + 数值优化）的第一步必然是一个**新引擎能力**——“把外部/内置基网格放进场景并允许后续选择器与算子作用在它上面”，
不是一个纯算法接入。这个能力没做之前，Anny 只能当离线参考与评测集，不能进课程流水线。

## 4. 参考度量工具 `tools/body_metrics.py`

纯标准库 + NumPy + Pillow，无网络、无 Blender。`engine/geometry_math.TriangleBVH.nearest_point` 提供精确点到三角面距离。

```bash
python tools/body_metrics.py REF.obj CAND.obj \
    [--align bbox|none] [--res 256] [--samples 3000] [--seed 0] [--bands 5] \
    [--overlay-dir out/overlays] [--json-out out/report.json]
```

- **对齐（两种口径，不可混用）** `--align bbox`（默认）：形态相似度 / 比例口径——候选按 Z 高度等比缩放，XY 包围盒中心
  与 Z 最低点对齐到参考；`--align none`：资产适配度 / 绝对尺寸口径——直接用原坐标，均匀缩放差异会暴露出来。
- **剪影 IoU**：`front/back/left/right/top` 五个正交视角，256² 栅格，`1.0` 为轮廓完全一致。参考框由参考模型固定，候选不会改变取景。
- **Chamfer**：两侧各 `--samples` 个面积加权表面采样点，求到对方面片的精确最近距离；报告 mean / P95 / max、对称均值与 Hausdorff，
  同时给 `×1000 / 参考身高` 的千分比，跨尺度可比。
- **分带误差**：`--bands N`（默认 5，0 关闭）把参考 Z 高度等分 N 段，逐带输出 Chamfer 均值 / P95 / max，防止全身均值掩盖局部差异；
  用法与实测见 [BODY-GT-E1.md](BODY-GT-E1.md) 第 4 节。
- **叠图**：`--overlay-dir` 每视角一张 PNG，红 = 只有 GT、蓝 = 只有候选、深灰 = 重合。
- **已知边界**：不透明轮廓无自遮挡；Monte-Carlo 采样固定种子可复现但不是解析值；关键点误差（Anny 自带 `coco.pth` 关键点回归）、
  ARAP、姿态修正未实现。

单元测试：`python -m unittest tests.test_body_metrics`（原 7 例 + E1 轮新增 4 例 z_bands：分带覆盖/分区、局部误差被均值掩盖、
`--bands 0` 关闭、负数拒绝）。

## 5. 灵敏度自对照（参考 = `anny_neutral_anny_quads.obj`）

`python workbench/body-gt/run_probe.py`，res=256，samples=2000，seed=0，bbox 对齐；全表见
`docs/media/evidence/body-gt/metrics_report.json`。

| 候选 | 改动 | IoU 均值 | 正视图 | 侧视图 | Chamfer‰ | Hausdorff‰ |
| --- | --- | --- | --- | --- | --- | --- |
| height_tiny | phenotype height 0.50→0.52（身高 +1.3%） | 0.9891 | 0.9873 | 0.9904 | 0.373 | 11.59 |
| height_med | phenotype height 0.50→0.62（身高 +7.5%） | 0.9462 | 0.9528 | 0.9450 | 2.628 | 37.16 |
| weight_med | phenotype weight 0.50→0.65 | 0.9869 | 0.9843 | 0.9887 | 0.829 | 20.95 |
| muscle_med | phenotype muscle 0.50→0.70 | 0.9829 | 0.9865 | 0.9783 | 0.880 | 32.75 |
| proportions_med | phenotype proportions 0.50→0.65 | 0.9775 | 0.9753 | 0.9878 | 0.745 | 23.60 |
| scale_wide_105 | 纯几何 宽/高 +5%、厚不变（对齐后厚 −4.8%） | 0.9621 | 1.0000 | 0.9365 | 2.506 | 48.84 |
| scale_uniform_95 | 纯几何 整体 −5%（bbox 对齐应抵消） | 1.0000 | 1.0000 | 1.0000 | 0.000 | 0.001 |
| 中性 makehuman 拓扑 | 换拓扑、同体型来源 | 0.9202 | 0.9411 | 0.9121 | 3.380 | 100.42 |

读法：度量对 1% 量级的真实形体变化已有分辨力；对“不该算差异”的均匀缩放保持 1.0000；换拓扑的差异被正确归到脚趾局部（红/蓝边在脚部）。

![叠图拼版：每行一个候选，左正视图右侧视图](media/evidence/body-gt/overlay_montage.webp)

## 6. 未解决风险

- **风格错位**：Anny 是写实成人比例（1.62 m、T/A-pose、无卡通头身比）。作为二次元素体 GT 会把“写实”当正确答案，需另找/自建风格化 GT。
- **授权**：`LICENSE_THINGS` 缺失待确认；NOVA-3D / PAniC-3D 完全未核查。
- **引擎接入**：基网格入场命令是新能力，尚未设计与实现；Anny 的 104 骨骼/形变参数如何映射到按键语言也未验证。
- **关键点误差 / 姿态**：未实现。本轮只测了中性站姿的形体差异，不含关节弯曲后的姿态修正（blendshape / ARAP）。
- **运行环境重**：`anny` 需 torch + warp-lang，缓存 2 GB，**不能**进仓库 runtime 依赖或 CI 门禁；只在 `workbench/body-gt/` 作为可选研究环境。
- 本报告只覆盖 Step 0/1；三路实验（A 纯 GPT / B GPT+反馈 / C 标准拓扑+数值优化）与逆编译均未开始。

## 7. 复现

```bash
# 1) 研究环境（可选，一次）
pip install --user torch --index-url https://download.pytorch.org/whl/cpu
pip install --user "anny==0.6.2"
git clone --depth 1 https://github.com/naver/anny.git /home/user/research/anny   # 仅查许可证文本用

# 2) 导出素体与变体（约 30 s；首次冷启动约 1 min）
python workbench/body-gt/probe_anny.py

# 3) 度量灵敏度自对照（约 2 min）
python workbench/body-gt/run_probe.py

# 4) Blender 导入 + 比例编辑冒烟（Blender 5.2.5，21 ms 导入）
blender -b --factory-startup --python workbench/body-gt/blender_probe.py -- \
    workbench/body-gt/out/anny_neutral_anny_quads.obj workbench/body-gt/out/blender_probe.json

# 5) 单元测试
python -m unittest tests.test_body_metrics
```

`workbench/body-gt/out/` 已加入 `.gitignore`（OBJ / 叠图 / 中间 JSON 可重生成）；归档证据在 `docs/media/evidence/body-gt/`。
运行环境：Linux 云主机，4 核 CPU、7 GB 内存、无 GPU；Blender 5.2.5 LTS；Python 3.12.11；torch 2.16.0+cpu；anny 0.6.2。