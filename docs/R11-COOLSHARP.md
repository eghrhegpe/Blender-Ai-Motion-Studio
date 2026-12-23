# R11：把 R10 的生成器换一个角色（CoolSharp 长直发）

> 状态：实验记录（2026-12-23）。接续 `docs/R10-SWEETOVAL.md`。
>
> R10 证明了"能做出一个像样的 bob"。R11 要回答的是另一个问题：**那套东西到底是生成器，还是一次性的手工资产？** 做法是把 R10 的几何/材质/渲染代码抽成 `workbench/r-experiments/character_hair.py`，R10 自己改成导入它（数值零变化），再用同一个库写一个参数完全不同的角色——CoolSharp 的长直发。

## 0. 结论

| 项 | 结果 |
| --- | --- |
| 复用性 | 抽出共享库后 **R10 顶点数 13560、发梢 1326.5 mm、VRM ok 全部与重构前一致**；R11 只写了 3 个函数（发型轮廓、锁表、配色）+ 主流程，几何代码 0 行新增 |
| CoolSharp 发型 | 两层壳（外层长直发到肩胛、内层 86% 长度暗色）+ 18 根发束（4 根脸侧长发 + 9 根后长发 + 5 根齐刘海 + 2 根碎发 + 6 根内层），**13380 v，发梢 1031.0 mm**（到腰上一掌） |
| 发色 | 藏青：自建 albedo `base (0.11,0.14,0.27)` + 天使环 + 三频发丝，`Shade (0.06,0.08,0.20)`、`Toony 0.55` |
| 虹膜 | 钢蓝 `(86,122,172)`、`floor 0.30 / γ 1.0`，瞳孔/暗环/高光保留 |
| 服装 | 深炭灰西装背心 + 近黑短裙 + **保留模板红领结作唯一暖色对比** |
| 资产 | 57 键不变，`.blend 19.6 MB / .glb 10.8 MB / .vrm 19.6 MB`，VRM 导出成功 |
| 成本 | 单次全流程 **113.2 s**（含 13 帧待机 mp4），0 API |

一句话：**这套代码确实是参数化的生成器**——同一份几何代码，换方位角函数、锁表和颜色，就从"下颌 bob"变成"肩下长直发"。

## 1. 四视图与头部

![CoolSharp R11：正面 / 三分之四 / 侧面 / 背面，自然站姿](media/evidence/r11-coolsharp/r11-views.png)

![CoolSharp R11 头部四视图：中分露额、齐刘海、脸侧长发贴颊](media/evidence/r11-coolsharp/r11-head.png)

## 2. 与 R9 的对照

![R9 vs R11：R9 是压平的深蓝双马尾，R11 是成型长直发 + 深色制服](media/evidence/r11-coolsharp/r11-before-after.png)

R9 的 CoolSharp 头发几乎是一条黑蓝色平面，只有轮廓；R11 有中分缝、齐刘海、脸侧两缕长发，背面是一条完整的长发面。

## 3. 生成器抽出来后长什么样

`character_hair.py` 里只有与角色无关的部分：头部椭球、`ellip()`、`shell_mesh()`、`strand_mesh()`、发色贴图绘制、`luma_tint()`、MToon 材质改写、骨骼旋转、渲染与拼图。角色相关的三件事留在各自的 probe 里：

| 参数 | R10 SweetOval | R11 CoolSharp |
| --- | --- | --- |
| `hairline_fn(a)` | 60°→100° | 56°→102°（中分，前额更高） |
| `drop_fn(a)` | 22 mm→112 mm（下颌） | 28 mm（刘海）→150 mm（脸侧）→405 mm（后背） |
| 壳的内收 | 中段 +2.2%、末段 −7.5% | 几乎不收（直发），仅 −2% |
| 锁数量 | 27（含 8 根内层） | 18（含 6 根内层） |
| 发色 | 粉 `(0.99,0.66,0.75)` | 藏青 `(0.11,0.14,0.27)` |
| 虹膜 | 紫 `(150,92,214)` | 钢蓝 `(86,122,172)` |

`shell_mesh()` 与 `strand_mesh()` 现在都接受 `hairline_fn` / `drop_fn`，默认值仍是 bob 的那套，所以 R10 不用改调用。

## 4. 踩的坑

1. **脸侧长发把脸挡住**：第一版把脸侧锁放在 `a=±22°`、宽 62 mm，两条锁几乎在中线相接，渲染出来是一张"帘子"——正面只露出一条缝。改成 `±42°/±60°`、宽 50 mm 才让出脸。方位角 a=0 是正面这个约定，R10 已经踩过一次，这次是同一个坑换了表现形式。
2. **服装颜色不由贴图决定**：这几个模板布料材质的 Base Color 并不来自 `base_colour_image()` 找到的那张贴图（很可能是另一条 spe/rim 链），所以 `luma_tint` 换图后外观不变——R10 里"衬衫变奶油色"其实主要是 MToon `Lit Color` 在起作用（`lit=(200,124,144)` 这种 >1 的值被当亮度用）。R11 因此把颜色放进 `Lit Color (0.58,0.62,0.70)` 这类 0..1 值里，并把领结**留原色**当暖色对比。
3. **刘海梳齿**：5 根刘海锁如果每根末梢高度不同，额前会出现锯齿；全部对齐到 `z=1.508`、宽度加到 76 mm 并只在最后 20% 收尖，才变成一条干净的齐刘海。
4. **深色头发的高光带更刺眼**：同一套 albedo 参数在粉色上是"光泽"，在藏青上会浮成灰雾；把 `Toony` 从 0.65 降到 0.55、`Shading Shift` 从 0.02 降到 −0.02 才收住。

## 5. 限制（本轮没解决的）

1. **长发没有肩部碰撞**：整块壳是直落的一片，穿过后领会与背心领口相交（侧面可见），真要做需要按躯干顶点或简单碰撞体裁切。
2. **锁仍是卡片级**：13 mm 宽的薄片，没有真实发丝；后脑仍能看到锁的起点。
3. **刘海是直切**：两端是方头，观感偏"齐刘海模板"，缺少层次。
4. **服装贴图边缘**：短裙下摆有一条模板贴图自带的亮边，tint 后被放大成一条绿黄细线。
5. **只有待机**：2 秒转头，没有走路/坐姿，也没有 VRM 运行时验证。
6. **头发长度是常量**：`drop_fn` 写死在 405 mm，没有按身高/比例缩放，也没有形态键做"束起/披散"。

## 6. 复现

```bash
cd /home/user/motion-studio
# R10（重构后仍应得到 13560 v / 1326.5 mm）
/home/user/bin/blender -b build/round7/r9-characters/SweetOval/SweetOval.blend -t 2 --python-exit-code 1 \
  -P workbench/r-experiments/probe_character_r10_sweetoval.py -- \
  --workdir build/round8/r10-sweetoval --evidence-dir docs/media/evidence/r10-sweetoval \
  --out build/round8/r10-sweetoval/r10-sweetoval.json

# R11
/home/user/bin/blender -b build/round7/r9-characters/CoolSharp/CoolSharp.blend -t 2 --python-exit-code 1 \
  -P workbench/r-experiments/probe_character_r11_coolsharp.py -- \
  --workdir build/round8/r11-coolsharp --evidence-dir docs/media/evidence/r11-coolsharp \
  --out build/round8/r11-coolsharp/r11-coolsharp.json
```

数据契约（`r11-coolsharp.json`，schema `r11-coolsharp/v1`）：`hair`（含 `generator` 指向共享库）、`face`、`outfit`、`stance`、`animation`、`renders`、`outputs`、`vrm_ok`、`limitations`。

## 7. 下一步

1. 用同一个库做 GenkiRound（侧马尾）：需要一条"偏离中轴的下垂曲线"——目前 `drop_fn(a)` 只按方位角，侧马尾要按时间/弧长抬升，这是库第一次需要扩展。
2. 长发加肩部裁切（用 Body 的顶点或 `Shrinkwrap` 思路），消掉后领相交。
3. 刘海改成 2–3 层不同长度的锁，去掉方头。
4. 三个角色一起出 lineup 与 3 秒转身片，作为"三个明显不同、可编辑、可动画的角色"的验收图。