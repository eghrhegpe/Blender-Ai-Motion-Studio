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

![Anny 中性素体四视图（Pillow 剪影重绘）](../../media/evidence/body-gt/anny_neutral_views.webp)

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

![叠图拼版：每行一个候选，左正视图右侧视图](../../media/evidence/body-gt/overlay_montage.webp)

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
## M1：量体闭环与骨架同步（2026-12-23）

先读尺寸，再生成。E4 已有固定中性顶点索引的宽/深和凸包围度探针；
本轮复用 `foot_last_lib.section_segments`，不将凸包、体素占据或包围盒误称真实围度。
从 VRoid V03 的 Body/Face 皮肤材质槽、MPFB 2.0.18 的 MASK 求值后静止人体、
Anny 0.6.2 的 rest_vertices 和 rest_bone_heads/tails 读取相同米制口径。
骨骼使用语义关节中心之间的距离，不用 Blender 的显示骨长替代解剖尺寸。

![真实网格投影、关节链及腰截面](../../media/evidence/body-gt/body-anthropometry.webp)

| 来源（真实实例，非人口均值） | 皮肤身高 cm | 腰截面 proxy cm | 肩关节跨度 cm | 左臂长（肩→肘→腕）cm | 腕→中指末端代理 cm | 左腿长（髋→膝→踝）cm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| VRoid V03 | 157.92 | 49.79 | 21.74 | 43.36 | 15.10 | 76.81 |
| MPFB default | 165.94 | 69.57 | 34.00 | 48.05 | 18.50 | 80.20 |
| Anny baseline | 173.36 | 72.50 | 34.36 | 50.89 | 19.39 | 84.65 |

围度定义：骨盆中心至上胸中心的 25–90% 区间采样 14 个水平截面，
闭合且包围躯干中心的唯一轮廓才累计折线长度；拒绝开链、分叉、
多重包围轮廓、越界索引，不自动补洞。三个最小截面均不在区间端点。
这是可复现的腰线代理，并非 ISO 人体测量地标；Anny 官方固定顶点腰路径
基线为 75.20 cm，与水平代理 72.50 cm 相差 2.70 cm，两者不得混用。
肩关节跨度不等于外侧肩宽，手端也是源骨末端代理；VRoid 两头骨源语义、
Anny/MPFB 默认姿态并非统一 T-pose，不比较水平臂展或宣称临床准确。
当前仅验证给定可靠语义骨架的模型；未知扫描、开面、错单位、错姿态、截面
自身交叉等仍需额外校验，不能声称通用测量器。

**同族逆向盲测**：固定 age/gender/muscle，只调整 height/weight/proportions。
隐藏目标尺寸从另一个 Anny 实例生成，优化器只收到三项数值（身高、
Anny 官方腰路径、左臂关节链长），不读取目标顶点或隐藏参数。

| 项目 | 起始 cm | 目标 cm | 拟合 cm |
| --- | ---: | ---: | ---: |
| 身高 | 173.363 | 190.248 | 190.248 |
| 官方腰路径 | 75.200 | 82.798 | 82.798 |
| 左臂关节链 | 50.887 | 56.218 | 56.218 |

误差 <0.001 mm 是同模型数值恢复，不是外部人体测量精度。
独立顶点 RMS 约 0.0013 mm。用现有 Blender binding helper 重建拟合后的 163 骨、
真实源权重与局部轴，原生静止、左肘 local-X 35°、左膝 local-X 40° 三个姿态
与 Anny LBS 求值最大误差均 <0.0006 mm；重新打开保存的膝姿态仍 <0.0006 mm。
两个非静态源姿态分别产生约 280/380 mm 顶点位移。
163 骨显示长度复用真实源长度；初次使用固定短显示骨时报 1.36e-5 矩阵误差，
单独为该探针设置 5e-5 矩阵容差，原 helper 默认阈值不变，实际网格误差仍严查 10µm。
姿态仅证明原生蒙皮数值一致，未证明肌肉形变正确或全身无穿插。

**跨族负结果**：使用完全相同的水平断面代理拟合 VRoid 三尺寸，不拿官方
腰路径与 VRoid 水平截面混比。固定其他参数、边界 [.15,.85] 后结果为
154.11 cm / 62.16 cm / 44.80 cm，腰围代理还差 +12.37 cm；
作为未优化的外部检验，肩关节跨度 33.62 vs 21.74 cm，相差 11.88 cm。
这仅证明本次三参数、给定起点与边界不足，不能推断全部 Anny 形状空间无解。
与其继续调权重，不如研究语义局部形变、关节回定位和保拓扑编辑。

[真实原始读数、截面点列与原生求值报告](../../media/evidence/body-gt/body-anthropometry.json)。
外部参考：[Anny Anthropometry](https://github.com/naver/anny/blob/main/src/anny/anthropometry.py)、
[MPFB RigService](https://github.com/makehumancommunity/mpfb2/blob/master/docs/services/rigservice.md)。
复现（独立研究环境，Anny 0.6.2 / CPU torch、NumPy、SciPy、Matplotlib；
Blender 4.3.2，MPFB 2.0.18 扩展已安装；不将研究依赖加入生产环境）：

```sh
blender -b -P workbench/body-gt/export_measurement_bodies.py -- --vroid VRoid-Character-V03.blend --out vroid.npz
blender -b -P workbench/body-gt/export_measurement_bodies.py -- --mpfb --out mpfb.npz
python workbench/body-gt/run_anthropometry_probe.py --vroid vroid.npz --mpfb mpfb.npz --out measure-out
blender -b -P workbench/body-gt/check_measurement_binding.py -- --input measure-out/fit-bind.npz --out native-out
python workbench/body-gt/render_measurement_witness.py --vroid vroid.npz --mpfb mpfb.npz --results measure-out --out witness.png
python tests/test_body_anthropometry.py
```

原始 V03 交付文件 SHA 在导出脚本中固定；MPFB 官方档案的哈希同 screening.json。
没有把人体模型、研究依赖、生成 .blend 或原始 npz 入库。

## M2：局部比例、骨架同步及服装松量（2026-12-23）

三路独立核查后选用既有 VRoid V03 进行真实造形实验；不生成新角色，
不把人体关节跨度冒充标准肩峰外缘宽度。源码 `body_anthropometry.py`
增加三类红→绿反例：闭环自身二维交叉、中心落在边界、截面微扰累计
超过 ±0.1µm（原 while）。单环也须为简单轮廓，不自动补洞。
多个独立闭环互穿及未知扫描人体的解剖定位仍待独立验证。
固定源腰线 14/28/56 层 + 局部 21 次复采：49.789 → 49.755 →
49.752 → 49.752 cm，位置从 106.98 cm 收敛到 106.43 cm（模型世界 Z）。
优化期间冻结这一切面；不是 ISO 腰围地标。

### VRoid 真实 Blender 4.3.2 对照

复用 M1 的截面、V03 的绑定与皮肤/衣物接触裁判。腰部对独立截面宽深
用 C1 平滑缩放，二分校正三角面插值实际围度：10/20% 目标对应场幅
10.277/20.560%，不是直接设置比例。肩部在 T-rest 的肩带内局部平滑
横移，整个 UpperArm 后代骨链 head+tail 等量平移并保留原骨滚转和权重。
该 VRoid 骨尾朝 +Z，不能擅自当作解剖下一关节重定向。

| 试验（源 V03 同哈希） | 固定腰线 cm | 肩关节跨度 cm | 固定上躯干截面宽 cm |
| --- | ---: | ---: | ---: |
| 原始 | 49.752 | 21.736 | 23.647 |
| 腰 −10% | 44.776 | 21.736 | 23.647 |
| 腰 −20% | 39.801 | 21.736 | 23.647 |
| 肩 −10% | 49.752 | 19.562 | 22.281 |
| 肩 −20% | 49.752 | 17.389 | 20.915 |
| 组合 −10% | 44.776 | 19.562 | 22.281 |
| 只移皮肤、骨不变 −20%（负控） | 49.752 | 21.736 | 20.915 |
| 只移骨、皮肤不变 −20%（负控） | 49.752 | 17.389 | 23.647 |

上躯干宽指固定水平面（源肩关节高度下60mm）的皮肤宽，不是解剖肩峰宽。
两个负控证明骨架位置改变不等于表面比例改变。高度保持原值，肩→肘→腕
长度变化 <0.002mm；实际 1,894 个全臂链且处于形变平台的皮肤点在
静态、T-pose 下放45/90°、下放45°+屈肘60°、上举45/90°+屈肘60°
六种姿态中以源同姿态的刚体位移为独立裁判。同步时所有 P95
误差 <0.0003mm，不同步的 20% 窄肩在下放90° 达 30.739mm。
这只是刚性区对照，不证明腋下混合区变形质量或临床解剖正确。

局部混合区比较同姿态皮肤三角边（原始边长 >0.3mm）：

| 方案 | 最差长度比 | 最大长度比 | 任一姿态最多边 <0.66 / >1.50 |
| --- | ---: | ---: | ---: |
| 平滑 −10% | 0.397 | 1.189 | 4 / 0 |
| 按臂链权重 −10% | 0.379 | 1.306 | 4 / 0 |
| 平滑 −20% | 0.318 | 1.430 | 36 / 0 |
| 按臂链权重 −20% | 0.274 | 1.688 | 30 / 4 |
| 不同步 −20% | 0.314 | 2.705 | 20 / 8 |

平滑不是所有指标都占优。10% 在前五个姿态未触发阈值，第六个极端上举
仍有4条边过度压缩；20% 不推荐。C 路另独立按臂链权重测试 ±10%/+20%
同样证明刚性区同步必要，但混合区可能同时拉伸/压缩，属于负结果。
现有源网格原始存在复杂层叠；本轮保存的是相交候选计数而非全身零交面证明。

### 视觉证据比数字更重要

![M2 具体衣物松量对照，真实 Cycles](../../media/evidence/body-gt/m2-vroid-proportions.webp)

原始 / 上衣与人体同幅收腰 / 上衣 0.4 倍 / 0.1 倍 / 0 倍形变幅。
人体始终保持 −10% 腰目标和 −10% 肩目标。直接同幅收腰出现清晰深色
折叠；0.4 倍仅残留小点，0.1 倍在已渲染的正侧面和屈肘画面
未见原大折叠，0 倍也可保留衣物外形。不是自动服装拟合：原裙、鞋、领结
未重做，未证明全姿态无穿插。静态 skin/shirt 总交面对数（335）和腰区
对数（48）在各候选相同，说明总数不能单独判断该局部视觉缺陷。

选择 0.1 倍上衣场的**实验**文件，腰部 Native Shape Key 置零恢复
49.752cm 原截面，再置1逐点恢复；重开与源试算皮肤坐标最大误差
约 0.00012mm。肩关节/网格改动烘在隔离副本，不是同一个 shape key，
不能直接将独立骨架复位而假装已完整撤销。源 V03 文件 SHA 保持不变。

### B 路核对上游 Anny 局部控制，不重造基础形态

[Anny 源码](https://github.com/naver/anny/tree/8f35dc2df1c4062fd2fae86734f9705de50c0c2b)
默认 M1 调用未启用 local_changes；存在 measure-waist-circ-incr、
measure-shoulder-dist-incr、measure-upperarm-length-incr、
measure-lowerarm-length-incr（以及各自 decr）。复核真实上游压缩 target
及原始 MPFB base.obj（含 helper 顶点，非完整 Anny 求值）：

- 46 个官方原始腰路径点，腰控制 −1/−0.5/0/+0.5/+1 的围度
  65.217/70.163/75.216/80.354/85.561 cm。这不是其他 phenotype 的能力上限。
- 正向腰与肩形变共同非零18顶点，位移余弦约0.00000723；腰和上下臂
  无共同非零顶点。肩与上臂共同非零4944顶点，余弦0.673；肩与前臂0.280。
- 肩正负 target 的相加残差/较大范数45.73%，上臂30.42%，前臂33.95%，
  不能把正向幅度简单取负当另一种形态。几何方向相关不等效于量体参数相关。
  未来优先测试原生 local_changes 联合反求与 bone regressor，而非先研发新生成器。

[完整测量、姿态读数、绑定复开、上游哈希及参考](../../media/evidence/body-gt/m2-vroid-proportions.json)。
独立参考：[MakeHuman joint helpers](https://static.makehumancommunity.org/mpfb/docs/assets/basemesh_and_helpers.html)、
[MPFB rig refit](https://github.com/makehumancommunity/mpfb2/blob/master/docs/services/rigservice.md)、
[Anny 局部参数](https://naver.github.io/anny/build/shape_parameterization.html)。
复现（Blender 4.3.2，源 V03 SHA 固定，输出新目录；上游源码自行 checkout 固定 SHA）：

```sh
blender -b -P workbench/body-gt/probe_vroid_proportions.py -- --base VRoid-Character-V03.blend --out m2-out
blender -b VRoid-Character-V03.blend -P workbench/body-gt/render_vroid_proportions.py -- --out before
blender -b m2-out/M2-VRoid-combo10_loose.blend -P workbench/body-gt/render_vroid_proportions.py -- --out after --check m2-out --variant combo10_loose
python workbench/body-gt/probe_anny_local_targets.py --source /path/to/anny --out anny-local-targets.json
python tests/test_body_anthropometry.py
python tests/test_local_proportion_fields.py
```

## M3：原生局部量体控制的可达范围（2026-12-23）

Anny 0.6.2，makehuman rig、anny（三角）拓扑、LBS，固定 M1 phenotype。
四个局部参数明确限制在 [-1,1]，正反方向分别实际评估，优化器只观察原生
腰路径、肩关节中心跨度、双侧平均上下臂关节距离和原生身高（单位 m）。
这些不是临床量体定义：特别是肩关节距离不等于体表肩宽，
native waist path 不等于水平截面；基线 75.200cm vs 72.503cm。

| 单控制端点 | -1 实际变化 | +1 实际变化 |
|---|---:|---:|
| 腰路径 | -98.07mm | +102.04mm |
| 肩关节跨度 | -26.80mm | +49.80mm |
| 上臂关节距离 | -48.40mm | +69.62mm |
| 前臂关节距离 | -44.63mm | +64.50mm |

尽管 M2 观察到目标位移共享顶点，M3 的四个读取量相当解耦：
肩 -1 造成上臂距离约 -0.07mm，其他非目标读数在本轮精度下基本不变。
不能据此声称所有表面几何或其他 phenotype 也解耦。

固定臂长/身高的腰肩缩小目标：

| 请求 | 实际腰路径 | 实际肩关节跨度 | 最大目标残差 |
|---|---:|---:|---:|
| 基线 | 75.20cm | 34.36cm | -- |
| -5% | 71.44cm | 32.64cm | <0.001mm |
| -10% | 67.68cm | 31.68cm | 7.56mm |
| -20% | 65.39cm | 31.68cm | 52.33mm |

后两项失败：减小肩宽先耗尽 -1，20% 腰也触及 -1；
不允许通过越界外推报告成功。独立混合目标腰/肩 -5%、上臂 +7%、
前臂 -5% 得到 71.44/32.64/28.99/22.61cm，身高保持 173.36cm；
五个目标最大残差约 0.000027mm。该结果的 163 骨以 Blender 4.3.2
原生 Armature/LBS 重建，rest、独立肘35°、膝40°、肩局部 X -60°
及保存重开顶点最大偏差 0.000521mm。它证明源 LBS 复现，
**不是**证明动态造型无穿插/符合美术标准，更不代表 VRoid 极端比例可达。

![M3 同尺度真实投影及骨架见证](../../media/evidence/body-gt/m3-anny-local-fit.webp)

完整端点矩阵、目标残差与原生重验见
[M3 report](../../media/evidence/body-gt/m3-anny-local-fit.json)。
下一步优先以多个 phenotype 及真实风格参考定义可达域，然后才判断是否需
引入局部模板/约束，不在课程引擎中新增人体生成器。

复现（Python 环境另装 Anny 0.6.2、CPU PyTorch、NumPy、SciPy、Matplotlib；
可设置 ANNY_CACHE_DIR 到可写目录；首次模型缓存构建不计入求解）：

```sh
python workbench/body-gt/probe_anny_local_fit.py --out m3-out
blender -b -P workbench/body-gt/check_measurement_binding.py -- --input m3-out/fit-bind.npz --out m3-out/bind
python workbench/body-gt/render_anny_local_fit.py --results m3-out --out m3.webp
python tests/test_anny_local_fit.py
```

## M4：跨 phenotype 可达域及同身高风格对照（2026-12-23）

使用 M1 实际 VRoid V03 的冻结量体报告（同一个 14 平面水平腰截面代理，
不是 Anny 原生腰路径）；Anny 0.6.2 固定 gender=.65、age=.6、muscle=.5，
对 height/weight/proportions 各取 0.15/0.5/0.85，合计 27 个基础体型，
每个体型一次批量推理基线 + 四个局部控制各 ±0.5/±1，共 459 个实际评估。
局部参数范围沿用 [−1,1]。全局范围 [0.15,0.85] 是本次研究约束；并非
模型数学极限。[Anny 官方文档](https://naver.github.io/anny/build/shape_parameterization.html)
明确支持批量求值，也提醒大局部形变可能产生不合理网格。

### 1. 已测得的局部原语跨体型稳定性

| 局部维度 | 27 体型 −1 的实测区间 (mm) | +1 的实测区间 (mm) |
|---|---:|---:|
| 原生腰路径 | −99.61…−96.11 | +100.75…+103.38 |
| 肩关节跨度 | −26.80…−26.80 | +49.80…+49.80 |
| 上臂关节长度 | −48.41…−48.37 | +69.58…+69.64 |
| 前臂关节长度 | −44.78…−44.31 | +64.22…+64.67 |

以 ±0.5 的差构成局部 4×4 响应矩阵（同为 mm 单位），条件数 2.577–2.649，
最大非对角读数 0.034mm / 参数单位。所有单控制采样的原生身高变化为 0。
这支持复用四个成熟原语，但不证明任意组合的表面形态/动画质量、所有人体
参数或整个连续空间也具有这些性质。

### 2. 真实参考约束比普通加权拟合更重要

目标身高 157.915cm、腰截面 49.789cm、肩关节跨度 21.736cm，
双侧平均上/前臂 21.925/21.430cm。容差分别为 10/5/5/5/5mm。
腿与手只作留出读数，未纳入目标。A（3 全局）与 B（3 全局+4 局部）
都从两个起点进行带边界正规化最小二乘，记录停止状态、活跃边界及误差。
最小二乘最好的 A/B 实际分别把身高缩短 144.20/80.20mm，显然不是
设计目标；即使 B 的上下臂目标接近，不能把严重缩矮称为风格拟合成功。
因此补做等身高 A/B 与 C（B+两个现有 torso-scale-horiz/depth 控制）
对照；用实际 skin height 验证高度参数插值的结果。

同身高三路线结果（所选为两起点中目标 RMS 较低者，mm，正数为过大）：

| 路线 | 身高误差 | 腰截面误差 | 肩关节跨度误差 | 上臂/前臂误差 |
|---|---:|---:|---:|---:|
| A 全局 | <0.001 | +134.04 | +123.71 | +24.24 / +2.24 |
| B 全局 + 4 局部 | <0.001 | +63.05 | +75.23 | +0.41 / −0.095 |
| C B + 躯干宽深 | <0.001 | −0.045 | +0.339 | +0.007 / +0.087 |

两次 C 起点均找到五项目标误差小于 1mm 的实际解（最大 0.339/0.900mm），
尽管都达到 16 次函数求值上限，不能声称最优。**原生控制组合能突破 M3 的
缩肩上限**，不必先手写局部形变。C 的 torso-scale-horiz 约 −0.946，
肩控制约 −1，腰控制约 −0.878；同时留下大腿 +6.25mm、小腿 −28.84mm、
手关节到中指端 +33.44mm 的未拟合误差。图中 C 躯干侧缘明显趋直，
说明尺寸目标满足不等于二次元轮廓/体表质量满足；头身比、胸背/腰臀
过渡、手脚形态及衣物适配均未验证。

![M4 等身高原生拟合，真实剪影和八项误差](../../media/evidence/body-gt/m4-anny-height-fit.webp)

### 3. 真实骨架复现与独立局部应变

选中 C 的原生 163 骨及权重导入 Blender 4.3.2。rest、肘 local X 90°、
膝 world X 90°（根据 E7 解剖方向核对，确认踝向后移动）、
肩 local X −60° 和重开验证，顶点最大差 0.000413mm。
肘/肩局部轴为固定压力测试，不宣称特定解剖动作。
用以休息态关节中心为球心、半径 75mm 的三角面直接测局部主伸缩率，
对照相同 global 参数、全部局部参数归零（区域按各自的真实关节中心选取；
不是严格相同三角面 ID 的差分）。

| C 样本 | 肩 s2 p05 | 肩 s1 p95 | 膝 s2 p05 | 肘 s2 p05 |
|---|---:|---:|---:|---:|
| 同 global、无局部 | .3061 | 1.6322 | .3561 | .4508 |
| 拟合 C | .3262 | 1.8640 | .3561 | .4539 |

肩部局部压缩没有整体加重，但高分位伸长上升约 14%，仍有 4.11% 邻域
三角面 s2<.3（对照 5.10%）。膝/肘同样存在压缩，不可因 Blender
源值复现就认为没有塌陷/穿插。本轮没有执行视觉动态近景、全身自交、
DQS 或 PSD 替代比较；这些应与真实角色创作目标联动，不继续纯数值优化。

完整证据：[459 采样和 A/B](../../media/evidence/body-gt/m4-anny-reachability.json)、
[同身高三路线、局部应变和原生复验](../../media/evidence/body-gt/m4-anny-height-fit.json)。
参考 M4 提议的跨体型和留出量体设计，实际执行后得到与初始假设不同的结论。

复现同 M3 环境：

```sh
python workbench/body-gt/probe_anny_reachability.py --out m4-out
python workbench/body-gt/probe_anny_height_control.py --results m4-out
# 可单独复用既有拟合结果，只重跑原生关节压力测试
python workbench/body-gt/probe_anny_height_control.py --results m4-out --quality-only
blender -b -P workbench/body-gt/check_measurement_binding.py -- --input m4-out/height-fit-bind.npz --out m4-out/bind
python workbench/body-gt/render_anny_reachability.py --results m4-out --out m4.webp
python tests/test_anny_reachability.py
```

## M5：全身八项目标与真实头部/体表差异（2026-12-23）

重新取得 SHA 固定的原生 VRoid V03，Blender 4.3.2 导出与 M1 相同的
Body/Face 皮肤材质槽、关节坐标，确认八项共享目标重算一致（<0.1µm）。
从 M4 C 解出发，复用 Anny 0.6.2 原生大腿/小腿长度、左右手整体缩放、
手指长度控制（左右绑定为同一参数），并保留原生身高插值的实际输出核对。
7 个新增控制组 ±1 端点共 15 样本；腿长控制在身高固定时影响上身和腰围，
不能直接叠加。D 拟合 M1 八项；E 在 D 基础上再拟合三个头部与两个腰部
代理（13 项），各拟合一次，限制 22 次函数求值、原生局部 [-1,1]，
轻量参数偏移正则 .04。不是全局最优证明。

| 实测相对 V03 误差（mm） | M4 C | M5 D | M5 E |
|---|---:|---:|---:|
| 八项最大绝对误差 | 33.443 | 0.00226 | 6.562 |
| 头关节到头顶 | −62.696 | −65.043 | −32.355 |
| 头顶12%高度带横向宽度 | −50.169 | −53.081 | −20.341 |
| 头顶12%高度带前后深度 | −17.740 | −21.292 | −1.216 |
| 腰截面宽 | +14.047 | +7.942 | −2.020 |
| 腰截面深 | −19.840 | −14.594 | −2.099 |

D 达成真实皮肤身高、腰截面围度、肩关节跨度、双侧平均上/前臂、大/小腿
及中指端手长八项，每项均远小于声明容差。手整体/手指控制组合保留自由度，
未验证真实掌宽、腕宽、单指长度。E 的头部纵、横轴参数均近 +1，
但头部三个代理其中两项仍差逾 20mm，且大/小腿分别短 6.45/6.56mm，
牺牲先前合格项。**D 是尺寸目标可行样本，E 是形状探索负结果；E 不替换 D。**
头关节到头顶是骨架/几何代理而非下颌到头顶的头高，不保证两个母版同解剖定位。
头顶 12% 的宽深是真实无头发皮肤网格包围盒，不代表完整头宽/深。

![M5 实际全身正侧不同比例（A/T 休息姿态尚未统一）](../../media/evidence/body-gt/m5-anny-wholebody.webp)

![M5 实际 Blender Cycles 相同米制镜头头颈对照](../../media/evidence/body-gt/m5-anny-head-native.webp)

灰模面板取实际皮肤槽，V03 黑色眼眶来自未纳入眼球、虹膜等独立材质，
不表示角色原始模型缺眼。Anny 的头部 E 比 D 更长更宽，但仍明显继承较真实
的人类五官和头颈比例；这不是通过 8 个骨架尺寸就可以转换成的风格。

### 体表、动态质量仍有自由度与代价

复用 M1 的实际闭合截面原语，在 pelvis→chest 七个相对位置测真实宽/深、
围度、面积；三模型 21/21 截面均有效。E 腰线两维误差约 2mm，但
相对位置 0.85 的厚度 V03 17.40→E 21.90cm，0.95 的厚度 18.03→23.41cm；
腰臀区 0.10 的宽度 25.60→28.89cm。仅匹配腰线不是匹配整条曲线。

固定 D 的关节邻域三角面 ID 比较 D/E（另记录各自身关节 75mm 邻域）：
肩 local X −60° 的 s1 p95 2.089→1.935，s2 p05 .338→.363；
膝（真实踝后移的 world X 90°）s2 p05 .404→.382、严重压缩比例均约
3.56%；肘 local X 90° s1 p95 1.807→1.832。主伸缩率不检测自交或翻转，
不代表生产合格。E 原生 163 骨实际 Blender LBS 静态、三姿态、保存重开，
最大源坐标误差 .000392mm。23 项专项单测通过。

下一阶段更值得尝试保留成熟头部与身体拓扑、骨架协同的方式，或先做
固定 D 的服装适配与真实动作验证；尚未证明全部上游头脸或体表控制都无法
覆盖 VRoid 风格，不建议没有真实创作需求就开放数百个局部参数。

[完整证据](../../media/evidence/body-gt/m5-anny-wholebody.json)。复现同 M3/M4 环境
及源 V03 SHA；以下均用独立目录，不修改原模型：

```sh
blender -b -P workbench/body-gt/export_measurement_bodies.py -- --vroid VRoid-Character-V03.blend --out vroid.npz
python workbench/body-gt/probe_anny_wholebody.py --m4 m4-out/height-fit.json --reference vroid.npz --out m5-out
python workbench/body-gt/probe_anny_wholebody.py --m4 m4-out/height-fit.json --reference vroid.npz --out m5-out --quality-only
blender -b -P workbench/body-gt/check_measurement_binding.py -- --input m5-out/fit-bind.npz --out m5-out/bind
python workbench/body-gt/probe_anny_body_profile.py --vroid vroid.npz --m4 m4-out/height-fit-bind.npz --m5 m5-out/fit-bind.npz --out m5-out/profile.json
python workbench/body-gt/render_anny_wholebody.py --results m5-out --out m5.webp
blender -b -P workbench/body-gt/render_anny_head_native.py -- --input m5-out/wholebody-meshes.npz --out m5-renders
python workbench/body-gt/compose_anny_head_panel.py --renders m5-renders --out m5-head.webp
python tests/test_anny_wholebody.py
```

## V05：保留成熟二次元母版，重新分配膝位置（2026-12-23）

M5 量体数值研究已足以证明原生参数的价值和局限。V05 不换头、不重建
骨架、不新增角色；从同一 V03 SHA 出发，利用原有 99 骨、皮肤权重、
57 个面部形态键及原生 48 帧 Action，比较固定身高的小腿 +5% 造形路径。
这是体型编辑研究，不是新的通用人体生成器。Blender 4.3.2 实际执行。

**空间约束。** 用双侧真实 hip/knee/ankle 关节头的高度，固定踝、髋和
地面，只重新分配大腿/小腿；按左侧关节间欧氏距离精确计算膝升高量
（20.8mm）。对世界 Z 应用同一单调连续映射，保留 X/Y，变形带外严格恒等。
骨架只平移 rest 关节头及其原有骨尾（VRoid 尾不代表解剖下一关节），
保持局部朝向；不使用 pose 缩放。Blender [Edit Mode 说明](https://docs.blender.org/manual/en/latest/animation/armatures/bones/editing/introduction.html)
明确 rest 编辑会改变随后姿态，因此必须实测已有动作。
保留原始文件，已排除的备份网格不改；新文件内备份不再是原骨架的动态参考。

| 路线 | 左大腿 / 小腿 (mm) | 修改 Body 顶点 | 修改其他可见网格 | 90° 屈膝边长相对原版 p05 / p95 |
|---|---:|---:|---|---:|
| 原版 | 352.829 / 415.313 | 0 | 0 | 1 / 1 |
| 全区线性 | 332.072 / 436.078 | 905 | 裙、靴、带、扣 | .943 / 1.050 |
| 全区 smoothstep | 332.072 / 436.078 | 905 | 同上 | .958 / 1.040 |
| 保护服装 smoothstep | 332.072 / 436.078 | 466 | 0 | .893 / 1.067 |
| 保护服装圆角线性 | 332.072 / 436.078 | 466 | 0 | .888 / 1.073 |
| 线性网格、骨架不变（负控） | 352.829 / 415.313 | 905 | 裙、靴、带、扣 | .910 / 1.266 |

保护服装路线以实际靴的最高点 .214m 和裙的最低点 .72147m 之间为
支撑区，所有裙、靴、带、扣、上衣等（上衣在 Body 内但在支撑区外）
保持原始休息几何。不将服装一概当作身体皮肤。圆角线性采用
积分梯形的一阶导连续窗，导数上界为 1/(1−.18)，低于 smoothstep 的
1.5；理论梯度下降 DID NOT 改善本角色的动态边长分位数，不能按理论
速度/梯度宣布优胜。若优先保持服装资产，推荐保护服装 smoothstep；
若只关注局部边长，宽支撑 smoothstep 更温和。两者是不同创作约束，
并非越多缓存或参数越好。

**真实动画与身份。** 同样的源 Action 13 个采样帧（1、5、…、45、48），
左右靴相对皮肤精确三角面相交均为零；裙原有 72 对交叉/帧仍然存在，
所有方案合计 936 对，与基线面 ID 一致，没有消除原有问题。
独立双膝 60°/90° world X 压力姿态也未增加三者相交对。
这些是检测采样，不是全帧/所有动作/全配饰无穿模证明；边长相对原版
不是绝对形变质量或自相交检查。动作曲线不变不意味着步态脚底接触不变，
下一步应验证脚底约束和 IK 重新适配，而不是继续增加膝形变函数。

面部原始几何、57 个形态键坐标、动作曲线、网格拓扑/UV/材质槽/权重
契约不变；头部 ±30° yaw 与面部首个非 Basis 形态键 0.7 的
实际 Blender 顶点与基线一致。真实 Body/Face 下颈带邻近筛选发现
13 个 0.01mm 内重合顶点，权重 L1 差 0；在上述两个头部压力姿态中
这 13 对最大间距 .000358mm。只是源模型重合点证据，不代表整条接口
焊合、法线连续或任意姿态无缝。保护路线保存/重开后 Body 第13帧顶点
一致（0mm），保留独立原生 Blender 文件。

![V05 实际 Blender Cycles 同尺度对照：原版、保护服装小腿 +5%，休息与第13帧](../../media/evidence/body-gt/v05-vroid-knee.webp)

**下一阶段设计价值排序：** 1）把真实服装保护区/接触锚点用作形变约束，
有必要才重做对应衣件；2）对体型后的动作脚底、重心及动态关节做约束
重定位，不仅复制曲线；3）已有面部形态键是高价值可编辑身份，优先
继续保留；4）只在原生控制确有瓶颈时研究跨拓扑换头。无需另建角色平台。

复现（母版 SHA 同 M2；新输出目录，实际模型资产仍单独保存）：

```sh
blender -b -P workbench/body-gt/probe_vroid_knee_rebalance.py -- --base VRoid-Character-V03.blend --out v05-out
blender -b -P workbench/body-gt/render_vroid_knee_rebalance.py -- --base VRoid-Character-V03.blend --edited v05-out/V05-knee-protected.blend --out v05-pics
python workbench/body-gt/compose_vroid_knee_panel.py --renders v05-pics --out v05.webp
python -m unittest tests.test_vroid_knee_field tests.test_local_proportion_fields tests.test_body_anthropometry tests.test_anny_wholebody
```

[完整实测 JSON](../../media/evidence/body-gt/v05-vroid-knee.json)。

## V06：同一可编辑角色的衣件、动作空间与表情合成（2026-12-23）

以 V03、V05 冻结文件为输入，先独立验证四条能力再组合。所有检查均为
真实 Blender 4.3.2，不把几何轨迹压力样片当成正式着地步态。没有换头、
新骨架或自定义播放器；保留原 Action 和面部 57 形态键，生成新原生 Action。

### 1. 体型改变后保留动作空间意图

V05 固定高度、重分配大腿/小腿后直接复用 V02 FK 压力 Action，原生
48 帧真实踝点最大偏差 8.8725mm；外底原 cap 40 个同身份顶点相对
V03 同样偏离。V02 并非正常走路，原脚底本来就有入地，不把原轨迹
当作地面真值。此轮目标是只恢复原来动作的空间意图。沿用 rigcheck-tools
两骨解析式思路，但明确拒绝内、外不可达边界与退化弯曲平面，不静默钳制；
VRoid 的实际关节头构成骨段，不用人工骨尾长度。按源膝平面选解，最小旋转
对齐两骨，然后恢复足和脚趾方向。仅向独立复制的 Action 写旋转键。

| 实测 48 帧 | 原 Action 直接复用 | V06 重定位 |
|---|---:|---:|
| 最大踝误差 | 8.8725mm | 0.00163mm |
| 最大外底误差 | 8.8725mm | 0.19863mm |
| 目标拒绝次数 | 不适用 | 0 / 96 |
| 皮肤对双靴/裙交面数量、源面集合 | 基线 | 全48帧相同 |
| 重新打开、乱序帧最大外底误差 | — | 0mm |

外底残差大于踝残差：靴子混合了小腿等权重，恢复足骨姿态并不等于
刚性鞋底完全等价；实测仍低于 1mm。两骨与实际脚底方向的结果是本
资产的轨迹重定位，不代表已经修完 R6 原有 6.2/10.4mm 滑步，也未证明
IK 足底接触或任意骨架可用。下一阶段才是显式 stance / swing 的真实
Mesh2Motion 步态及世界空间接触约束。

![V06 原生外底轨迹误差曲线](../../media/evidence/body-gt/v06-motion.webp)

### 2. 可穿戴体型不是把所有服装重新投影到皮肤

对 V05 同一腰截面 497.522→522.398mm（+5%），比较四组；13 个原动作
采样帧、固定源三角、UV/权重/形态键及原 Action 保持。局部三角锚点是
参考 MPFB 对应关系的独立竞争路线，不直接引入上游实现。

| 原生路线 | 上衣 / 裙交面 | 新交面上衣 / 裙 |
|---|---:|---:|
| 原版 | 335 / 72 | 0 / 0 |
| 皮肤变化、衣件不动（负控） | 345 / 120 | 10 / 52 |
| **身体衣件同场** | 335 / 73 | 0 / 1 |
| 固定皮肤三角锚点位移 | 335 / 74 | 0–2 / 4 |

冻结衣件在真实正侧图出现可见肤色小孔；同场与锚点都消除了该处。
同场更简单，新增的一对在原裙上缘（裙片 z1.0349–1.0439m），没有
观察到可见穿出。保留该限制，不为了数字清零破坏衣服造型。原始裙
72 对集中在 20 个旧源面，当前未证明深度/可见性。优选同场原生 Body/Skirt
重开 0mm；其他附件不动。制作期可按条件决定衣件保持尺寸、同场或局部
适配，而不必将每次身体修改升级成全身服装求解。

![原生腰部四路线正侧对照](../../media/evidence/body-gt/v06-waist.webp)

### 3. 原生形态键语义组合，而非再造控制器

V04 源映射中的 Joy=target_3 在同一 V05 实际顶点上可分为
target_8 眉、target_17 眼、target_31 嘴，最大总和残差 0.000238mm；
不是根据编号猜表情。全眨眼时直接叠加 Joy=.65，实际眨眼影响区额外位移
9.747mm；只抑制眼笑后 0.143mm，同时保持嘴笑。不能把位移削减当作
眼睑拓扑闭合或无自交证明。两个真实近景有明确表情/闭眼外观。
三次眨眼、自然进入微笑和小幅转头，实际眼骨独立移动 244 个虹膜/高光
顶点，最大 3.129mm。已有 57 形态键坐标不变，脸另有原生可编辑 Action，
无需运行自定义表情系统。

![原生微笑与微笑中眨眼](../../media/evidence/body-gt/v06-face.webp)

### 4. 星形小饰品与四秒作品集成

复用 9862969 的七件星形发夹建模函数（仅将生成器目录初始化移入 main，
使其可直接 import，不复制几何）；V05 对真实外层发卡做射线候选，34
个无交候选，选定贴发位置。静态/ ±30° yaw 63 组发夹与 Hair/Face/Body
精确相交全0，刀片最小取样间隙 0.107mm（不是全连续面间距），头骨刚性
绑定重开 0mm。原始素材报告的 Round5 结果不能外推，V05 本轮实测。

在 V06 trajectory 原生文件上移植仅 Body/Skirt 同场坐标及裙形态键，
复用独立脸部 Action、V04 已验证的挥手曲线和原生发夹。24fps、96帧：
前 48 帧是源 FK 轨迹压力动作，后 48 帧保持末姿态并挥手、表情和视线。
全 96 帧双靴外底相对独立重定位/末帧保持均 0mm；13 个 Pose 采样帧
7×3×13=273 组发夹–Hair/Face/Body 相交为0，双靴皮肤交面0，原裙
腰部73对（含同场新增1对）保留；7次乱序重开场景多个实际网格最大差0mm。
本实验未测全身自交、饰品内部/任意帧、真实脚底滑动、布料物理或 VRM 导出。
原 Action 与面部坐标签名均保留。

![V06 实际 Blender Cycles 第66帧，星形发夹与挥手](../../media/evidence/body-gt/v06-performance.webp)

复现（V03/V05 SHA 与 M2、V05 证据一致，使用空输出目录，Blender 4.3.2）：

```sh
blender -b -P workbench/body-gt/probe_vroid_action_retarget.py -- --source VRoid-Character-V03.blend --edited V05-knee-protected.blend --out v06-motion
blender -b -P workbench/body-gt/probe_vroid_waist_wardrobe.py -- --repo . --base V05-knee-protected.blend --out v06-waist
blender -b -P workbench/body-gt/probe_vroid_star.py -- --repo . --base V05-knee-protected.blend --out v06-star
blender -b -P workbench/body-gt/vroid_face_performance.py -- --base v06-motion/V06-trajectory.blend --hold-body --out v06-face.blend --report v06-face.json --render-dir v06-face-pics
blender -b -P workbench/body-gt/assemble_vroid_performance.py -- --trajectory v06-motion/V06-trajectory.blend --waist v06-waist/V06-waist-same-field.blend --placement v06-star/v06-star.json --out v06-combined
blender -b -P workbench/body-gt/check_vroid_performance_parity.py -- --source v06-motion/V06-trajectory.blend --edited v06-combined/V06-character-performance.blend --report v06-parity.json
blender -b -P workbench/body-gt/render_vroid_integrated.py -- --base v06-combined/V06-character-performance.blend --out v06-frames
ffmpeg -framerate 24 -i v06-frames/f%03d.png -c:v libx264 -pix_fmt yuv420p v06-performance.mp4
python workbench/body-gt/render_vroid_trajectory_audit.py --report v06-motion/motion.json --out v06-motion.webp
python workbench/body-gt/compose_vroid_waist_panel.py --input v06-waist --output v06-waist.webp
python -m unittest tests.test_vroid_retarget_math tests.test_vroid_knee_field tests.test_local_proportion_fields tests.test_body_anthropometry tests.test_anny_wholebody
```

实测记录：[动作](../../media/evidence/body-gt/v06-motion.json)、
[服装](../../media/evidence/body-gt/v06-waist.json)、[表情](../../media/evidence/body-gt/v06-face.json)、
[发夹](../../media/evidence/body-gt/v06-star.json)、[组合](../../media/evidence/body-gt/v06-performance.json)、
[独立腿/眼部检查](../../media/evidence/body-gt/v06-face-parity.json)。发夹报告中的 builder
SHA 属于首次实验；改为 import-safe 后重新执行原生生成探针，选择同一
位置、同一候选数与0重开误差。新生成二进制模型和视频不提交仓库。
