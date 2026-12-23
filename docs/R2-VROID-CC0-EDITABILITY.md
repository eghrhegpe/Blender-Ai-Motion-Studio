# R2 降级子路线：CC0 VRoid 底座 → lochara → Blender VRM 可编辑性实测

> 状态：实验记录（2026-12-23）。接续 `docs/ROADMAP-R-EXPERIMENTS.md` 与用户对 B 路线（VRoid 完整角色复现）的最高优先级授权。
>
> **范围声明**：本机为 Linux 无 GPU 云主机，没有 VRoid Studio（仅 Windows/macOS/iPadOS GUI）。因此本轮只执行了 R2 的**降级子路线**：用 CC0 的 VRoid 样本 `AvatarSample_E.vrm` 作为外部 VRM 底座，验证下游 `lochara build/check` → Blender 渲染 → VRM Add-on 导入/局部编辑/导出/回读 → 统一 `r-acceptance/v1` 体检。**没有复现 VRoid Studio 设计步骤，也没有复现 GPT 操控 VRoid GUI 的上半段**；不能称为完整 MakerMark 复现。

## 0. 一页结论

- **满足度：部分通过。** 在 0 GPU、0 付费 API、0 人工干预、离线条件下，23.1 s 产出可展示的二次元角色 GLB（蓝发、绿裙、短靴、T-pose），并在源 VRM 路径上验证了 5/5 项局部编辑可持久化：头发换色、服装换色、删眉毛、驱动表情形态键、驱动下肢骨骼姿态。
- **能力收获（这是 R4/R0 缺的）**：一个现成的二次元女性角色基座自带 3 个网格（Face/Body/Hair）、16 个材质、156 骨（54 个人形骨 + 裙摆/弹簧辅助骨）、41 个面部形态键（42 个含 Basis）、31 条 spring / 76 个 joint / 28 collider / 12 collider group、15 个 VRM 表情组；无需自研建模就能直接进入编辑与验收。
- **代价（不能忽略）**：lochara 输出的 web-ready GLB 是**纯三角面**（quad_ratio = 0），保留 9,899 条边界边和 45,506 对求值自交（头发分层壳体 43,238 对）；UV 是 VRoid 自带的**多材质复用图集**（按材质加权重叠 0.533，原始全材质统计 0.969，UV 总面积 13.2 倍图集，不可直接当作无重叠烘焙 UV）；lochara 还会丢掉 VRM-only 数据——GLB 只剩 2 个命名形态键（blink/happy），无 spring 物理；39/41 个面部形态键被 recipe 的 `keep` 过滤掉。
- **与 R4 的分工已经清楚**：R4 MPFB 赢在四边面拓扑（1.0）、单材质 UV 干净、无参数化服装；R2 降级子路线赢在「真正像二次元角色 + 头发/五官/服装/表情/物理元数据可用 + VRM 往返可编辑」。两者离「全套 JK 少女 + 12 帧行走 + 三层穿模验收」都还有距离。

![R2 CC0 VRoid styled character contact sheet](media/evidence/r2-vroid/contact-sheet.png)

> 上图为 `lochara` 构建后的角色 GLB（正面 / 四分之三 / 背面 / 头部特写），由 CPU Cycles 渲染；lochara 自带 Eevee 渲染在本机无 GPU 无头环境下挂起 >180 s，未采用。

## 1. 结论先行：相对 R0 / R4 的位置

| 路线 | 实测产出 | 目标匹配 | 主要优势 | 主要缺口 |
| --- | --- | --- | --- | --- |
| **R0 自研基线** | 袜 648 v / 603 f + 靴 + 裙 + Anny 人 + D 路 12 帧行走；无 UV | 有袜/靴/裙/行走，无二次元头脸与上衣 | 精确三层穿模数字、可复现课程步数 | 没有单一可编辑二次元角色 |
| **R4 MPFB 2.0.18** | 19,158 v / 18,486 全四边面，137 骨，11 形态键，GLB 5.35 s；无发/衣/鞋 | 写实成人基座，非二次元，无服饰 | quad_ratio 1.0、权重干净、UV 444 岛无重叠 | 无头发/五官/上衣/百褶裙/袜/靴 |
| **R2 降级（本轮）** | 18,271 v / 26,007 tris，156 骨，16 材质，41 源形态键/2 GLB 命名形态键，31 spring，GLB 0.56 MB；VRM 编辑往返成功 | **部分**：现成二次元女性基座 + 发型/脸/裙/靴，非定制 JK，未跑 VRoid Studio | 现成二次元外观、发/脸/衣裙分层、表情与物理元数据、VRM 可编辑可导出 | 纯三角面、9,899 边界面、大量分层自交、UV 图集复用、无行走/三层穿模 |

## 2. 环境、版本与许可证

| 项 | 实测值 |
| --- | --- |
| 机器 | Linux 云主机（`vm`），无 GPU（`nvidia-smi` 不存在），无图形界面 |
| Blender | `/home/user/bin/blender`，**5.2.5 LTS** |
| Python / Node | Python 3.12.11；Node v22.24.0 / npx 10.9.9 |
| lochara | `github.com/ANonABento/lochara` @ `c0e1dd6d`，MIT；`.venv` Python 3.13；`./lochara doctor`：Blender ok、npx ok、mflux 缺、AssetFurnace 未装、VRoid Studio 缺 |
| VRM 扩展 | VRM Add-on for Blender **4.10.5**，已装于 `~/.config/blender/5.2/extensions/user_default/vrm`（`blender_manifest.toml id = "vrm"`），模块 `bl_ext.user_default.vrm` |
| CC0 底座 | `AvatarSample_E.vrm`，来自 `https://opengameart.org/content/vroid-studio-cc0-models` 的 `avatarsample_e.zip`；zip 14,959,110 B，sha256 `3b6808e241102221625380d3e5d6911efb5cd484f290bfa16955e1b65856b6b1`；解压后 VRM 17,936,516 B，sha256 `aea824cc43a95dd022a57d460ed901534a45fc2ac195f26ffc4d0d5beb0d7911` |
| 源 VRM 内部元数据 | `specVersion VRM0`，`meta.title = "ビビ"`，`author = "VRoidプロジェクト"`，`licenseName = "Other"`，`allowedUserName = "Everyone"`，`commercialUssageName = "Allow"`；与 OpenGameArt 页面标注的 CC0 并存，**再分发前需按页面与文件内条款双重复核** |
| lochara 输出 | `characters/r2-vroid-cc0/build/r2-vroid-cc0.glb` 561,036 B；raw 9,572,012 B；`edited_vrm` 16,826,360 B |
| 许可证汇总 | lochara MIT；VRM Add-on MIT/GPL-3.0-or-later；Blender GPL；CC0 样本按 OpenGameArt 页面 + 内嵌元数据；**未使用 VRoid Studio 专有客户端** |

## 3. 复现命令（从干净机器到证据）

前置：`lochara` 已 clone 到 `/home/user/sockboots-data/r-screen/repos/lochara` 并建好 `.venv`；VRM 扩展已安装到 Blender 5.2 用户扩展目录。

```bash
# ① 取得 CC0 VRoid 样本（若尚未缓存；解压目录名必须是 avatarsample_e）
cd /home/user/sockboots-data/r-screen/repos/lochara
mkdir -p vendor/vroid/avatarsample_e
curl -L --fail -o vendor/vroid/avatarsample_e/avatarsample_e.zip \
  https://opengameart.org/sites/default/files/avatarsample_e.zip
sha256sum vendor/vroid/avatarsample_e/avatarsample_e.zip
# 期望 3b6808e241102221625380d3e5d6911efb5cd484f290bfa16955e1b65856b6b1
unzip -o vendor/vroid/avatarsample_e/avatarsample_e.zip -d vendor/vroid/avatarsample_e
# 产物应为 vendor/vroid/avatarsample_e/AvatarSample_E.vrm（17,936,516 B）

# ② 一键跑完整 R2 降级子路线（建角色 → build → Cycles 四视图 → GLB 探针 → VRM 编辑往返 → 验收 JSON）
cd /home/user/motion-studio
python3 workbench/r-experiments/run_vroid_cc0_probe.py \
  --lochara-repo /home/user/sockboots-data/r-screen/repos/lochara \
  --vrm /home/user/sockboots-data/r-screen/repos/lochara/vendor/vroid/avatarsample_e/AvatarSample_E.vrm \
  --name r2-vroid-cc0 \
  --workdir build/round3/r2-vroid-cc0 \
  --out build/round3/r2-vroid-cc0/r2-vroid-cc0.json \
  --evidence-dir docs/media/evidence/r2-vroid

# ③ 校验验收 JSON（纯标准库）
python3 tools/r_screen.py \
  --acceptance docs/media/evidence/r2-vroid/r2-vroid-cc0.json --json

# ④ 回归门禁
python3 -m unittest tests.test_r2_vroid_cc0 tests.test_r_screen tests.test_docs
python3 scripts/doc_contract.py --check
python3 run_tests.py --fast
```

本轮实测验证（2026-12-23）：

- 定向回归：`tests.test_r2_vroid_cc0 tests.test_r_screen tests.test_docs` → **48 tests OK（skipped=1，5.575 s）**。
- `scripts/doc_contract.py --check` → **ok**，生成产物无漂移（`written: []`）。
- `tools/r_screen.py --acceptance docs/media/evidence/r2-vroid/r2-vroid-cc0.json --json` → **ok=true，errors=[]**。
- 完整快速门禁：`python3 run_tests.py --fast` → **1037 tests OK（skipped=1，204.816 s）**；仅覆盖单元测试，Blender/浏览器/性能套件按 fast 口径未跑。

复现坑（实踩）：

- 解压 zip 默认把 `AvatarSample_E.vrm` 放在当前目录；lochara 的 `STOCK` 要求 `vendor/vroid/avatarsample_e/AvatarSample_E.vrm`（子目录必须正确）。
- `lochara build <name>` 只搜索 `characters/` 和 `examples/` 下的角色名；不能用任意 `--path` 目录直接 build。编排脚本把角色建在 `characters/r2-vroid-cc0/`。
- **VRM 编辑探针不要加 `--factory-startup`**：用户扩展 `bl_ext.user_default.vrm` 需要正常加载；脚本里还显式 `addon_enable` 兜底。
- `lochara render`（Eevee）在本机无 GPU 无头环境下挂起；证据用 `workbench/r-experiments/render_vroid_cc0.py`（Cycles CPU）渲染，约 8 s（含 Blender 启动）。
- **优化后 GLB 的量化问题**：glTF 优化把骨骼 rest 空间量化到 bind space，Blender 导入后 `LeftUpLeg` rest 头在 z = -7.868，而网格包围盒 z = 0.001…1.413；共享姿态探针绕骨点头部旋转会对不上真实网格，所以姿态测试在**未优化的 raw GLB** 上跑（同一骨架、权重、网格），拓扑/UV/权重仍在最终优化 GLB 上量。
- Blender 的 glTF 导入器会额外生成一个 `Icosphere` 骨骼显示辅助体（不在 GLB 文件里）；探针已排除（与 lochara `stage_render` 的做法一致），否则会凭空多出 42 顶点 / 80 三角 / 42 未加权顶点。

## 4. 统一验收表（`r-acceptance/v1` 实测）

完整 JSON：`docs/media/evidence/r2-vroid/r2-vroid-cc0.json`（同时含 `glb-probe.json`、`vrm-edit-probe.json`）。所有数字来自 Blender 5.2.5 对实际网格的探针，不是手填。

### 4.1 输出 GLB（styled recipe：Mixamo 骨名、蓝发 tint、blink/happy）

| 字段 | 实测值 | 说明 |
| --- | --- | --- |
| `outputs.editable_mesh` | `true` | 3 mesh + 1 armature 可被 Blender 重开 |
| 网格 | Body / Face / Hair001；**18,271 v / 26,007 tris** | GLB 是三角化输出；Face 带 2 个命名形态键 `happy`, `blink` |
| 材质 / 贴图 | 16 材质 / 16 图像；GLB 0.56 MB | blue 发色由 recipe 烘焙到贴图；无外部依赖 |
| 拓扑 | quads 0、ngons 0、**quad_ratio 0.0**、非流形 0、边界边 9,899、退化面 0、孤立点 0 | 边界边来自 VRoid 原始分件/薄壳结构，不是导出损坏 |
| 求值自交（BVH 对） | **45,506**（Body 912 / Face 1,356 / Hair 43,238） | 分层头发壳体/睫毛/服饰内层；非 alpha-aware，不等于可见破面 |
| UV（每 mesh 均有 `UVMap`） | 岛 347；**按材质加权重叠 0.533**；全材质原始重叠 0.969；翻面 1.869%；拉伸 p95 3.961；2K 密度中位 7,743 px/m | VRoid 多材质各自复用 0–1 图集空间（Body 4 材质、Face 9、Hair 3）；Hair 总 UV 面积 13.2× 图集，属源资产设计，不适合直接当无重叠烘焙 UV |
| 蒙皮权重 | 骨 156；顶点 18,271；未加权 0；最大影响 4；平均 1.738；>4 影响 0；权重和 1.0–1.0 | 仅统计与骨同名的顶点组；156 包含 54 Mixamo 人形骨 + 裙/弹簧辅助骨 |
| 姿态（raw GLB，绕骨点世界 X） | 髋 25°：max 位移 0.3228 m，拉伸 max 1.5304 / p99 1.0404，自交 45,424；膝 -45°：0.3450 m，1.3627 / 1.0068，45,425；踝 15°：0.0406 m，1.1917 / 1.0320，45,426；组合：0.1348 m，1.5304 / 1.0798，45,425；rest 45,424（Body 752 / Face 1,301 / Hair 43,371） | 优化 GLB 的 rest 空间错位导致共享探针位移失真，改用 raw GLB；自交数几乎不随姿态变化，说明主要是分层壳体相交 |
| 三层动态穿模 | 全部 `null` | 样本没有独立袜/靴壳层，也没有 12 帧行走；本轮不测 |

### 4.2 源 VRM 的编辑 → 导出 → 回读（Blender 5.2.5 + VRM Add-on 4.10.5）

| 步骤 | 实测 |
| --- | --- |
| 源 VRM 结构 | Face 2,148 v / 3,150 f，Body 7,244 v / 11,880 f，Hair001 9,351 v / 11,676 f；Face 42 形态键（41 可驱动）；156 骨；16 材质；28 图；54 humanoid 骨；15 表情组；31 spring / 76 joint / 28 collider / 12 collider group |
| ① 头发换色 | Hair001 的 3 张基础色贴图均值 RGB：`(0.856,0.803,0.826)→(0.258,0.442,0.945)`、`(0.896,0.843,0.866)→(0.270,0.464,0.979)`、`(0.831,0.444,0.485)→(0.250,0.245,0.607)`；变化像素 100% |
| ② 服装换色 | Onepiece 基础色贴图 2048² 均值 `(0.513,0.522,0.400)→(0.114,0.146,0.221)`；变化像素 63.91% |
| ③ 删眉毛（五官局部） | 删除 `FaceBrow` 材质面对应 **160 面**（3,150→2,990），形态键仍 42 个 |
| ④ 表情驱动 | `Face.M_F00_000_00_Fcl_ALL_Joy` 0→1：最大位移 0.0238 m，62.15% 顶点移动 |
| ⑤ 绑定姿态 | `J_Bip_L_UpperLeg` 25° + `J_Bip_L_LowerLeg` -45°：Body 最大位移 0.1314 m，20.03% 顶点移动 |
| 导出 → 回读 | 导出 VRM 16,826,360 B（3.56 s）；新空场景重导入 11.42 s；Face 2,026 v / 2,990 f；Body 7,245 v / 11,880 f；Hair001 9,445 v / 11,676 f；形态键仍 42 个；骨 156；spring 31 / joint 76 / collider 28 / group 12 全保留；`FaceBrow` 剩余面 0；三项发色/服装色均值与导出前一致；Joy 驱动 0.0238 m、62.19%；腿姿 0.1314 m、20.03% |
| 物理元数据 | source 与 edited-VRM 回读均保留 31 springs / 76 joints / 28 colliders / 12 collider groups、54 humanoid 骨、15 表情组；**未做 spring 运行时模拟**，只验证元数据可读、可随 VRM 往返 |
| 编辑成功计数 | **5/5**（发色、服色、眉毛、表情、绑定） |

### 4.3 用户要求的新指标落地

| 指标 | 本轮结果 | 口径/限制 |
| --- | --- | --- |
| 首个完整角色耗时 | **23.118 s**（`lochara new` 0.954 s + build 13.896 s + Cycles 四视图 8.268 s；不含 29.5 s 的手动样本下载） | 纯脚本链路；无 VRoid Studio 设计；build 内已含 Blender 风格/优化与 check；不是「用户满意」耗时 |
| 人工干预次数 | **0**（自动链路）；下载样本算 1 次人工准备（29.5 s） | 没算用户审美审核/返工 |
| 多视角外观 | `docs/media/evidence/r2-vroid/contact-sheet.png`（正面/四分之三/背面/头特写） | Cycles CPU；Eevee 挂起 |
| 局部编辑成功率 | **5/5 = 100%**（上表） | 单项脚本改完后导出/回读验证；未测 UI/重拓扑编辑 |
| 服饰替换成功率 | 未测（N/A） | 没有第二套服装/生成器；mflux/AssetFurnace 缺失 |
| 骨骼、表情、物理骨 | 156 骨（54 humanoid）；42 形态键（41 目标）；31 spring / 76 joint / 28 collider / 12 group；GLB 侧仅留 2 个命名形态键、无 spring | 见 4.1/4.2；GLB 剥落是 lochara 文档化行为 |
| 动态穿模与 UV | UV 已量（4.1）；三层动态穿模未测（`null`） | 无袜/靴壳层与 12 帧行走 |
| 新增自研代码量 | 4 个 workbench 脚本 1,217 行 + recipe 28 + 静态测试 91 + 报告 169 = **1,505 行**；`engine/` 改动 0 行 | 只在 `workbench/r-experiments/` 实验层，不进生产运行时；见 `git diff --stat` |
| 许可与分发限制 | CC0 页面 + 内嵌 VRM `Other/Everyone/Allow` 双重登记；lochara MIT、VRM Add-on MIT/GPL；VRoid Studio 专有客户端未用 | 再分发前复核 VRoid 样本条款 |
| 从创意到满意角色总时间 | **不可测**（本轮无用户设计输入与满意确认点） | 这是下一步产品化才需要补的指标，不用脚本耗时冒充 |

### 4.4 耗时与成本台账

| 阶段 | 耗时 |
| --- | --- |
| CC0 zip 手动下载（外部准备） | 29.5 s |
| `lochara new` | 0.954 s |
| `lochara build`（style + optimise + check，含 Blender/Node） | 13.896 s |
| Cycles 四视图渲染 | 8.268 s |
| GLB 探针进程（拓扑/UV/权重/姿态） | 8.148 s（内部探针 5.627 s） |
| VRM 编辑往返进程 | 40.452 s（内部 32.424 s：import 14.343 + 编辑 2.485 + export 3.556 + reimport 11.419 + verify 0.318） |
| 完整编排总墙钟 | **71.777 s** |
| API 成本 / 人工干预 | **0 USD / 0 次**（自动链路） |

## 5. 人工干预与成本台账（逐项）

- 人工准备 1 项：从 OpenGameArt 下载 CC0 zip 并解压（29.5 s，一次性缓存）；无 EULA 勾选、无登录、无付费。
- 自动链路人工干预 0 次；角色名 `r2-vroid-cc0`；recipe 由 AI 写入并受 `workbench/r-experiments/vroid-cc0/character.json` 跟踪。
- 无 GPU；所有 Blender 阶段 CPU 完成；无云 API。
- 注意：**0 次人工干预 ≠ 用户已满意**；本轮没有审美/用途验收对话。

## 6. 失败与限制（诚实清单）

1. **没有复现完整 B 路线 / MakerMark**：VRoid Studio 只有 Windows/macOS/iPadOS GUI，本机跑不了；没有 GPT 操控 VRoid GUI 的上半段。本轮从 VRoid 导出的 CC0 样本 VRM 开始，只覆盖下游。
2. **不是定制 JK 角色**：`AvatarSample_E` 自带蓝/绿白色连衣裙与棕色系带短靴，没有百褶裙、长袜、短靴替换；没有使用 FLUX/AssetFurnace 生成部件（无 Apple Silicon/NVIDIA 依赖可用）。
3. **拓扑/UV 不适合直接烘焙**：GLB 全三角面、9,899 边界边、45,506 对求值自交（43,238 在头发）；UV 图集跨材质复用、Hair UV 覆盖 13.2× 图集、翻面 1.869%。视觉可用 ≠ 生产拓扑验收通过。
4. **GLB 丢 VRM 特性**：lochara 构建默认丢弃 spring 物理与未保留形态键；`keep=[blink,happy]` 后只剩 2 个命名形态键。若要表情/物理骨完整，只能保留源 VRM 路径，或改 lochara 导出策略（本轮未改外部仓库）。
5. **量化导致共享姿态探针失真**：优化 GLB 的骨骼 rest 头在 bind space（`LeftUpLeg` z=-7.868 vs mesh bbox z=0..1.413），不能在优化 GLB 上直接用共享探针测位移；本轮姿态用 raw GLB，已在 JSON 明示。
6. **渲染绕路**：`lochara render` Eevee 在无 GPU 无头环境挂起 >180 s（xvfb 也一样）；用 CPU Cycles 替代，风格与 lochara 原渲染不保证一致。
7. **没测**：12 帧行走、三层动态穿模、spring 运行时模拟、服装替换、重拓扑/权重编辑、真实用户「创意→满意」总时间。
8. **本机探针误差**：UV 探针是 512 光栅像素中心采样，不是精确 UV 谓词；自交是 BVH 三角重叠，不含 alpha 透明裁切；边界边是拓扑边界，不代表坏模型。

## 7. 下一步与停止判断

- **停止条件对照**：R2 完整路线仍触发第 2 条（需 GUI 才能设计底模）与第 3 条（原生成需 Apple Silicon/NVIDIA），但**降级子路线**不依赖 GUI/GPU 已跑通；R3 淘汰、R1 等 EULA、R4 仍保留。R2 降级子路线不触发 1/3/4/6/7；第 5 条拓扑/UV/自交确实弱于 R4，但其外部价值在于现成二次元资产，不再继续堆样式迭代。
- **不要继续做的事**：不要继续围绕 CC0 样本调颜色/部件摆放；不要为了把 R2 指标做好而去重写 lochara 或自研角色编辑器。
- **下一步优先级建议**：
  1. **C 路线小实验（外部底座 + 自研服饰）**：把现有自研蝴蝶结/JK 裙/袜/靴资产适配到该 CC0 骨骼的 Mixamo 命名（Head/Hips/LeftUpLeg 等），先验证「复用外部角色 + 保留 Motion Studio 服饰知识」是否比继续自研人体更省事。需要先盘点仓库现有服饰 GLB/课程数据是否可导出。
  2. **A 路线小实验（MPFB2 target delta 裁判）**：用公开许可的 CC0 target delta 对照 E4 人体语义控制的方向/区域/串扰；不碰现有引擎。
  3. **完整 B 路线**：如坚持复现 MakerMark，需要 Windows/macOS 桌面或人工提供 VRoid Studio 导出 VRM（设计步骤 1 次人工），再回到本报告的自动化下游；GPT 操控 GUI 的可行性需要单独实验，不能假定 Linux 可替代。
- **本报告不宣布统一任务完成**：目标仍是「可编辑二次元 JK 少女 + 头发/五官/上衣/百褶裙/长袜/短靴 + 12 帧行走 + 三层穿模」；本轮只证明了外部 CC0 VRoid 基座在二次元可编辑性上明显优于 R4 默认人体，且下游自动化链路已打通。