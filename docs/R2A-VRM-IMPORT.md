# R2a：CC0 二次元 VRM 离线导入与 JK 少女组装实验

> 状态：实验记录（2026-12-23）。对应路线 **R2a**（现成 CC0 二次元 VRM 直接导入 Blender，不装 VRoid、不跑 lochara 生成模块），本轮由 Linux CPU 云主机无头完成。
>
> 证据：`workbench/r-experiments/screening.json`（R2a 条）、`build/round4/r2a-cc0-jk-girl.json`（`r-acceptance/v1`，ignored）、`build/round4/r5-bow-transfer.json`（R5 最小验证，ignored）。脚本：`workbench/r-experiments/run_r2a_vrm.py`、`workbench/r-experiments/run_r5_bow_transfer.py`。

## 1. 结论先行

- **技术验收：部分通过（可交付）**。`build/round4/jk-girl-cc0.blend`（18,313,432 B）可打开、可改网格/骨/形态键，重开验证通过（Armature + Body + Face + Hair001，99 骨）；GLB 导出 13,355,712 B；Workbench 多视角渲染 5 张。权重全部 ≤4 影响、归一化、无未加权顶点。
- **创作验收：待人工评价**。渲染里是一个完整的二次元 JK 少女（双马尾 + 猫耳、五官、衬衫 + 背心、橙色领结、百褶裙、过膝袜、乐福鞋）；按第 5 节清单做人工 1–5 档打分，本轮不建自动审美评分。
- **第二轮时的两条硬缺口（第三轮已部分解决）**：① 鞋是乐福鞋不是短靴（第三轮已并入 V02 短靴）；② 袜是腿皮肤贴图（`Bottoms` 槽只有裙，没有袜几何），第三轮用纹理遮罩延展为过膝外观，仍非独立袜几何，所以「袜–靴」独立网格穿模层仍不成立。第二轮原文：本轮已用 Blender 原生 `separate(type='MATERIAL')` 把 `Body` 拆成 `Part_Body / Part_Tops / Part_Skirt / Part_Shoes / Part_Tie` 五个独立对象（UV、顶点组、权重、材质槽、Armature 修改器全部保留，见 §15），并确认服装下面是完整人体（44 个连通壳、7,732 面，无 Body Mask，见 §15）。
- **本轮新增（2026-12-23 第二轮）**：精确三角谓词重算自交（24,560 对，其中真实同壳自交仅 25 对，见 §13）；MToon + EEVEE 出 5 视角正确二次元外观（橙瞳/高光/发丝高光，见 §14）；刘海缩短 15%、裙长 +5 cm、参数化不对称蝴蝶结（`bow_asym` 变体重放，不是缩放烘焙网格）、12 帧行走动画 + 逐帧动态穿模审计（见 §16）。
- **第三轮（2026-12-23 收口统一角色）**：自交分类改为客观命名（`near_contact_candidate` / `inter_component_intersection` / `intra_component_intersection`，读数仍 24,560）；V02 短靴并入 R2a，交付一个统一可编辑角色 `build/round5/jk-girl-unified.blend`（Body/Face/Hair/Hair_Strand_L/Tops/Skirt/Bow_Asym/Boot_L/Boot_R + Armature，含刘海/裙长 shape key 与 `Walk_M2M_Female_CC0`）；过膝袜用 V01 纹理遮罩模板扩展（248,066 texel，3.318 s），新增左侧发束（42 v / 38 f）；VRM 导出 17,445,332 B 并重导入 99 骨/57 形态键通过；`boot-sole` 课程靴直接适配负结果（单侧最少 133 对皮肤交面）未采用，详见 §19–§20。
- **并行验证分支（§21，未并入统一文件）**：在 round4 编辑基线 `jk-girl-edited.blend` 上独立合入 V02 短靴 + V03 课程饰带/扣件，输出 `build/round4/jk-girl-edited-boots.blend`；rest + `Walk_12f` 12 帧中靴–皮肤/裙/自交、饰带–皮肤/裙、扣件–皮肤/裙全 0，既有对象指纹逐位不变；不把该 12 帧结论外推到 round5 的 M2M 34 帧步态。
- **第三轮续作 R6（2026-12-23 观感改善）**：基线 `build/round5/jk-girl-unified.blend` 保持不动，新增 `build/round6/jk-girl-polished.blend`（17,834,554 B）：① `Hair_Strand_L` 由棕色单带改为 3 束黑发 MToon 发片（160 v / 142 f，复用原黑发材质）；② 保留 V02 鞋面 + 新增分层外底/沿条/后跟/鞋口/双环带铜扣/鞋带饰件（每侧 ≈650 v/410 f），深咖皮革+橡胶底；③ 过膝袜白斑根因定位为 **旧栅格漏刷 + ShadeMultiply 未同步 + Body 材质 `Matcap_Rim` factor=1 的膝部高光**三层叠加，新图全腿脚 1876 面 2× 超采样重绘并清零 Body MatCap 后无白斑/接缝；④ 33 帧原地行走按最低靴底逐帧贴地并加 0.995 m/s 移动地面网格，输出侧视/斜视 mp4+gif。实测 0.476 s 重定向不变，润色 4.8 s；详见 §22。
- **R5 最小验证已顺手做完**：Motion Studio `bow` 课程产物替换了角色的蝴蝶结（删 214 面、装 1,846 面四边面蝴蝶结、绑 `J_Bip_C_UpperChest`、随胸骨刚性运动），详见第 7 节。
- **耗时/成本**：R2a 全流程 36.4 s、0 人工干预、0 API 成本；R5 8.3 s。

## 2. 环境与版本

| 项 | 值 |
| --- | --- |
| 机器 | Linux x64 云主机，无 GPU（`nvidia-smi` 不存在） |
| Blender | 5.2.5 LTS（build 2026-11-24，`/home/user/bin/blender`） |
| VRM add-on | `vrm` 4.10.7，来自 extensions.blender.org，zip sha256 `7ff779e615dba3d67ca1f095d4011f4c9af3653f2c1ea9224cda25fc835e90ff`，Blender 4.2.0–5.4.0，SPDX MIT + GPL-3.0-or-later |
| 角色底模 | `Base_Female.vrm`（zip sha256 `bf2717cff70b40a278df56e137dbb699c6499551096fa4c005e9aeca1de68eb3`，VRM sha256 `1995f174f6c8f2211f3c56c9e5fe4f9daf27ee5e648f129479582a259238149b`，16,323,872 B） |
| 头发供体 | `HairSample_Female.vrm`（zip sha256 `e00fc6618d37e03c501025a34fe599a0f0c9a3d2260415c26b194197def5bbe4`，VRM sha256 `d9ef39f04e54b3684d31a8db47efe4c2537b80f1bc15dedce3ae3d1d2acebda2`，17,954,972 B） |
| 来源 | OpenGameArt 镜像 `https://opengameart.org/content/vroid-studio-cc0-models`（`base_female.zip`、`hairsample_female.zip`）；pixiv VRoid FAQ `https://vroid.pixiv.help/hc/en-us/articles/4402614652569-Do-VRoid-Studio-s-sample-models-come-with-conditions-of-use` |
| 许可证 | **CC0 1.0**：两文件 VRM meta `licenseName=CC0`、`allowedUserName=Everyone`、可商用/可改/可再分发；VRoid FAQ 的 CC0 列表含 Base models 与 HairSample_Female；OpenGameArt 页面 License 字段 CC0。无账号、无 EULA、无闭源客户端 |
| 本地缓存 | `/home/user/sockboots-data/r-screen/vrm/{base_female,hairsample_female}/`、`/home/user/sockboots-data/r-screen/dl/vrm-4.10.7.zip` |

## 3. 复现命令

```bash
cd /home/user/motion-studio-sockboots

# 0) 一次性：离线安装 VRM add-on（不要在脚本里调用 --factory-startup / read_factory_settings，否则扩展不加载）
/home/user/bin/blender --command extension install-file -r user_default -e \
  /home/user/sockboots-data/r-screen/dl/vrm-4.10.7.zip

# 1) R2a：导入 Base_Female + HairSample_Female → 移植头发 → 体检 → 渲染
/home/user/bin/blender -b -P workbench/r-experiments/run_r2a_vrm.py -- \
  --bf-vrm /home/user/sockboots-data/r-screen/vrm/base_female/Base_Female.vrm \
  --hf-vrm /home/user/sockboots-data/r-screen/vrm/hairsample_female/HairSample_Female.vrm \
  --out build/round4/r2a-cc0-jk-girl.json --workdir build/round4

# 2) R5：构建 bow 课程产物并替换蝴蝶结
python3 studio.py preview bow
/home/user/bin/blender -b -P workbench/r-experiments/run_r5_bow_transfer.py -- \
  --base build/round4/jk-girl-cc0.blend --bow build/bow/preview/output/bow/model.blend \
  --blend-out build/round4/r5-jk-girl-ms-bow.blend \
  --json-out build/round4/r5-bow-transfer.json --render-dir build/round4/renders

# 2b) R5b：参数化不对称蝴蝶结（bow_asym 变体，真实重放骨架 → 新形态）
cp courses/bow/variants/bow_asym.json build/bow-asym.json
python3 engine/native_replay.py build/bow-asym.json --out build/bow-asym-replay.py
/home/user/bin/blender -b --factory-startup --python-exit-code 1 -P build/bow-asym-replay.py -- --output build/bow-asym-native
/home/user/bin/blender -b -P workbench/r-experiments/run_r5_bow_transfer.py -- \
  --base build/round4/jk-girl-cc0.blend --bow build/bow-asym-native/model.blend \
  --blend-out build/round4/r5b-jk-girl-bow-asym.blend \
  --json-out build/round4/r5b-bow-asym-transfer.json \
  --render-dir build/round4/renders/r5b-asym \
  --bow-label "courses/bow/variants/bow_asym.json" \
  --bow-artifact-label "build/bow-asym-native/model.blend (native_replay)"

# 3) MToon + EEVEE 真实二次元观感（5 视角；宿主 PIL 3x3 中值滤波去软件 GL 亚像素采样斑点）
/home/user/bin/blender -b build/round4/jk-girl-cc0.blend -P workbench/r-experiments/render_r2a_mtoon.py -- \
  --out-dir build/round4/renders/mtoon_raw --json build/round4/r2a-mtoon-render.json

# 4) 原生按材质槽拆分 Body（5 个独立对象；校验 UV/权重/材质槽/Armature）
/home/user/bin/blender -b build/round4/jk-girl-cc0.blend -P workbench/r-experiments/partition_r2a_parts.py -- \
  --blend-out build/round4/jk-girl-parts.blend --json build/round4/r2a-partition.json \
  --render-dir build/round4/renders/partition

# 5) 创作任务：刘海缩短 15% / 裙长 +5 cm / 装不对称蝴蝶结 / 12 帧行走 + 逐帧穿模
/home/user/bin/blender -b -P workbench/r-experiments/r2a_creative_edits.py -- \
  --base build/round4/jk-girl-parts.blend --bow-blend build/round4/r5b-jk-girl-bow-asym.blend \
  --blend-out build/round4/jk-girl-edited.blend --json build/round4/r2a-creative.json \
  --render-dir build/round4/renders/creative

# 6) 修改后角色的 MToon + EEVEE 观感与行走帧
/home/user/bin/blender -b build/round4/jk-girl-edited.blend -P workbench/r-experiments/render_r2a_edited_mtoon.py -- \
  --out-dir build/round4/renders/creative/mtoon_raw --json build/round4/r2a-creative-mtoon.json

# 7) 校验
python3 tools/r_screen.py --screening workbench/r-experiments/screening.json \
  --acceptance workbench/r-experiments/acceptance_template.json \
  --acceptance build/round4/r2a-cc0-jk-girl.json --check-local
```

产出（均在 ignored 的 `build/round4/`）：`jk-girl-cc0.blend`（18,313,432 B）、`jk-girl-cc0.glb`、`renders/jk-girl_*.png`、`renders/mtoon/jk-girl-mtoon_*.png`、`r2a-cc0-jk-girl.json`、`r2a-mtoon-render.json`、`r5-jk-girl-ms-bow.blend`、`r5-bow-transfer.json`、`renders/r5-ms-bow_*.png`、`r5b-jk-girl-bow-asym.blend`、`r5b-bow-asym-transfer.json`、`renders/r5b-asym/*.png`、`jk-girl-parts.blend`、`r2a-partition.json`、`renders/partition/*.png`、`jk-girl-edited.blend`、`r2a-creative.json`、`r2a-creative-mtoon.json`、`renders/creative/**`。

## 4. 技术验收表（R2a vs R0 / R4）

| 指标 | R2a（本实验） | R0（自研基线） | R4（MPFB） |
| --- | --- | --- | --- |
| 可编辑网格 | 是：`.blend` 重开 OK（Body/Face/Hair001 + Armature），GLB 13.4 MB；**已按材质槽原生拆成 5 个独立对象**（`Part_Body/Tops/Skirt/Shoes/Tie`，checks 11/11 true） | 是（课程 JSON 重放） | 是（`.blend`/`.glb`/`.obj`） |
| 顶点 / 面 | 19,654 / 26,794 | 648 / 603 | 19,158 / 18,486 |
| 四边占比 | **0.0**（全三角） | 0.9818 | **1.0** |
| 非流形 / 退化 | 0 / 36（Hair001） | 0 / 0 | 0 / 0 |
| 自交（精确三角谓词，排除共享顶点邻接） | **24,560 对**：`near_contact_candidate` 20 + `inter_component_intersection` 24,515 + `intra_component_intersection` 25（Body 1,313 = 1,288 跨壳 + 25 同壳；Face 1,162 = 1,154 跨壳 + 8 近接触；Hair 22,085 = 22,073 跨壳 + 12 近接触）。旧 BVH AABB 数 24,573 保留在 per-mesh `self_intersection_pairs_bvh_overlap` | 0 | 32（眼球/睫毛区） |
| UV | Body 182 岛 / 重叠 0.952 / 翻面 0.024 / stretch_p95 2.76 / 2K 密度 1995.9；Face 35 岛 / 重叠 0.963；Hair 264 岛 / 重叠 1.0 / stretch_p95 4.10 | 无 UV（仅 smart-project 对照） | 444 岛 / 重叠 0 / 翻面 0 / stretch_p95 11.99 / 2K 1062.7 |
| 骨数 | 99（83 基础 + 16 `HairJoint` 发骨；裙 12 根 `J_Sec_*Skirt` 骨） | 104（Anny） | 137 |
| 未加权顶点 | 0 | —（以 C 路报告为准） | 0 |
| 最大影响 / >4 占比 | 4 / **0.0%** | — | 8 / 20.54% |
| 权重和 | 1.0（Body 平均 2.442、Hair 平均 1.296、Face 1） | — | 0.9998–1.0 |
| 形态键 / 表情 | Face 56 个表情形态键 | 0 | 11（体型） |
| 姿态测试 | 髋 25° max 2.0818 / p99 1.0816；膝 −45° 1.8702 / 1.0039；踝 15° 1.1971 / 1.0032；组合 2.0818 / 1.1263 | 逐姿态见 C 路报告 | 髋 1.754 / 膝 1.505 / 踝 1.224 / 组合 1.754 |
| 三层动态穿模 | **未测**：袜/鞋/裙/上衣/蝴蝶结是 `Body` 材质槽，无独立袜/靴对象 | 有（D 路 worst_table） | 未测（无服饰） |
| 耗时 | 36.4 s（导入 10.9+12.5、导出 1.8、探针 2.4、渲染 7.0、重开 0.9） | B 130.76 s / D 111.5 s | 5.35 s |
| 人工干预 / API 成本 | 0 次 / 0 USD | 0 / 0 | 0 / 0 |
| 生成后可修改性 | 可改网格/材质槽/骨/形态键；无参数化“重生成某部件” | 课程步进可重放 | 可改网格/骨/形态键 |
| 许可证 | CC0 1.0 | 仓库 MIT + Anny Apache/CC0 | 代码 GPLv3 / 资产 CC0 |

组装事实：头骨高差 −0.03432 m（两资产头部形状一致、身高不同），16 根 `HairJoint` 骨随头发迁入，`Body` 中 394 个原 `HairBack` 面被删除以免露出底发；骨 83→99。

`Body` 材质槽分布：Body_SKIN 7,732 面（z 0.016–1.595）、Tops 2,066 面（z 0.890–1.369）、Accessory_Tie 214 面（z 1.244–1.319）、Bottoms 700 面（z 0.722–1.051，含裙与袜）、Shoes 540 面（z −0.0002–0.090）。**没有独立袜/靴对象**是三层穿模的第一缺口。

## 5. 创作验收记录（待人工打分）

多视角 Workbench 渲染（`build/round4/renders/`，720×1080 或 900×900，STUDIO 光 / TEXTURE 色）：

| 视角 | 文件 | 观察 |
| --- | --- | --- |
| front | `jk-girl_front.png` | 双马尾 + 猫耳、白衬衫短袖 + 藏青背心 + 橙色蝴蝶结、藏青百褶裙、黑色过膝袜、黑色乐福鞋；T-pose |
| right | `jk-girl_right.png` | 侧面发片贴合头部，裙摆与袜筒轮廓干净，鞋跟低 |
| back | `jk-girl_back.png` | 后脑发片完整，无底发外露；背心/裙/袜背面连续 |
| left | `jk-girl_left.png` | 与右侧对称 |
| face | `jk-girl_face.png` | 刘海/侧发/猫耳清晰，领结层次正常；**眼睛虹膜/高光在 Workbench 下显示灰白**（Workbench 不支持 MToon 透明/遮罩混合，贴图与几何本身完好） |

### 5.1 MToon + EEVEE：正确的二次元外观

VRM Add-on 4.10.7 给 `Body/Face/Hair001` 保留了 **23 个 `VRM Add-on MToon 1.0` 材质组**与 **6 个 `MToon Outline` geometry-nodes 修改器**。用 Blender 5.2.5 EEVEE（`BLENDER_EEVEE`，16 TAA samples，世界背景 0.83/0.86/0.90×0.75，单 Sun 2.6）直接渲染这些 MToon 组：

| 视角 | 文件（`build/round4/renders/mtoon/`） | 观察 |
| --- | --- | --- |
| front | `jk-girl-mtoon_front.png` | 橙棕色虹膜与高光、肤色、发丝高光、白衬衫/藏青背心/橙领结、黑袜与乐福鞋全部正确；二次元平涂 + 暗色描边 |
| right / left | `jk-girl-mtoon_right.png`、`jk-girl-mtoon_left.png` | 侧脸轮廓、双马尾层次、裙褶与袜筒连续 |
| back | `jk-girl-mtoon_back.png` | 后脑发片完整、无底发外露；领口/裙/袜/鞋背面正常（颈后有细碎皮肤/发尖间隙，属原模型壳间隙，未修） |
| face | `jk-girl-mtoon_face.png`（600×600） | 眼睛不再是灰白：橙色虹膜 + 白色高光 + 睫毛/眼线分层清晰；猫耳内粉、刘海发丝高光可见 |

- 耗时：5 视角合计 **71.12 s**（front 13.3 / right 11.9 / back 12.6 / left 12.3 / face 21.0 s），无 GPU。
- 渲染限制（如实记录）：EEVEE 在无 GPU 的软件 GL 下对亚像素 UV 细碎三角出现 1–2 px 亮斑（同一材质换成 Emission-only 仍出现、换纯色/检查贴图消失、Workbench 同机同贴图无斑点），判定为 EEVEE 在该后端的纹理 LOD 采样斑点；后处理只做 **PIL 3×3 中值滤波** 抑制，不做调色/磨皮/审美评分。原始图在 `build/round4/renders/mtoon_raw/`。
- 证据 JSON：`build/round4/r2a-mtoon-render.json`（`schema: r2a-mtoon-render/v1`；`mtoon_materials=23`、`mtoon_outline_modifiers=6`、`engine=BLENDER_EEVEE`、samples=16）。

人工评价档（1–5，待用户填）：二次元风格 __；辨识度 __；脸型/眼睛/发型还原 __；上衣轮廓 __；百褶裙轮廓 __；长袜 __；短靴（缺，乐福鞋）__；多视角一致性 __。

## 6. 人工干预与成本台账

| 步骤 | 人工操作 | 耗时 |
| --- | --- | --- |
| 找资产并核对许可 | 人工选源（OpenGameArt 镜像 + VRoid FAQ + VRM meta 三处一致） | 一次性，不计入自动流程 |
| 下载 zip / add-on zip | 无（脚本 curl） | 一次性 |
| 导入、移植头发、探针、渲染、保存 | **0 次人工干预** | 36.4 s（精确自交重算后 37.4 s） |
| R5 蝴蝶结拟合 | 1 个手工设定参数（统一缩放 + 平移，由 bbox 算术给出） | 8.3 s（+ ~25 s 构建 bow 预览）；重算后 8.6 s |
| R5b 不对称蝴蝶结（`bow_asym`） | 0 次人工干预（参数由 `RibbonSpec` 变体给出；仍只有统一缩放/平移手工拟合） | 8.8 s + 原生重放 ~4 s |
| MToon + EEVEE 5 视角 | 0 次人工干预（加一步宿主中值滤波） | 71.1 s |
| Body 原生按材质槽拆分 + 校验 + 2 张渲染 | 0 次人工干预 | 5.8 s |
| 创作任务（刘海/裙长/不对称领结/12 帧行走/穿模/10 张 Workbench 渲染） | 0 次人工干预 | 13.5 s |
| 修改后角色 MToon + EEVEE（6 张：正面/脸/4 行走帧） | 0 次人工干预 | 64.2 s |
| API 成本 | 0 USD | — |

## 7. 失败与限制

1. **短靴已并入统一角色**：`build/round5/jk-girl-unified.blend` 用 V02 短靴替换乐福鞋，旧鞋在排除集合（§19.1）；`boot-sole` 课程靴壳直接适配为负结果（§19.2），未被采用。并行分支 §21 只在 V02 短靴上叠加课程饰带/扣件并做 12 帧逐帧精确穿模，未并入统一文件。
2. **服饰已可独立，但袜仍不是几何**：`Body` 已按材质槽原生拆成 5 个对象（§15）；第三轮过膝袜是纹理遮罩延展（§19.3），没有独立袜网格，因此三层穿模的「人体–袜 / 袜–靴」独立网格层仍不成立。
3. **全三角网格 + VRoid 镜像/共享 UV**：UV 重叠比 0.95–1.0、翻面 2.4%、stretch_p95 2.76–4.10；对烘焙/重拓扑不友好（卡通渲染本身没问题）。
4. **自交读数要客观分层**：精确三角谓词（排除共享顶点邻接）下 24,560 对中 24,515 对是跨连通壳相交（`inter_component_intersection`）、25 对是同壳相交（`intra_component_intersection`，全在 Body：Body_SKIN–Body_SKIN 20 + Tops–Tops 5）、20 对是近接触候选（≤0.5 mm）。分类只描述几何，不自动推断“合理设计/真实穿透”。
5. **行走动画已做但很简**：`Walk_12f` 12 帧/24 fps 只给 10 根腿/臂骨设绕世界 X 的旋转关键帧（key 1/4/7/10/13），无 root motion、无髋部起伏、无裙骨/发骨弹簧物理；因此动态穿模只代表该简化步态（§16）。
6. **头发物理只有骨与权重**：16 根 `HairJoint` 已迁入并带权重，未配 Blender 弹簧/物理约束。
7. **Workbench 下眼睛灰白已由 MToon + EEVEE 解决**：EEVEE 渲染 MToon 组后虹膜/高光/发丝高光正确（§5.1）；软件 GL 下的 1–2 px 采样斑点用 3×3 中值滤波抑制。
8. **资产为 VRoid 0.14 早期导出**：无 `.vroid` 工程，不可用现代 VRoid 重新参数化编辑。
9. **R5/R5b 仍是配饰级替换**：对称+不对称蝴蝶结都做了；课程产物无纹理、无 UV 展开；绑定是 100% 刚性权重，不适合布料；不对称款由 `bow_asym.json` 重新重放生成（左 4 段深缺口/右 2 段浅缺口，实测左右半幅高度 100.7 mm vs 70.2 mm，差 30.5 mm），**不是**从对称烘焙网格直接拉形。

## 8. 下一步与停止判断

对照路线图第 7 节：R2a 未触发任何项目级停做条件（许可证 CC0、可交付物真实存在、非重复实现、36 s 成本低），**继续作为 P0**。

下一步（按核心验收任务优先级）：
1. ~~按材质槽拆分 Body~~ **已完成**（§15）；~~过膝袜外观~~ 已用纹理遮罩延展完成（§19.3，**仍是纹理级**）；**仍缺**：独立过膝袜网格与袜–靴独立层穿模验收。
2. ~~制作/替换短靴到 R2a 成品~~ **已完成**（§19.1 统一角色合入 V02 短靴；§21 并行分支额外验证课程饰带/扣件与 12 帧零新接触）；`boot-sole` 课程靴壳直接适配为负结果（§19.2），不重做 foot-last 算法。
3. ~~加 12 帧行走动画~~ **已完成**（§16）；第三轮已用 CC0 Mesh2Motion 重定向为 34 帧 `Walk_M2M_Female_CC0`（§20），**仍缺**该 34 帧步态的逐帧自动穿模统计、脚底 IK 与裙/发物理。
4. 创作验收：请用户按第 5 / 5.1 节给 1–5 档评分（MToon+EEVEE 图为准），决定是否保留猫耳/白蝴蝶结。

## 9. 后续：并非所有服装都能按材质拆出独立网格

用 SHA-256 与 §2 一致的原始 `Base_Female.vrm`，在 Blender 4.3.2 的内置 glTF 导入器中独立复验（不改原文件，不依赖 VRM 扩展）。`Body` 的六个材质共 11,646 个面；位置按 1µm 网格分组仅用于诊断 UV 接缝，不实际焊接，也不证明水密。

| 材质 | 面数 | 同材质位置边连通分量 | 结论 |
| --- | ---: | ---: | --- |
| Tops | 2,066 | 1 | 原生上衣分区可作为替换候选 |
| Accessory_Tie | 214 | 4 | 与已有 R5 领结替换路径一致 |
| Bottoms | 700 | 1 | 全部位于 Z=0.72147–1.05098m，仅裙区；不能从这个槽拆出袜筒 |
| Shoes | 540 | 2 | 左右各 270 面且位置边计数闭合，可先评估鞋型 |
| Body_SKIN | 7,732 | 12 | 主体 7,186 面有 26 条位置边界，不能宣称人体水密 |

材质之间无共用原始索引边，也没有 1µm 位置网格下的共边；但不是无穿插证明。0.10–0.40m 的 534 个人体皮肤材质面 UV 中心采样全部取到深色（RGB 各通道 <0.25、alpha >0.95）；0.55–0.72m 的 290 个面全部不满足深色条件，颜色近肤色。结合裙槽高度，这表明现有深色袜外观来自皮肤纹理，不是独立袜网格。皮肤截面在 0.025–1.575m 的全部抽样高度均有三角形横截，但尚不可据此证明遮挡下人体完整。

**创作决策**：不对 Bottoms 执行盲目按材质拆袜。先使用独立鞋/上衣/裙分区做可逆替换；需要真实袜几何时，先处理底模原袜纹理，再外加独立袜网格。原 UV、材质、骨骼保持原始备份。无需另造角色文件格式。

复现（原始 VRM/纹理不入库）：

```bash
blender -b --factory-startup --python-exit-code 1 \
  -P workbench/r-experiments/probe_vroid_material_layers.py -- \
  --vrm /path/to/Base_Female.vrm --out build/round4/material-layers.json
blender -b --factory-startup --python-exit-code 1 \
  -P workbench/r-experiments/probe_vroid_material_layers.py -- --self-test
```

[实际测量](media/evidence/r2-vroid/material-layers.json) 仅为原始底模静态材质/拓扑/纹理诊断，不是 R2a 组装后的动态碰撞、纹理重绘或拆分成衣验收。

## 10. V01：真实角色的可逆裙鞋分离、裙长与纹理袜编辑

基于已核对 SHA-256 的原始 Base_Female.vrm（同 §2），Blender 4.3.2 内置 glTF 导入实测；不是带移植发型与课程领结的 R2a 成品。原有 83 骨保留（包含 12 个裙骨节点，其中 6 个末端节点）。原 Body 全量保留在排除渲染的 Original collection，编辑副本使用原生 Separate 操作，三个来源整数属性记录顶点、面、循环身份；不重绑、不焊接。分件对象名使用物理 X 符号避免误标左右。

| 结果 | 读数 |
|---|---|
| 裙、负 X 鞋、正 X 鞋 | 700 / 270 / 270 面 |
| Body 剩余 | 10,406 面；合计 11,646 面、34,938 loops 全部保持 |
| 原顶点坐标、逐顶点骨权重、UV 与面角 | 精确一致；原始自定义角法线误差 0 |
| 站姿、髋25°、膝−45°、组合、裙骨局部动作 | 4 个对象 × 5 姿态最大求值位移误差 0mm；源姿态本身实际变化最大 20.926–410.077mm（非空动作） |
| 存档重开 | 组合/裙骨/站姿 12 组对照误差 0mm；可恢复原版 |
| 裙长 | 独立原生 Shape Key 最大下移 35.000mm，最上方30mm腰带区0mm；人体/两鞋不变，回零恢复 |
| 原袜换色 | 2048² 原图保留，腿部 UV texel 中心遮罩+深色不透明阈值，只修改 662,444 像素；遮罩外像素和 alpha 均不变，独立图像已打包 |
| 同镜头真实 Cycles 480×640 | 原 Body vs 分件默认态 0 像素差异；裙长+换色后 29,689 像素变化 |

![V01 原始与编辑后（真实 Blender Cycles）](media/evidence/r2-vroid/v01-before-after.webp)

复现（源 VRM 或符合相同材质条件的现有 .blend；本轮实际验收原始 VRM）：

```bash
blender -b -t 2 --factory-startup --python-exit-code 1 \
  -P workbench/r-experiments/probe_vroid_reversible_outfit.py -- \
  --source /path/to/Base_Female.vrm --blend build/Character-V01.blend \
  --report build/v01-report.json --preview-dir build/v01-preview
```

打开生成的 .blend，选择 Skirt > Object Data > Shape Keys > Hem +35mm；选择 Body > Custom Properties > SockTint（0 原色、1 蓝绿色）。两者初始为0，均无需脚本即可编辑。鞋为独立网格但尚未替换鞋型。原始备份和编辑副本不用同时显示；材质仅复制本次编辑的皮肤和新图像，裙鞋原材质仍共享，后续材质编辑应先复制。该遮罩是针对这一个资产的 UV 与颜色证据，不是通用袜分割器；没有移除原袜、重建裸腿肤色、改变袜长，也未验收新裙长在动态动作中的碰撞。保留 E6 独立全袜研究，不将它作为角色创作交付的前置条件。

[真实测量 JSON](media/evidence/r2-vroid/v01-reversible-outfit.json)；原始 VRM、纹理及生成 .blend 不入 Git 仓库。

## 11. V02：完整短靴替换与48帧原生动作验收

直接打开 V01 已交付文件（SHA-256 `c4e673c9d422038284fc29f539415c3cb9f7565cd782d26e578ce52f7993a270`），Blender 4.3.2 实测。原鞋仍在排除的 Collection，可切换回原鞋；新鞋材质独立，身体、现有裙袜、骨架及原始备份保留。没有将源角色换成新的底模。

设计路线：先冻住原鞋 88.39×218.25mm 的脚印；使用已存在的 foot-last 几何原语（水平截面、角向包络、环连接），在原鞋脚印和实际足/踝截面间局部过渡。内外壳、鞋底、内底、袜口边均连接成一个闭合鞋壳；每只 1,480 顶点/1,442 面、所有边恰两邻面、表面 Euler=2，鞋底和鞋帮分材质，仍为原生可编辑网格。不强行使用历史 117 步课程靴：原生重放后两组粗对齐在 +X 侧产生 530/340 对鞋面–皮肤交面，后一方案还有7对鞋底交面，记为负控，不泛化为课程鞋全部不可用。

| 指标 | 左 | 右 |
|---|---:|---:|
| 原鞋脚印 W×L (mm) | 88.39×218.25 | 88.39×218.25 |
| 新靴脚印 W×L (mm) | 88.91×221.69 | 88.91×218.93 |
| 初选后局部额外余量 | 3mm | 0mm |
| 静态腔内人体采样顶点 / 腔外 | 312 / 0 | 312 / 0 |
| 静态水平内环最小边界余量 | 0.263mm | 0.0024mm |
| 原生权重每点最大影响数 | 3 | 3 |
| 动作中160条鞋底边长比范围 | 0.962–1.042 | 0.979–1.042 |

右脚的静态余量非常接近零，这不是生产级安全距离。内腔采样只是固定静姿的局部截面见证；VRoid 皮肤不假定水密，不报告闭体穿入深度。

原生48帧、24fps，非 IK 着地走路，仅站姿→跨步探针→回零。精确三角相交谓词复用 engine.geometry_math，Blender BVH 候选；按真实 depsgraph 三角化表面评估。三套设计状态合计144帧：

| 观测最大相交对/帧 | 原鞋、原裙 | 新靴、原裙 | 新靴、长裙+35mm |
|---|---:|---:|---:|
| 左/右鞋–人体皮肤 | 68 / 68 | 0 / 0 | 0 / 0 |
| 左/右鞋–裙 | 0 / 0 | 0 / 0 | 0 / 0 |
| 左/右新靴非邻接自交 | 未测 | 0 / 0 | 0 / 0 |
| 双鞋互交 | 0 | 0 | 0 |
| 人体–裙 | 72 | 72 | 182 |

注意原裙本身仍有72对交面；加长使交面上升至182，因此正式研究产物默认保留原裙长（编辑键仍可用），不宣称整套清碰。新靴在两组新靴48帧动作范围内没有检测到交面或非邻接自交，且双靴实测运动最大235.08/224.31mm，人体227.34mm；不是只测试静态。真实非默认裙长0.6、袜色0.7、第11帧存档重开、乱序跳帧后4件逐点误差均0mm。原鞋恢复也经过原生坐标对照。暂不扩张通用适配器或独立几何袜。

![V02 原鞋、新短靴及侧面（真实 Blender 渲染）](media/evidence/r2-vroid/v02-boot-comparison.webp)

![V02 第13帧动作（真实 Blender 渲染）](media/evidence/r2-vroid/v02-motion.webp)

复现（先由 §10 生成 V01 原生工程，或用已交付的确切文件）：

```bash
blender -b -t 2 --factory-startup --python-exit-code 1 \
  -P workbench/r-experiments/probe_vroid_short_boots.py -- \
  --source build/Character-V01.blend --out build/Character-V02.blend \
  --report build/v02-report.json --preview-dir build/v02-preview

python3 engine/native_replay.py courses/boot-sole/boot-sole.json --out build/boot-replay.py
blender -b --factory-startup --python-exit-code 1 -P build/boot-replay.py -- --output build/boot-course
blender -b --factory-startup --python-exit-code 1 \
  -P workbench/r-experiments/probe_vroid_course_boot_fit.py -- \
  --source build/Character-V01.blend --boot-sole build/boot-course/model.blend \
  --report build/v02-course-fit.json
```

[逐帧与原生保存证据](media/evidence/r2-vroid/v02-short-boots.json) · [旧课靴负控](media/evidence/r2-vroid/v02-course-fit-negative.json)。本轮仍是原始 VRoid 技术底模，不是带移植发型的最终 R2a；鞋材质/鞋面装饰、极端动作、袜边纹理过滤及动态裙装仍有可扩展空间。原始资产与生成 .blend 不入 Git 仓库。

### 12. V03：把现有课程能力组合成真正的角色

以已交付的 V02 原生角色为输入（SHA-256
`63bee10488b9d0eb4ed7e3edcf9699a1cd7ca3b882c501a2f44cde18507e45ad`），
不重建人体、裙、靴壳和动作。复用 R2a CC0 HairSample_Female 的猫耳双马尾，
以及正式 bow 78 步、boot-sole 117 步的 Blender 原生回放成品。
仅移除对应旧发帽 394 面、旧领结 214 面；剩余皮肤和上衣 9,798 面的
顶点坐标、UV、权重签名相同。Face 原生 Basis + 56 个形态键保留。
领结三件保留课程修改器，统一按胸骨绑定；深青色领结、棕靴同色系皮带与金色扣件
使课程本身成为可复用部件。鞋扣、饰带是独立网格，以鞋壳的实际最近三角
插值权重，而不是绑定单根脚骨。

[真实多视角渲染](media/evidence/r2-vroid/v03-character-art.webp) ·
[逐帧原生测量](media/evidence/r2-vroid/v03-character-art.json)

- 原始发型供体发–脸 660 对、发–身体 455 对；移植后静态分别为 660、482，
  局部头骨旋转 15° 后发–身体 509 对。发根、头皮和发片本身存在相交，
  这些读数并非穿入深度，不能声称全部无害。真实渲染没有观察到明显脸部穿出；
  未迁移 VRM spring-bone 物理或 MToon 扩展行为。
- 初次领结摆位虽然正面好看，但结背与衣物最小顶点距离约 24.35 mm。
  将整体下移 18 mm、后移 9 mm 并俯倾 30°，实际结背与衣物接触，翼部
  距离约 1.97 mm；结和飘带与衣物仍有交面，需要视作接触与遮挡证据而非生产级无穿插认证。
  上胸骨局部 X 15° 的真实运行中，领结运动约 25–31 mm，最大边长变化 <0.001 mm，
  无皮肤交面。
- 48 帧原生腿部动作中，饰带/扣件对皮肤与裙的精确表面相交均为零；
  扣件与饰带、鞋壳有意相接，并非独立浮空物。裙的 72 对皮肤交面
  见证位于 Z≈1.026–1.066 m 的腰线部位；保持原长度、不做全局膨胀。
- 实际 Blender 4.3.2 保存重开，原 48 帧 Action 保留；肖像照降肩仅用于展示，
  不改变保存的动作和默认休息姿态。此轮不宣称完整走路、布料碰撞、物理发丝或跨版本验证。
  成品 .blend 独立交付，仓库只保留构建脚本和可检验证据。

复现（需 V02 实际交付文件、上文固定 SHA 的 HairSample_Female.vrm，不需要 VRM 插件）：

```sh
python engine/native_replay.py courses/bow/bow.json --out /tmp/v03-bow.py
python engine/native_replay.py courses/boot-sole/boot-sole.json --out /tmp/v03-boot.py
blender -b --python-exit-code 1 -P /tmp/v03-bow.py -- --output /tmp/v03-bow
blender -b --python-exit-code 1 -P /tmp/v03-boot.py -- --output /tmp/v03-boot
blender -b --python-exit-code 1 -P workbench/r-experiments/probe_vroid_character_art.py -- \
  --base VRoid-Character-V02.blend --hair HairSample_Female.vrm \
  --bow /tmp/v03-bow/model.blend --boot /tmp/v03-boot/model.blend \
  --out VRoid-Character-V03.blend --report v03-character-art.json
blender -b VRoid-Character-V03.blend -t 4 --python-exit-code 1 \
  -P workbench/r-experiments/render_v03_character_art.py -- --out /tmp/v03-renders
```


## 13. 证据口径修订（2026-12-23 第二轮）：精确三角自交 & 跨对象去重

### 13.1 `run_r2a_vrm.py::self_intersection_breakdown()` 精确化

旧口径把 BVH AABB overlap 当成自交（只排除了 `a == b`），会把共享顶点/边的正常邻接面、AABB 重叠但三角不相交的面全算进去。新口径：

1. 基础网格 bmesh 三角化 → 每条 BVH overlap 候选先剔除**共享任一顶点**（含共享边）的邻接面；
2. 用 `engine.geometry_math.triangles_intersect` 做**精确三角-三角相交判断**（不是 AABB）；
3. 逐对计算深度代理 = 两三角形顶点到对方三角形最近点距离的最大值（`closest_point_on_tri`），只用客观几何条件分三类，**不推断是否为合理设计或真实缺陷**：
   - `near_contact_candidate`：深度代理 ≤ 0.5 mm；
   - `inter_component_intersection`：两个三角形属于**不同边连通壳**；
   - `intra_component_intersection`：两个三角形属于**同一个边连通壳**。
   跨壳既可能是服装覆盖、眼睛/发片层叠，也可能是穿戴错位；同壳相交也可能来自建模折痕或贴合，需肉眼/场景判别。

| 网格 | 连通壳数 | 旧 BVH AABB 对数 | 邻接剔除 | 精确自交对 | near_contact_candidate | inter_component_intersection | intra_component_intersection | 深度 p50 / max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Body | 182 | 1,307 | 4 | **1,313** | 0 | 1,288 | **25**（Body_SKIN 20 + Tops 5） | 20.63 / 144.00 mm |
| Face | 35 | 1,155 | 4 | **1,162** | 8 | 1,154 | 0 | 5.22 / 18.89 mm |
| Hair001 | 264 | 22,111 | 0 | **22,085** | 12 | 22,073 | 0 | 11.27 / 94.03 mm |
| 合计 | 481 | 24,573 | 8 | **24,560** | **20** | **24,515** | **25** | — |

- 基础网格 BVH 原始重叠对：Body 1,319 / Face 1,166 / Hair 22,107；剔除共享顶点邻接 4 / 4 / 0 后为 1,315 / 1,162 / 22,107；其中 Body 有 2 对 AABB 相交但精确三角不相交，最终 1,313 / 1,162 / 22,085。旧探针（`probes.topology_metrics` 在求值网格上的 AABB overlap）为 1,307 / 1,155 / 22,111，合计 24,573；两者差值是基础网格 vs 求值网格与精确谓词差异，旧值保留在 per-mesh `self_intersection_pairs_bvh_overlap`。
- 体检 JSON 的 `topology.evaluated.self_intersection_pairs` 改为精确总数（24,560），旧 AABB 数保留在每网格 `self_intersection_pairs_bvh_overlap`；新增 `topology.self_intersection_summary`（总数 + 三类计数 + 口径）和每网格 breakdown 的 `categories / caliber / depth_stats / intra_component_by_slot_pair`。
- 精确审计耗时 0.655 s（Body 1,313 对、Face 1,162 对、Hair 22,085 对，无 GPU）。
- **客观读数**：24,560 对中 24,515 对为跨壳相交、25 对为同壳相交（Body 皮肤 20 + 上衣 5）、20 对为近接触候选。这些数字只描述三角形几何关系，不构成“合理层叠”或“缺陷”的自动判定；复杂壳间“深度代理”也不能当穿透深度看，只用于近接触阈值判定，不用于给层叠打分。

### 13.2 `run_r5_bow_transfer.py::cross_pairs()` 命名空间修复

旧实现 `{(min(x, y), max(x, y)) for x, y in ta.overlap(tb)}` 把对象 A 的三角索引与对象 B 的三角索引混在同一个整数空间里归一成无序对，例如 A#5–B#9 与 A#9–B#5 会被误并成一对。改为保序 `{(x, y) for x, y in ta.overlap(tb)}`：`x` 永远是 bow 索引、`y` 永远是 body 索引。

- 对称蝴蝶结 R5：`cross_object_intersection_pairs_rest = 172`，UpperChest +15° 姿态 `cross_intersection_pairs_posed = 172`（修复后数值不变，说明该样本恰好没有可被错误归一合并的交叉对；但口径现在可证正确）。
- 不对称蝴蝶结 R5b：rest = 133，posed = 133。
- `.blend` 大小笔误：重跑 R2a 后 `jk-girl-cc0.blend` 实际为 **18,313,432 B**（不是旧文档里的 18,313,190 B，也不是更早误写的 1,831,311 B）。R5 复现命令已补齐 `python3 studio.py preview bow` 与完整参数（§3）。

## 14. MToon + EEVEE 真实二次元观感

见 §5.1。关键事实：`23` 个 MToon 材质组、`6` 个 MToon Outline 修改器；EEVEE 16 samples、5 视角共 71.1 s；橙瞳高光正常；软件 GL 亚像素采样斑点在宿主侧用 3×3 中值滤波抑制。证据：`build/round4/r2a-mtoon-render.json`、`build/round4/renders/mtoon/`。

## 15. Body 原生按材质槽分离（`partition_r2a_parts.py`）

用 Blender 原生 `bpy.ops.mesh.separate(type='MATERIAL')` 在 `jk-girl-cc0.blend` 上拆分 `Body`（不重焊、不重绑、不改材质），耗时 5.8 s（拆分 0.145 s、校验+2 张 Workbench 渲染 3.66 s、保存 0.60 s），重开验证通过。输出 `build/round4/jk-girl-parts.blend`、`build/round4/r2a-partition.json`、`build/round4/renders/partition/parts_{front,skin_only_front}.png`。

| 对象 | 材质 | 顶点 | 面 | 连通壳 | 世界 z 范围 (m) | UV | 顶点组 | Armature 修改器 |
| --- | --- | ---: | ---: | ---: | --- | --- | --- | --- |
| `Part_Body` | Body_SKIN | 4,648 | 7,732 | 44 | 0.0158–1.595 | 有 | 全保留 | 有 |
| `Part_Tops` | Tops | 1,425 | 2,066 | 22 | 0.8899–1.3691 | 有 | 全保留 | 有 |
| `Part_Skirt` | Bottoms | 742 | 700 | 61 | 0.7215–1.0510 | 有 | 全保留 | 有 |
| `Part_Shoes` | Shoes | 542 | 540 | 30 | −0.0002–0.0896 | 有 | 全保留 | 有 |
| `Part_Tie` | Accessory_Tie | 215 | 214 | 25 | 1.2438–1.3185 | 有 | 全保留 | 有 |
| 合计 | — | 7,572 | 11,252 | 182 | — | — | — | — |

校验 11/11 通过：
- 顶点/面总数守恒（7,572 / 11,252）、权重和守恒（7,572.0）、权重条目守恒（18,493）、UV 坐标和守恒（33,376.8892，误差 ≤1e-3）；
- 每个部件都有 UV 层、保留全部顶点组（99 骨同名组）、保留指向同一 Armature 的 ARMATURE 修改器、未加权 0、最大影响 ≤4、单材质槽、顶点集合是原 Body 顶点的子集。

**服装下面是否存在完整人体**：是。`Part_Body` 是完整 44 壳人体皮肤（z 0.0158–1.595 m），含被上衣覆盖区 5,096 面（z 0.89–1.37）与腿部 1,090 面（z 0.12–0.72）；场景里**没有 Body Mask 对象、也没有 mask modifier**（VRoid 稳定版本来用 Skin Mask 贴图在服装层遮皮肤，本资产未带该遮罩数据，只有皮肤贴图本身）；`parts_skin_only_front.png` 隐藏服装后可见完整人体 + 内衣/袜/鞋纹理。

## 16. 实际创作任务结果（`r2a_creative_edits.py` → `jk-girl-edited.blend`）

输入 `jk-girl-parts.blend`，输出 `build/round4/jk-girl-edited.blend`、`build/round4/r2a-creative.json`、`build/round4/renders/creative/**`、MToon 版 `build/round4/r2a-creative-mtoon.json` + `renders/creative/mtoon/**`。总耗时 13.5 s（创作）+ 64.2 s（修改后 MToon 6 张）。

| 核心任务 | 结果 | 关键实测 |
| --- | --- | --- |
| 刘海缩短 15% | **成功**（可逆 shape key `Bangs_Shorten_15pct`） | Hair001 264 壳中选中前刘海 20 壳（y_min<−0.075、z_min<1.47、z_max>1.55）；移动 1,373 顶点；各壳自身 z 向顶部压缩 0.85，最大发梢上移 35.28 mm；前刘海壳高 148.8–235.2 mm；`face_before.png` vs `face_after_bangs.png` 可见额头/眉毛露出更多 |
| 左侧加一束头发 | **未做** | 仅做刘海缩短（二选一任务项） |
| 裙子加长 5 cm | **成功**（可逆 shape key `Hem_Lengthen_50mm`） | Part_Skirt z 0.7215–1.051 → 下摆最低 0.6715 m（−50.0 mm）；163 顶点移动，最大位移 50.0 mm；z_hem+20mm 以下全量、+80mm 以上 0，腰带不动；`skirt_before.png` vs `skirt_after.png` 可见裙摆变长 |
| 参数化不对称蝴蝶结 | **成功**（新形态由参数重放生成） | 不用对称 bow 烘焙网格拉形；用 `courses/bow/variants/bow_asym.json`（同一参数化 RibbonSpec 骨架，左 4 段 280 mm 深缺口 / 右 2 段 60 mm 浅缺口）经 `engine/native_replay.py` 在 `--factory-startup` 重放 4 s 生成 `build/bow-asym-native/model.blend`（112 步）→ `run_r5_bow_transfer.py`：1,854 v / 1,846 全四边面、非流形/边界/退化 0、缩放 0.0438、替换 `Part_Tie`（删 214 面/215 顶点）→ `Part_Bow_Asym` 绑 `J_Bip_C_UpperChest`；左右半幅 z 高 100.7 vs 70.2 mm（差 30.5 mm，轮廓明显不对称）；rest/posed 跨对象交面 133/133 |
| 短袜换过膝袜 | **第二轮未做；第三轮纹理级完成（§19.3）** | 原袜是 `Part_Body` 皮肤贴图；第三轮用 V01 纹理遮罩把 z 0.435–0.665 m 延展为过膝外观（248,066 texel），仍非独立袜几何 |
| 乐福鞋换短靴 | **第三轮已完成（§19.1；并行分支 §21 追加硬件与审计）** | `build/round5/jk-girl-unified.blend` 合入 V02 短靴（1,480 v / 1,442 面/只），乐福鞋入排除集合；§21 在 round4 基线上额外合入课程饰带/扣件并逐帧精确验零新接触 |
| 修改后播放行走 | **成功（简化 12 帧）** | 动作 `Walk_12f`：24 fps、scene 1–12、关键帧 1/4/7/10/13（13=1 闭环）；10 根骨（上/下腿、脚、上/下臂）绕世界 X 旋转；Workbench front/right 4 帧 ×2 视角 + MToon EEVEE right 4 帧（`renders/creative/walk_f0{1,4,7,10}_*.png`、`renders/creative/mtoon/walk_f0{1,4,7,10}_right.png`） |
| 撤销一次修改 | **只能“值/键级可逆”** | 三个修改全部是可逆 shape key / 独立对象：刘海、裙长 key value 置 0 即恢复；蝴蝶结隐藏 `Part_Bow_Asym` 并恢复备份 `Part_Tie` 即可（原文件 `jk-girl-cc0.blend` 未被改）；无 Blender undo 栈快照步骤，不宣称“一键撤销任意编辑” |

**12 帧动态穿模审计**（修改后的角色，真实 depsgraph 求值三角面；BVH 候选 + 精确 `triangles_intersect`；有序对去重）：

| 对象对 | rest | 12 帧 min–max | 均值 |
| --- | ---: | ---: | ---: |
| Part_Body – Part_Skirt | 72 | 72–72 | 72.0 |
| Part_Body – Part_Tops | 335 | 335–335 | 335.0 |
| Part_Body – Part_Shoes | 132 | 132–134 | 133.3 |
| Part_Skirt – Part_Tops | 154 | 150–154 | 152.2 |
| Part_Skirt – Part_Shoes | 0 | 0–0 | 0.0 |
| Part_Bow_Asym – Part_Tops | 88 | 88–88 | 88.0 |

局限：裙骨/发骨未随动，裙在行走时基本静止（仅随髋/腿权重微动），所以裙–腿交面数 72 不随帧变；这是“简化步态下的表面相交计数”，不是视觉可接受性判断。MToon 行走图未见明显破面/飞点。

## 17. 行业参考（轻量调研）

- **VRM / glTF 运行时网格是三角索引缓冲**：VRM 建立在 glTF 2.0 上；glTF primitive 以三角形列出（索引或非索引），VRM 的材质是 MToon（卡通着色扩展）。所以“运行时三角网格 vs 作者编辑网格”是管线两端：VRoid 端用四边/曲面 + 骨架参数编辑，导出 VRM/GLB 后是三角面 + 16-bit index 等运行时表示，回到 Blender 可编辑的是这份三角网格，不是原始参数化工程。来源：https://www.loc.gov/preservation/digital/formats/fdd/fdd000564.shtml 、https://raw.githubusercontent.com/KhronosGroup/glTF/main/specification/2.0/Specification.adoc 、https://vrm.dev/univrm/export/vrm_size/
- **MToon**：VRM 的卡通 shader，含主色/阴影色、Rim（MatCap 类）、Emission、Outline（Width Mode：None / WorldCoordinates / ScreenCoordinates，Color Mode：FixedColor / MixedLighting），还支持 UV 滚动/旋转动画参数与 parametric rim。来源：https://vrm.dev/univrm/shaders/shader_mtoon 、https://vrm.dev/en/univrm/shaders/shader_mtoon/ 、http://raw.githubusercontent.com/pixiv/three-vrm/dev/packages/three-vrm-materials-mtoon/examples/models/cube.gltf
- **Skin Mask / Body Mask**：VRoid 的“Skin Mask”是贴在服装层的一张黑白遮罩（UV 上涂黑处皮肤透明），人体纹理本身保留；稳定版把它从“每套衣服删皮肤贴图”改成服装层 mask。本资产导入 Blender 后没有该 mask 对象，人体完整。来源：https://vroid.pixiv.help/hc/en-us/articles/4405516267033-How-to-use-Skin-Masks
- **Hair Cards**：实时二次元/游戏头发通常由多层 alpha 贴图发片（hair cards）叠成，按厚发块/细发束/飞发分层放置；这解释了本资产 Hairstyle 的 264 个独立发片壳、22,073 对跨壳相交，以及“剪短刘海=按发片壳做局部形变”的可行性。来源：https://gamesartist.co.uk/curly-hair-character-breakdown-thomas-sykutera/ 、https://80.lv/articles/004adk-005cg-cgma-student-project-voluminous-hair/ 、https://dev.epicgames.com/community/learning/tutorials/Kp2e/unreal-engine-metahuman-hair-card-generator
- **UV 镜像/图集复用**：VRoid 把身体/服装/发片放进共享 2K 图集（本资产 Body 182 UV 岛、重叠 0.952–1.0），是“按材质槽/图集复用”的典型结果；好处是一张图驱动多层，代价是烘焙/重拓扑/换装时容易串色与重叠，换独立袜/靴要新 UV 图集。可参考 hair atlas 制作实践（颜色/Alpha/Normal/Depth/Root-Tip/ID 分图）。来源：https://www.strayspark.studio/blog/blender-hair-grooming-to-unreal-engine-pipeline-2026
- **Garment Fitting**：换装业界常见两条路：(a) 对目标体做非破坏形变/重拟合（Outfit Refit / Wretch AutoFit：保留 UV/顶点顺序/权重，用 body 拟合形变键，消除静止穿模）；(b) 研究路线用骨局部映射混合 + 细节保持损失（LoBoFit，单层服装约 1 分钟 / RTX 5090）或布料解算收下摆（DrapeFix，VRoid 样例裙摆降 32.5 mm）。对本案的含义：短靴/过膝袜换装应是“独立壳 + 拟合/权重 + 去穿模”，不是缩放现有服饰。来源：https://superhivemarket.com/products/outfit-refit 、https://wretch3d.com/wretch_autofit/ 、https://www.blendernation.com/2026/11/25/outfit-refit-2-0-and-drapefix-fit-outfits-to-any-avatar-then-give-them-a-real-cloth-drape/ 、https://arxiv.org/pdf/2605.07450v1

## 18. V04 角色表演：原生表情与双马尾挥手

基于 §12 的准确 V03 原生交付文件（SHA-256
`138498284b142dfea67b9e888fa49bb6c521082f0ba7ba8b5b8893a330127781`），
不创建新框架、新角色或 VRM 物理系统。原始 CC0 Base_Female 的 VRM0
blendShapeMaster 提供语义；独立 glTF 导入的全部 57 个形态键（含 Basis）
坐标签名与 V03 完全相同。这比仅按数字猜测表情可靠。

- 14 个单目标、100% 权重的 VRM clip 显示真实名称及原 target 编号；
  Extra 是组合 clip，保留原绑定元数据，不冒充一个形态键。
- 原生 24 fps、96 帧 Action：自然站姿、两次眨眼、微笑、转头、挥手、
  双马尾轻微延迟摆动、回到站姿。保留原 48 帧靴子 Action 及曲线签名。
- 独立同姿态对照：Blink 与 Joy 形变最大位移分别约 32.01 / 15.24 mm；
  将两条马尾骨链的动作归零，头姿态不变时发片相差 15.24 mm。
- 8 个抽样帧重开后的 Face、Hair、Body 与领结求值坐标完全一致。
  8 帧领结与皮肤精确三角交面均为零；原皮肤/上衣 9798 面签名未变。
  9 根新增 HairJoint 有实际权重，另有头骨组；不等于 16 根全部加权。
  发脸/发衣交面仍有设计层叠及其他未分类接触，不作全局无穿插声明。
- 两个挥手姿态比较：首次手掌侧向且画面裁手；改用更竖直的肘部和
  前臂转动并放宽构图后掌面可见。未验证通用动作重定向、发骨物理、
  复杂走跑、全帧自交或其它 Blender 版本。

真实 Cycles [动作与表情对照](media/evidence/r2-vroid/v04-performance.webp)；
[抽样与复开原始数据](media/evidence/r2-vroid/v04-performance.json)。
原生 .blend 在交付时保留第 24 帧非默认状态。重新打开后按 Space 播放，
Dope Sheet 的 Action Editor / Shape Key Editor 可以独立修改。源 VRM
来自 §2 的固定哈希档案；表达语义参考
[VRM0 BlendShape](https://vrm.dev/en/univrm/blendshape/univrm_blendshape/)。
使用 Blender 4.3.2 重新生成（输出必须是新文件）：

```sh
blender -b -P workbench/r-experiments/probe_vroid_performance.py -- \
  --base VRoid-Character-V03.blend --source Base_Female.vrm \
  --out VRoid-Character-V04.blend --report v04-performance.json
blender -b VRoid-Character-V04.blend -P workbench/r-experiments/render_v04_performance.py -- --out preview
blender -b VRoid-Character-V04.blend -P workbench/r-experiments/render_v04_performance.py -- --out clip --clip
ffmpeg -framerate 24 -i clip/frame_%03d.png -c:v libx264 -pix_fmt yuv420p greeting.mp4
python tests/test_vroid_expression_bindings.py
```

## 19. 第三轮：统一可编辑角色（R2a + V02 短靴）与 P0 知识迁移

### 19.1 一个统一角色 `.blend`

`merge_r2a_unified.py` 以 `build/round4/jk-girl-edited.blend` 为底（R2a CC0 + HairSample 双马尾 + 不对称领结 + 刘海/裙长 shape key），从 `build/Character-V02.blend` 追加 `V02.Boot.L/R`：R2a 由 VRM Add-on 导入、对象绕 Z 旋转 180°，V02 以普通 glTF 通道面向相反方向，二者基础骨骼（83 根）与身体比例一致；将靴绕 Z 旋转 180° 后直接绑定到 R2a `Armature`（原 3 个顶点组 `J_Bip_{L,R}_Foot / ToeBase / LowerLeg` 名称一致，未重绑权重）。乐福鞋 `Part_Shoes` 移入隐藏/排除的 `Retired Loafers (excluded)` collection，可逆不删除。

重开对象与规模（`build/round5/r2a-unified.json`）：

| 对象 | 顶点 / 面 | 说明 |
| --- | ---: | --- |
| `Body` / `Tops` / `Skirt` / `Bow_Asym` | 4,648/7,732、1,425/2,066、742/700、1,854/1,846 | 原 R2a 分件与不对称领结，保留 UV/权重/材质槽/Shape Key |
| `Hair` / `Hair_Strand_L` | 10,028/12,384、42/38 | 原发 + 第三轮新增左侧发束（`J_Bip_C_Head` 100%） |
| `Boot_L` / `Boot_R` | 各 1,480/1,442 | V02 短靴，3 材质（Leather/Sole/Cuff），无未加权、最大 3 影响、权重和误差 0，Armature 修改器 + parent=Armature |
| `Face` | 2,054/3,158 | 56 个表情形态键（+Basis） |

靴子静态 bbox 世界坐标：`Boot_L` x 0.00504–0.09395、y −0.13993–0.08176、z 0.00181–0.214 m；`Boot_R` x −0.09446–−0.00555、同 y/z。`J_Bip_L_Foot` 绕 X 25° 时 Boot_L 最大位移 60.23 mm（靴随骨骼运动）。统一文件 15,234,034 B（加发束/过膝袜后 18,071,308 B），重开可见网格 9 个、活动 Action `Walk_M2M_Female_CC0`，保存耗时 1.018 s（合并）/ 4.707 s（加发束与袜子）。课程饰带/扣件在 V02 靴壳上的附加与逐帧精确穿模验证见 §21（round4 并行分支，尚未写入本统一文件）。

### 19.2 `boot-sole` 课程短靴向该角色的迁移（负结果，未采用）

先按要求原生回放 `courses/boot-sole/boot-sole.json`（`build/boot-sole-native/model.blend`，含 `Boot_Upper/Sole/Heel/Buckle`），直接叠加到统一角色量得：Upper–Body 皮肤 796 对精确交面、Sole 93 对、Heel 97 对、Buckle 0，裙 0，自交 0；对单侧 Upper 做平移对齐并按宽度/长度/高度缩放扫描（sx 1.0–1.5、sy 1.0–1.1、sz 1.0–1.1）后最少仍有 **133 对**（sx=1.5, sy=1.1, sz=1.1），且未计鞋底/鞋跟闭合问题。原因是课程靴是开放底边的分件毛坯，其下沿切进脚体内部；要闭合需要重做截面并贴合鞋底，等同重写 V02 的 foot-last 环算法。**结论：这是课程靴参数直接迁移的负结果，不宣称完成；本轮统一角色采用 V02 已验收短靴（基于课程 foot-last 截面/环连接原语，48 帧 0 穿模）作为可交付鞋。**

### 19.3 过膝袜：课程 `sock-loop` vs E6 自研 vs V01 纹理模板

| 方案 | 几何/纹理成本 | 实测/可行性 | 本轮采用 |
| --- | --- | --- | --- |
| 课程 `sock-loop` 原生回放 | `Sock_R` 224 v / 209 f（Mirror/Subsurf/Solidify），bbox x ±0.132、y −0.160–0.072、z 0.003–0.400 m | 一只镜像的 0.4 m 小腿–脚筒，非大腿袜；套到 VRM 需拆左右、放大并重拟截面，不能直接参数适配 | 否 |
| E6 自研全袜（`docs/BODY-GT-E6-SOCK-SYSTEM.md`） | 单只 16,576 三角、74 站×56 段、约 8,290 顶点；每姿态精确验证 36–55 s | 静态 4.026 mm 间隙、D4 姿态 4.007 mm、水密/0 穿插；但为 Anny 离线 NumPy 管线，未绑定 VRM 骨骼，低面数 ≤4,096 未达标 | 否（仅作对照基线） |
| V01 纹理遮罩模板适配 | 0 新几何；复制 2048² Body 贴图并重写 248,066 texel，3.318 s | 对 z 0.435–0.665 m 大腿带 532 个目标面栅格化，保护其余 7,200 面，共享 UV texel 0，alpha 与遮罩外像素不变；新图打包并替换 BaseColor/ShadeMultiply 节点 | **是** |

结果：角色在保留原 UV、权重、骨架的前提下从及膝袜外观变为连续过膝袜；这是纹理级过膝袜，不是独立袜网格，无法单独统计“袜–腿/袜–靴”面交，也不改变原袜筒轮廓。脚本 `r2a_r3_edits.py`，记录 `build/round5/r2a-r3-edits.json`。

### 19.4 新增一束头发（局部几何创作）

在左侧太阳穴（+X、前 −Y）新增 7 站×6 边椭圆截面的锥形发束 `Hair_Strand_L`（42 v / 38 面，其中 2 端盖），生成 UV，材质 `R3 Hair Strand Brown`（Principled，棕色 0.23/0.115/0.075），单顶点组 `J_Bip_C_Head` 权重 1.0 + Armature 修改器；bbox x 0.0850–0.1495、y −0.1103–−0.0528、z 1.228–1.578 m。与“缩刘海 15%”的参数/形态修改不同，这是新增网格创作。

### 19.5 VRM 导出并重导入校验

`vrm_roundtrip_r2a.py` 导出 `build/round5/jk-girl-unified.vrm` 17,445,332 B（operator FINISHED；导出日志中 glTF support 的材质收集打印了一条 `too many values to unpack` 警告，但文件可由 VRM Add-on 重新导入）。新进程重导入 11.22 s：99 骨；9 个可见网格（Body 4,648/7,732、Boot_L/R 各 1,760/2,956、Bow_Asym 1,999/3,692、Face 2,055/3,158、Hair 10,130/12,384、Hair_Strand_L 42/80、Skirt 742/700、Tops 1,425/2,066），所有网格 unweighted=0 且带 99 顶点组；Face 形态键 57（含 Basis，与导出前一致），Hair/Skirt 各 2（Basis + shape key）；23 材质、24 图像。Boot_L/R 导出后无 UV（V02 靴为纯色 Principled 材质，未建 UV），是已知限制。

复现：
```bash
blender -b --factory-startup --python-exit-code 1 -P workbench/r-experiments/merge_r2a_unified.py -- \
  --base build/round4/jk-girl-edited.blend --boots build/Character-V02.blend \
  --out build/round5/jk-girl-unified.blend --report build/round5/r2a-unified.json
blender -b build/round5/jk-girl-unified.blend --python-exit-code 1 -P workbench/r-experiments/r2a_r3_edits.py -- \
  --out build/round5/jk-girl-unified.blend --report build/round5/r2a-r3-edits.json
blender -b build/round5/jk-girl-unified.blend --python-exit-code 1 -P workbench/r-experiments/vrm_roundtrip_r2a.py -- \
  --out-vrm build/round5/jk-girl-unified.vrm --report build/round5/r2a-vrm-roundtrip.json
```

## 20. 第三轮：成熟行走动画复用与轻量调研

### 20.1 许可与方案筛选

- **采用：Mesh2Motion CC0 女性行走**。`https://github.com/Mesh2Motion/mesh2motion-assets` 的 `LICENSE` 为 CC0 1.0 Universal；`rigs/human/locomotion/animation-human-walk-female.blend` 含 `Walk_Female` 动作（0–33 帧，24 fps，原地走，147 骨 IK/FK 控制骨架，rest 为 T-pose、面向 −Y）。来源页：https://mesh2motion.org/ （声明动画 CC0、含 Quaternius 来源）。
- **Mixamo**：动作库成熟但需 Adobe 账号登录并在网页下载 FBX、配 Mixamo Blender 插件重定向（参考流程：https://cloud.tencent.com/developer/news/992476），无头环境无法完成登录，本轮未用。
- **VRMA（VRM Animation）**：Blender VRM Add-on 4.10.7 已带 `importer/vrm_animation_importer.py` 与 `exporter/vrm_animation_exporter.py`；免费 VRMA 索引如 https://shapeweld.com/tools/vrm-animations （页面声明 30 段免费可商用）、https://vtubeme.com/tools/vrm-viewer （提到 VRoid 官方 VRMA 打包在 BOOTH）；https://app.netshow.ai/credits/animations 列出 CMU/Overte(Apache-2.0)/Rocketbox(MIT)/Quaternius(CC0)/Mesh2Motion(CC0) 来源。本轮没有直接下载 VRMA 文件，改用等价 CC0 BVH/Blender 的 FK 烘焙，后续可直接用 Add-on 的 VRMA 导入替代。

### 20.2 重定向实现与实测

`retarget_m2m_walk.py` 在 rest T-pose 一致的前提下，按世界空间关节旋转增量 `D = R_anim @ R_rest^T` 映射 20 个关节到 R2a 骨骼（Hips/Spine/Chest/UpperChest/Neck/Head、Shoulder/UpperArm/LowerArm ×2、UpperLeg/LowerLeg/Foot/ToeBase ×2），逐帧烘焙 34 帧（源 0–33 → 目标 1–34）到 `Walk_M2M_Female_CC0`；髋平移峰值 82.95 mm；最大关节旋转：R_UpperArm 82.8°、L_UpperArm 76.8°、L_LowerLeg 58.4°、R_LowerLeg 53.0°、R_UpperLeg 33.1°、L_UpperLeg 33.4°、Spine 11.9°。耗时 0.476 s。未复制手指/面部/IK 控制，不带动裙骨/发骨二次物理；靴子与所有服装随同一 Armature 变形。旧 `Walk_12f` 被替换为当前 action（`T-Pose` 仍保留）。

渲染（MToon + EEVEE，`render_r2a_unified.py`，PIL 3×3 中值滤波）：静态 `build/round5/renders/final/unified_{front,right,back,left,face,boots}.png`，行走 `build/round5/renders/final/walk_m2m_f{01,06,12,18,24,30}_right.png`；记录 `build/round5/r2a-final-render.json`。观察重点：靴子随脚踝运动、不对称领结在胸前、左侧发束、过膝袜色块；步态是否出现裙/腿/鞋动态穿模仍需人工查看，未做逐帧自动穿模统计（本轮不扩检测框架）。

### 20.3 行业实践短注

- **成熟换装/适配**：两条主流路线是 (a) 非破坏重拟合（Outfit Refit / Wretch AutoFit 类，保留 UV/权重/顺序）；(b) 骨局部映射 + 碰撞修正。本轮 V02 短靴是 (a) 的课程化变体：用原鞋脚印 + 足/踝截面生成贴合壳；纹理袜延展则属于模板+遮罩的低成本方案。
- **发束制作**：Hair Cards 通常按 alpha 发片叠层、按厚块/细束/飞发分层；本资产 264 个发片壳解释了大量跨壳相交，新增发束用封闭椭圆截面更易验证权重与法线，后续可改成 alpha 卡片减少面数。
- **动画重定向**：VRMA 适合 VRM humanoid 直接互换；FBX（Mixamo）需要 rest/轴向对齐与 IK 烘焙；本轮证明 world rest-delta 在 T-pose 同轴 humanoid 上无需 IK 控制即可 ~0.5 s 得到可看的 34 帧步行，但不能替代脚底着地 IK 与手指/表情层。



## 21. R2a 短靴硬件与逐帧验证并行分支（V02 靴壳 + 课程饰带/扣件）

§19.1 已把 V02 短靴合入统一角色；本节记录同一时段在 round4 编辑基线（`jk-girl-edited.blend` + `Walk_12f`，尚未改名/加袜/换 M2M 步态）上的独立并行分支：额外给 V02 靴壳装上课程饰带/扣件，并用精确三角谓词逐帧审计。输入 `build/round4/jk-girl-edited.blend`、`build/Character-V02.blend` 与 `build/boot-sole-native/model.blend` 的 `Boot_Buckle` 几何；脚本 `workbench/r-experiments/r2a_boots_transfer.py` 输出 `build/round4/jk-girl-edited-boots.blend`、`build/round4/r2a-boots.json`（5.35 s，Blender 5.2.5 LTS，无头 CPU）；MToon 8 视角用 `render_r2a_boots_mtoon.py`（79.37 s，含宿主 3×3 中值滤波）。本分支不覆盖 `jk-girl-edited.blend`，也不替代统一角色 `jk-girl-unified.blend`。

与 §19.2 的边界：§19.2 证明的是直接迁移 `boot-sole` 的 **Upper/Sole/Heel 靴壳**会产生最少 133 对皮肤交面；本分支的靴壳始终是已验收的 V02 靴壳，只从 `boot-sole` 取 **扣件 `Boot_Buckle`** 的三角几何（缩放到 0.85 后拟合到靴壳外侧），饰带由 V02 靴壳外环截面生成。两者不矛盾。

坐标与绑定：V02 面向 +Y，R2a 面向 −Y；给靴对象设 `matrix_world = Rz(180°)`，保留 V02 本地网格、UV、3 材质槽与权重，只把 Armature 修改器指向 R2a 99 骨 `Armature`。实测配准误差 0.00012 / 0.00005 mm（左/右），直接复用同名 `J_Bip_{L,R}_{Foot,ToeBase,LowerLeg}` 6 根骨。每只靴 1,480 v / 1,442 f、最大 3 影响、权重和误差 ≤3.1e-8；课程饰带每侧 160 v / 160 f，扣件每侧 56 v / 108 f，均由靴壳最近三角插值权重绑定。原 `Part_Shoes` 移入 `R2a_Original_Shoes_Excluded` 并排除视图层，原网格指纹不变，可逆恢复。

**保留性验证（保存重开后逐项比较）**

| 项目 | 结果 |
| --- | --- |
| 既有对象网格/权重/UV/形态键指纹 | `Part_Body / Part_Tops / Part_Skirt / Part_Bow_Asym / Hair001 / Face` 全部逐位相同；原乐福鞋指纹相同 |
| 形态键 | `Face` 57 blocks（Basis + 56 表情）；`Hair001` `Bangs_Shorten_15pct`；`Part_Skirt` `Hem_Lengthen_50mm` |
| 骨架与动作 | 99 骨名字不变；活动动作仍为 `Walk_12f`（range 1–13，scene 1–12，24 fps）；12 帧全骨姿态矩阵最大差 1.49e-6 |
| 靴/饰带/扣件 | 6 个新对象均以 `Armature` 为父级并有 ARMATURE 修改器；靴材质仍为 `V02 Leather / V02 Sole / V02 Cuff` |

**逐帧精确三角表面相交**（rest + `Walk_12f` 12 帧；BVH 候选 + `triangles_intersect` 精确谓词）

| 检测项 | rest | 12 帧最大 | 判定 |
| --- | ---: | ---: | --- |
| 左/右靴 – `Part_Body` 皮肤 | 0 / 0 | 0 / 0 | 通过 |
| 左/右靴 – `Part_Skirt` | 0 / 0 | 0 / 0 | 通过 |
| 双靴互交 / 左、右靴非邻接自交 | 0 / 0、0 | 0 / 0、0 | 通过 |
| 饰带 – 皮肤 / 裙 | 0 / 0 | 0 / 0 | 通过 |
| 扣件 – 皮肤 / 裙 | 0 / 0 | 0 / 0 | 通过 |
| 饰带 – 靴壳（有意贴合） | 619 | 683 | 硬件接触，非缺陷 |
| 扣件 – 靴壳 / 饰带（有意贴合） | 18 / 72 | 18 / 72 | 硬件接触，非缺陷 |
| 既有基线（皮肤–上衣 / 皮肤–裙 / 发–脸 / 蝴蝶结–皮肤） | 335 / 72 / 579 / 42 | 同左 | 未改变，不归因于短靴 |

动作实测：双靴最大位移 488.58 / 531.32 mm，边长最大变化 4.11 / 4.22 mm，鞋底 160 条边比例 0.993–1.088（左）/0.921–1.009（右），p95 绝对变化 ≤6.75%。静止鞋底最低 z=1.81 mm；行走中最低 z=−3.20 mm，优于原乐福鞋同动作基线 −4.74 mm（不宣称地面接触求解）。

![R2a 短靴与课程饰带/扣件：靴 4 视角、2 帧行走与全身（真实 Blender MToon + EEVEE 渲染）](media/evidence/r2-vroid/r2a-edited-boots.webp)

[逐帧与指纹证据](media/evidence/r2-vroid/r2a-edited-boots.json)。复现：先按 §3 生成 `jk-girl-edited.blend` 与 `build/Character-V02.blend`，再运行：

```bash
/home/user/bin/blender -b -t 2 --factory-startup --python-exit-code 1 \
  -P workbench/r-experiments/r2a_boots_transfer.py -- \
  --base build/round4/jk-girl-edited.blend --boots build/Character-V02.blend \
  --boot-course build/boot-sole-native/model.blend \
  --out build/round4/jk-girl-edited-boots.blend --report build/round4/r2a-boots.json
/home/user/bin/blender -b build/round4/jk-girl-edited-boots.blend \
  -P workbench/r-experiments/render_r2a_boots_mtoon.py -- \
  --out-dir build/round4/renders/boots/mtoon_raw --json build/round4/r2a-boots-mtoon.json
```

局限：仍是 round4 的 12 帧简化步态；**未对 round5 统一角色的 34 帧 `Walk_M2M_Female_CC0` 做逐帧穿模统计**，不能把本节零接触外推到 M2M 步态；袜筒仍是皮肤贴图；饰带/扣件与靴壳有意接触；未验证布料/发丝物理或动态鞋带。原始资产与生成 .blend 不入 Git 仓库。

## 22. R6：实际作品观感改善（发束 / 短靴 / 过膝袜 / 行走视频，2026-12-23）

基线全程保留 `build/round5/jk-girl-unified.blend`（不覆盖）；新产物全部在 `build/round6/`，人体/骨架/动画/检测框架均未重构，未加治理 schema。脚本：`workbench/r-experiments/polish_r3_character.py`（三路润色，4.8 s）、`render_r6_polish.py`（同机位前后对照静态渲染）、`render_walk_r6.py`（地面网格行走帧）。记录：`build/round6/r2a-polish.json`、`r2a-polish-render.json`、`r2a-polish-render-before.json`、`walk-raw-metrics.json`、`walk-fix-plan.json`。

### 22.1 调研来源与许可

- **二次元发束结构**：VRoid 官方 FAQ 说明手绘/程序化发束由 guide 网格+控制点决定发根→发梢走向，程序化发束含 cross-section、twist、粗细曲线等参数（https://vroid.pixiv.help/hc/en-us/articles/900005678786-How-do-I-customize-hairstyles- ）；SHOWROOM 技术博客展示同一 guide 上按“发根细—中段粗—发梢收尖”的束厚曲线绘制（https://showroomtech.hatenablog.com/entry/2019/03/07/162048 ）。Hair Cards（alpha 发片分层：厚块/细束/飞发）参考沿用 §12 既有来源（https://gamesartist.co.uk/curly-hair-character-breakdown-thomas-sykutera/ ）。本轮做的是可编辑实体扁椭圆束（非 alpha 卡片），与原有 264 个发片壳/黑发 MToon 同图集衔接。
- **鞋靴构造**：鞋面分片（toe cap / vamp / quarter / tongue / back strip）与鞋楦、沿条（welt）缝制参考：https://elizabethpankratz.github.io/posts/08-shoemaking-process/index.html 、https://tozafoot.com/welted.html 、Shoemakers Academy 鞋楦/鞋面取点 PDF（https://shoemakersacademy.com/wp-content/uploads/2022/04/Patternmaking_Quick_Start_Guide.pdf ）。这些是工艺结构参考，未拷贝任何网格。
- **CC0/CC-BY 资产筛选记录**：Poly Haven 全站 CC0（https://polyhaven.com/license ）；Quaternius 当前为 QAL（允许商用/修改、禁止单独转售原资产，https://quaternius.com/license.html ）；OpenGameArt / Sketchfab 按条目许可（汇总见 https://godotlearning.com/blog/free-godot-assets-cc0 ）。本轮没有引入第三方短靴网格作最终几何（直接使用自家 V02 鞋面 + 自建饰件），因此无新增署名/再分发义务；鞋底/沿条/鞋口/饰带的分层语言来自上述工艺资料。
- **袜子材质**：沿用本资产 VRM MToon 原材质；MToon 的 MatCap / ShadeMultiply 语义参考 https://vrm.dev/univrm/shaders/shader_mtoon 。

### 22.2 过膝袜白斑根因（三层，已用对照渲染证实）

诊断脚本 `build/diag_socks.py`（A/B/C）与 `build/diag_specks.py`（P0–P4）；拼图 `build/round6/renders/compare/sock_rootcause.png`。同机位 MToon+EEVEE（12/8 samples，PIL 3×3 中值滤波）：

| 图 | 条件 | 观察 |
| --- | --- | --- |
| `A_current` | R5 成品：`F00_001_01_Body_00_overknee` 同时接 BaseColor+ShadeMultiply | 大腿过膝段大量白点、膝部横线、纵向接缝；小腿旧袜区基本干净 |
| `B_original_tex` | 原图 `F00_001_01_Body_00` 同时接两节点 | 原及膝袜干净，但大腿/手臂皮肤本身有白色亮点；过膝段为肤色 |
| `C_edit_base_orig_shade` | BaseColor=新改图、ShadeMultiply=原肤色图 | 过膝段呈肤色斑块泄漏 → **ShadeMultiply 必须与深色 BaseColor 同步替换** |
| `P0_current` | R6 干净重绘纹理，MatCap 仍 ON | 膝盖/小腿前侧仍有成片白色针点（原 B 的皮肤白点位置一致） |
| `P1_no_outline` / `P2_no_normal` | 关 Outline / 断 Normal Map | 白点不变 → 排除描边与法线贴图 |
| `P3_no_matcap` | 断开 MToon Output 的 `MatCap Texture`（factor 1→0） | **白点全部消失** |
| `P4_flat_dark` | 仅用纯色 BaseColor/平 shade（MToon 线性色偏灰，仅作归因） | 无白点，说明几何/权重本身正常 |

结论：① **旧 `r2a_r3_edits.py` 只对 532 个“z 0.435–0.665 且顶点都在带内”的面做单像素中心栅格**，UV 碎片、边界 texel 和旧及膝袜上沿未覆盖，分别残留成白缝、纵向接缝与膝横线；② **只换 BaseColor 不换 ShadeMultiply** 会把原浅肤图拉回肤色；③ **Body MToon 材质自带 `Matcap_Rim` 且 MatCap Factor=(1,1,1,1)**，深色底上把膝/胫不规则几何法线的球面高光放大成人眼可见的“白点”。三者必须同时修掉。

修复（`polish_r3_character.py::clean_socks`）：从原始 packed `F00_001_01_Body_00`（2048²）出发，对全部腿/脚皮肤面（max z < 0.705 且 max|x| < 0.20，**1,876 面**）做 2× 超采样 UV 栅格 → 1024 降采样 → 4 px 形态膨胀 + 2 px 外缘抗锯齿，排除其余面共享的 240 texel；统一涂 `sock_rgb=[0.115,0.105,0.135]`；结果 mask 967,050 / painted 1,004,058 / outline 18,850 texel，2.763 s，alpha 与遮罩外不变；同时替换 BaseColor 与 ShadeMultiply 两节点，并把 Body 的 MatCap Factor 置 0（`matcap_factor_zeroed=true`）。**观感结果**：`compare_legs.png` 中 R5 的膝横线、纵缝与膝部白斑全部消失，靴口与黑袜衔接连续；剩余极少量暗部变化来自正常 MToon 明暗，无白色针点。

### 22.3 发束重做（`rebuild_hair`）

删除 R5 棕色独立带子，新 `Hair_Strand_L` 为 **3 束扁平椭圆截面锥形发片**（主长束 / 耳侧中束 / 细飞发；8 站×8 环，共 **160 v / 142 f**，两极收尖，bbox x 0.0780–0.1425、y −0.1085–−0.0140、z 1.240–1.584 m）；UV 映射到原黑发 atlas 左侧发片 patch `[0.9587, 1.1187, 0.2190, 0.2365]`（u>1 为原镜像重复 UV，渲染正常），材质直接复用 `F00_000_Hair_00_HAIR_01` MToon 黑发，100% 绑 `J_Bip_C_Head`。对照 `compare_face.png` / `compare_front.png`：棕色直带变为与双马尾同色同高光的 3 束层叠黑发，发根藏入头发表面、发梢收尖；仍为实体片而非 alpha 卡片（面数更低、权重/UV 可查，但近看无单根发丝纹理）。

### 22.4 短靴改版（`improve_boots`）

保留 `Boot_L/R` V02 鞋面壳与 3 骨权重（鞋面改深咖黑皮革 `(0.028,0.018,0.016)` rough 0.36），每侧新增 detail 对象 `Boot_L_Trim`（661 v / 415 f）与 `Boot_R_Trim`（643 v / 406 f）：外底 slab z 0.002–0.017 + 沿条 z 0.017–0.026 + 后跟块 z 0–0.018（后 52% hull）+ 靴口 band z≈0.181–0.211 + 两条环带 z≈0.087–0.101 / 0.139–0.153 + 外侧 2 方扣（古铜 metallic 1）+ 前部 1.035× 放大鞋头帽 + 3 条前中横向鞋带圆柱；橡胶底 rough 0.78，饰带/沿条深色 trim，鞋带米灰。权重按 KDTree 最近 V02 靴顶点复制 3 骨权重。对照 `compare_boots.png`：由单色圆润雨靴变为有底/沿条/后跟/鞋口/环带扣/鞋带层次的短靴，与黑袜/百褶裙协调；**仍属造型改进非重做楦型**：鞋头与外底轮廓偏圆、靴口 band 略厚、trim 未单独做穿模统计，且未重导 R6 VRM。

### 22.5 连续行走视频与脚底接触修正

原 `Walk_M2M_Female_CC0`（34 帧/24 fps，原地走、无 root 位移）逐帧量最低靴底 z：min 0.0038、max 0.0543、均值 **0.0234 m**（明显浮空/上下弹跳）；站立段脚相对身体后移斜率中位 **0.04146 m/帧 = 0.995 m/s**。`render_walk_r6.py` 做两项轻量修正：① 每帧把 Armature 对象 z 下移最低靴底高度（逐帧贴地，消除浮空）；② 地面网格以 0.995 m/s 向 +Y 移动（3 个图案周期覆盖 33 个间隔，循环无缝）。修正后接触段（R 帧 6–13、L 帧 22–29）脚相对移动地面的残余漂移 **R 6.2 mm / L 10.4 mm**（≈0.3 m/s 残余滑步，来自源动画步幅非线性）。渲染 33 帧循环（动作帧 1–33，帧 34≡帧 1）固定正交相机：侧视 90° 与斜视 48°、320×480、EEVEE 4 samples、带网格线与橙色周期标线；输出 `build/round6/renders/walk_side.mp4`、`walk_oblique.mp4`、`walk_side_by_side.mp4`、`walk_side.gif` 及逐帧 `walk_frames_{side,oblique}/f01..33.png`。目检结论：脚底不再浮空、循环首尾无缝、双臂自然摆动、裙/腿无明显动态穿模；**局限**：① 手部只有腕/肘/肩 20 关节，**手指保持 rest 张开**、无指节弯曲；② 无脚底 IK/地面法线自适应，前掌滚动与脚跟触地由源 FK 决定，站立残余滑步 6–10 mm；③ 无裙/发物理与面部表情。

### 22.6 前后对照产物与成本

- 同机位同灯光 MToon+EEVEE 对照（baseline R5 vs R6）：`build/round6/renders/compare/compare_{front,face,boots,legs,threequarter,back}.png`；原始单图 `renders/before/*.png`、`renders/static/*.png`（raw 10 采样前 12 samples，PIL 3×3 中值滤波）。白斑根因拼图 `compare/sock_rootcause.png`。
- 成本：润色 4.8 s（袜 2.8 s + 发/靴 ≈2 s）；静态 6 视角 59 s/组；行走 33 帧×2 视角各 ≈168 s（4 samples）；总脚本/渲染 ≈8 min，0 API/0 人工。
- 复现：
```bash
/home/user/bin/blender -b build/round5/jk-girl-unified.blend --python-exit-code 1 \
  -P workbench/r-experiments/polish_r3_character.py -- \
  --out build/round6/jk-girl-polished.blend --report build/round6/r2a-polish.json
/home/user/bin/blender -b build/round6/jk-girl-polished.blend -P workbench/r-experiments/render_r6_polish.py -- \
  --out-dir build/round6/renders/static_raw --json build/round6/r2a-polish-render.json --samples 12
/home/user/bin/blender -b build/round5/jk-girl-unified.blend -P workbench/r-experiments/render_r6_polish.py -- \
  --out-dir build/round6/renders/before_raw --json build/round6/r2a-polish-render-before.json --samples 12
python3 build/walk_analysis.py && python3 build/plan_walk.py
for V in side oblique; do /home/user/bin/blender -b build/round6/jk-girl-polished.blend \
  -P workbench/r-experiments/render_walk_r6.py -- --view $V \
  --out-dir build/round6/renders/walk_frames_$V --samples 4; done
ffmpeg -y -framerate 24 -start_number 1 -i build/round6/renders/walk_frames_side/f%02d.png \
  -c:v libx264 -pix_fmt yuv420p -crf 18 build/round6/renders/walk_side.mp4
```
- 未解决风险：R6 未重跑 VRM 导出/重导入（trim 为 Principled、发束 UV u>1，若需要线上 VRM 须另测）；未量化 trim–袜/脚/裙穿模；未验证发束在 100% 行走/头部转动下的穿插；行走仍为原地循环+移动地面表现，不是 root-motion 资产；手指无动画。
