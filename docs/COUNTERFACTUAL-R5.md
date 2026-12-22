# 第五轮：细节表达方式反事实对照（Semantic Detail Inset）

> 范围：只使用现有 11 个触发步骤中的 3 个代表步骤；完全离线；不修改生产渲染、布局、分享编码路径，也不扩大触发范围。

## 1. 要回答的问题

「更大的像素」还是「更多的结构关系」？像素增益不是教学效果：×3 不一定比 ×2 更容易理解。本轮把放大窗的范围、中心和倍率拆成可控变量，用真实课程帧做并排对照：

| 类型 | 课程 / 步骤 | 操作 | 对照 A | 对照 B |
| --- | --- | --- | --- | --- |
| 新增细节 | `goblet` #12 挤出梗身下段 | `E` 挤出，无内置标注 | 原视频（全景无细节） | Add inset（1-ring 上下文） |
| 替换标注 | `tshirt-d` #29 选中前领中央与过渡 4 点 | `VERT`，有内置圆标 | 原标注（64px 圆窗，×2.88） | Replacement（1-ring 上下文） |
| 连续拓扑 | `skirt` #73 点选左侧裙摆外凸顶点 | `VERT`，有内置圆标 | 紧裁高倍率（48px 源窗，×4.89） | 1-ring 上下文（同面板同位置，×2.88） |

实现为只读脚本 `tools/semantic_inset_counterfactual.py`：复用 `tools/semantic_inset_shadow.py` 的投影/布局与 `engine/share.py` 的生产帧合成；完整指标在 [`media/evidence/counterfactual-r5.json`](media/evidence/counterfactual-r5.json)。

替换帧的旧圆形标注去除方式：取同一步 `q=0.30` 的未绘制标注前帧（`film.py` 在 `q≤0.5` 不画圆标，几何与相机不变），覆盖旧圆窗 + 引线。仅用于离线对照示意，不是生产抠像或生产渲染改动。

## 2. 真实帧对照

- [`goblet #12`](media/evidence/counterfactual-r5-goblet-extrude-step12-square.webp)
- [`tshirt-d #29`](media/evidence/counterfactual-r5-tshirt-collar-step29-square.webp)
- [`skirt #73`](media/evidence/counterfactual-r5-skirt-hem-step73-square.webp)

三张图均为 1080×1080 方形全分辨率并排；三画幅（compact / vertical / square）布局碰撞由影子工具按同一面板位置检查，全部为 0。

## 3. 实测结果（方形 1080）

| 案例 | 变体 | 源窗 px | 显示倍率 | 面板 / 画布 | 可见选中 | 1-ring | 邻接 | 边可见 | 可见选中跨度 | 可见邻接跨度 | 选中边像素中位（主→镜） |
| --- | --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| goblet #12 | original | 全景 | ×1.00 | — | 32/32 | 32/32 | 64/64 | 100% | 48.4px | 50.2px | 20.8→20.8px |
| goblet #12 | add_inset | 55.7 | ×4.21 | 264px / 5.98% | 32/32 | 32/32 | 64/64 | 100% | 203.9px | 211.2px | 20.8→87.5px |
| tshirt-d #29 | original_builtin | 64 | ×2.88 | 207px / 2.89% | 2/4 | 0/4 | 2/8 | 38% | 36.4px | 36.4px | 35.7→102.6px |
| tshirt-d #29 | replacement_1ring | 125.7 | ×1.87 | 264px / 5.98% | 4/4 | 4/4 | 8/8 | 100% | 74.0px | 211.2px | 35.7→66.6px |
| skirt #73 | high_mag | 48 | ×4.89 | 264px / 5.98% | 1/1 | 2/3 | 3/4 | 82% | 单点 0px | 106.0px | 24.2→118.2px |
| skirt #73 | ring_context | 81.4 | ×2.88 | 264px / 5.98% | 1/1 | 3/3 | 4/4 | 100% | 单点 0px | 211.2px | 24.2→69.7px |

补充：`goblet #12` 的挤出位移为 32.73px（master，mean=max），换算到方形主画面约 36.8px；Add inset 的 ×4.21 窗口内约 155.0px。三组案例的三画幅硬碰撞、HUD、ROI、越界、chrome/builtin 重叠均为 0；`goblet #12` 的 Blender 操作卡已避让（见第 6 节）。

## 4. 四维教学评价

以下「几何 proxy + 真实帧初判」只用于缩小争议，**不是自动学习评分**；最终四维结论需要人工看对照帧/视频确认。

| 维度 | 看到的证据 | 初步判断 |
| --- | --- | --- |
| 关键元素是否能辨认 | Goblet 主画面选中跨度 48.4px、边中位 20.8px；add inset 后 203.9px / 87.5px。T-shirt 原圆标名义 ×2.88，但只显示 2/4 个选中点，可见选中跨度仅 36.4px；replacement 名义 ×1.87，却显示 4/4 个选中点，可见选中跨度 74.0px。Skirt 紧裁 ×4.89 的边 118.2px，1-ring ×2.88 的边 69.7px，均显著大于主画面 24.2px。 | **不是倍率越高越清楚**：T-shirt 的「4 点选区」在 replacement 中反而更完整；Skirt 两种都足够辨认，1-ring 并未牺牲像素密度到不可读。 |
| 邻接关系是否能理解 | T-shirt 原圆标 1-ring 可见 **0/4**、邻接 2/8、采样边可见 38%；replacement 为 4/4、8/8、100%。Skirt 紧裁 48px 只剩 2/3 邻接点、邻接 3/4、边 82%；1-ring 窗口 3/3、4/4、100%。Goblet add inset 把 64 点全收进 55.7px 源窗。 | **邻接关系是本轮最强信号**：原圆标以单点为中心裁 64px，会截掉同一选区/1-ring；以「选中 ∪ 1-ring」包围盒居中并留 25% 余量，邻接完整率从 0–67% 提到 100%。 |
| 操作前后关系是否清楚 | Goblet 的挤出环在 0.15m 位移下主画面约 36.8px，add inset 能看清「哪一圈被拉起、与下方邻接层的关系」；原视频保留整物体+操作卡上下文。T-shirt 原圆标看不到被选中的另 2 个点，操作对象本身不完整；replacement 把 4 点及邻接边放在同一窗口。Skirt 单点选择在原画面只有 1 个极小顶点，1-ring 能看到裙摆白条与相邻顶点。 | 对**终态对象是谁**：T-shirt/Skirt 的 replacement/1-ring 明显减少歧义；对**动态变化过程**：这些仍是终态静态帧，不能证明时间上的前后关系，需要看片段/人工复核。 |
| 是否需要重新观看才能理解 | Goblet 原画面目标仅 48.4px 宽、局部边 20.8px，是重看高风险；add inset 后目标 203.9px。T-shirt 原圆标虽然像素大，但漏掉 2 个选中点与全部邻接，学生很可能需要回看确认；replacement 一次呈现 4 点与 8 点邻接。Skirt 紧裁窗丢掉 1 个邻接点，1-ring 窗完整。 | 初步假设：Goblet 的 add、T-shirt 的 replacement、Skirt 的 1-ring 都能降低重看需求；但「是否需要重看」必须由人工实际观看评分确认，本轮不伪造自动分数。 |

建议人工评分口径（1–5 分，1 最差/无需重看）：

1. 关键元素是否能辨认
2. 邻接关系是否能理解
3. 操作前后关系是否清楚
4. 是否需要重新观看才能理解（1=不需要，5=必须重看）

## 5. 结论与建议

- **不能用一个统一倍率解决所有步骤**：没有内置细节的挤出步骤（Goblet）适合 `add_inset`；多点选区（T-shirt 领口）适合用「区域包围盒居中的 1-ring replacement」替换旧圆标；沿连续边界的单顶点（Skirt）用 1-ring 上下文可保持与旧圆标相同的 ×2.88 显示密度，同时把 1-ring 从 3/4 完整到 4/4，比紧裁 ×4.89 更稳。
- **旧圆标的问题不只是「小」，而是「中心错了」**：它总是围绕 `topology.target` 一个点裁 64px；对 4 点选区或边界邻接，倍率越高，漏掉的相邻结构越多。应让裁剪中心随「选中 ∪ 1-ring」包围盒移动，再由操作类型决定倍率。
- **第五轮先不生产化**：本轮维持 11 个触发步骤与离线影子工具，不改生产相机/渲染/分享路径；等人工看对照帧确认四维后再决定按步动作。
- **顺带修正了一个影子工具视觉缺口**：真实帧复核发现 `goblet` 的 4 个触发步骤中，Inset 面板原本放在左上角，会盖住 `op_hud` 烘焙操作卡（矩形 `22,64,268,88`）。现在已将操作卡加入软避让（仅当步骤按键以 `Enter` 结尾时），`goblet` 面板改到 `top-inner-right`；11 步证据已重跑，三画幅仍 0 碰撞、0 重叠。

## 6. 复现

```bash
python3 tools/semantic_inset_counterfactual.py \
  --json docs/media/evidence/counterfactual-r5.json \
  --out-dir docs/media/evidence
python3 tools/semantic_inset_shadow.py --course-dir build/goblet/output/goblet \
  --json docs/media/evidence/semantic-inset-goblet.json --images-dir docs/media/evidence --preview-all
python3 -m unittest tests.test_semantic_inset_shadow tests.test_semantic_inset_counterfactual -v
```

`goblet` / `skirt` 默认取仓库下 `build/<course>/output/<course>`；`tshirt-d` 默认取 `/home/user/motion-studio-tshirt-d/build/tshirt-d/output/tshirt-d`。路径不同可加 `--course tshirt-d=/path/to/output/tshirt-d`（可重复）。重跑需要 `ffmpeg` 读取 `lesson.mp4`；不启动 Blender。

## 7. 局限

- 只抽取每个步骤的终态帧做静态对照；不能代替观看连续动画来评价「操作前后关系」与「是否需要重看」。
- 四维评价以几何 proxy（点数、采样边可见性、输出像素跨度）加初判呈现，未采集真实学生/教师主观评分。
- 替换帧通过同一步前帧复制去掉旧圆标，用于离线视觉对照；不是生产成片的去标注方案，也不改生产代码。
- 高倍率 ×4.89 是人为构造的 48px 对照窗，不是新的生产提议；现有 11 步触发集合保持不变。
- 三画幅碰撞检查沿用影子工具的面板位置与布局判定；本轮并排图只渲染方形全分辨率，未另生成 compact/vertical 对照图。
- GPU、Windows 与完整 Release 门禁仍未在本轮验证（P2）。