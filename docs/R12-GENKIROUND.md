# R12：第三个角色 —— GenkiRound 的短发 + 侧马尾

> 状态：实验记录（2026-12-23）。接续 `docs/R11-COOLSHARP.md`。
>
> R11 结束时我写了一句判断："侧马尾会第一次逼着库扩展，因为 `drop_fn(a)` 只能让头发顺着头皮往下垂。" 这一轮验证了这句话：确实不够用，也确实只补了一个函数。

## 0. 结论

| 项 | 结果 |
| --- | --- |
| 库扩展 | 新增 `catmull()` + `tube_mesh()`：把透镜截面沿**任意三维中心线**扫掠。马尾、发圈、呆毛都只是点列表，不再是"贴着头皮垂下来的幕布" |
| 短发底 | 同一套幕布壳，`drop_fn` 换成 18→70 mm，即"短发帽"；两层壳 + 15 根锁（10 轮廓 + 5 刘海）+ 4 根内层 |
| 侧马尾 | 5 根沿样条扫掠的发束（宽度 115→72 mm），从耳后 `a=86°, φ=104°` 的聚拢点向右后下垂到 z 1169 mm，另加一个 **torus 发圈**与一根呆毛 |
| 顶点/发梢 | **13336 v**、发梢 **1169.0 mm**、包围盒覆盖马尾外扩到 x≈+0.20 m |
| 配色 | 栗棕 `(0.78,0.50,0.31)` + 天使环；虹膜暖绿 `(86,168,118)/floor 0.30`；奶油衬衫 + 橄榄背心 + 酒红裙 + 橙红领结 + 亮黄发圈 |
| 资产 | 57 键、`GenkiRound.blend/.glb/.vrm` 导出成功、13 帧待机 mp4 |
| 成本 | 单次全流程 **127.6 s**、0 API |

一句话：**三个角色现在都能一眼分开**（见下图），而且三份代码共用同一个几何库，各自只写"轮廓 + 锁表 + 配色"。

![三个角色的正面 lineup：粉 bob / 藏青长直发 / 栗棕侧马尾 + 呆毛](media/evidence/r12-genkiround/r12-lineup.png)

## 1. 四视图、头部与马尾细节

![GenkiRound R12：正面 / 三分之四 / 侧面 / 背面](media/evidence/r12-genkiround/r12-views.png)

![GenkiRound 头部四视图：短发帽、齐刘海、右侧马尾与黄色发圈、呆毛](media/evidence/r12-genkiround/r12-head.png)

![与 R9 的对照：R9 是一根平贴的侧马尾，现在是成型的发束 + 发圈 + 呆毛](media/evidence/r12-genkiround/r12-before-after.png)

## 2. 为什么必须扩展库

前三轮所有头发都是"从一个椭球面上长出来"的：给定方位角 `a`，算出头皮上的点，再沿 `drop_len(a)` 往下垂。侧马尾不服从这个规则——它离开头皮、朝一个方向聚拢、再垂下去。硬塞进 `drop_fn` 只会得到一束"贴着脸颊的长发"，而不是马尾。

所以补的是最小的一块：

```python
pts = catmull([gather, g + d1, g + d2, g + d3], segs)   # 任意中心线
tube_mesh("Tail0", pts, width=0.115, thick=0.026, tip_start=0.55, tip_sharp=0.10)
```

`tube_mesh` 的截面与 `strand_mesh` 完全一致（外弧 + 内弧的透镜），所以马尾和头皮上的锁在材质与光照上是同一族；区别只是中心线从哪来。呆毛也复用同一个函数——它的中心线只有 4 个点。

## 3. 踩的坑

1. **发圈做成短粗管 = 一块贴纸**。第一版用 `tube_mesh` 给三个点、宽度 75 mm、厚度 30 mm，渲染出来是贴在耳朵上的一个方块。改成真正的 **torus**（`major 0.033 / minor 0.0085`，轴向对齐马尾方向）才读成"发圈"。
2. **颜色经过 sRGB→线性**。`luma_tint` 的内部会把目标色按 `^2.2` 转成线性，所以"奶油白 `(250,238,210)`"落在贴图里是 `(0.94,0.86,0.66)`——想得到视觉上的奶油色，目标值必须接近纯白；一开始填 `(214,186,146)` 出来的是土黄。
3. **`image=None` 会继承模板贴图**。发圈材质只是改了 `Lit Color`，没换贴图，于是底色来自 Tops 的橄榄绿，黄色被乘成橄榄黄——补一张纯色 albedo 才干净。这和 R11 的发现是同一件事的两面：**这几个模板材质的颜色主因是 `Lit Color` × 贴图，两者都得管**。
4. **细的侧鬓读成"乱线"**。短发版原本在 `a=±96°` 留了一对 48 mm 的锁，正面看是两根挂在颧骨上的细丝；合并到 `±124°/±152°` 之后才干净。

## 4. 限制（本轮没解决的）

1. **马尾不能甩**：整束刚性绑在 `J_Bip_C_Head`，转头会跟着走，但不会因为惯性/重力摆动。要做需要一条独立的尾骨链（3–4 节）+ 简单弹簧，属于"动画"而不是"造型"。
2. **五根管子看得出来**：马尾是 5 根扫掠管叠出来的，近看能分辨各自的边界与直落趋势（见 `tail_detail`），缺少发丝级的拆分。
3. **短发底是"帽"不是"剪"**：壳的收边仍是一条整齐的下摆，没有真正的层次剪裁。
4. **发型与身体无碰撞**：马尾会穿过背心肩线与后领（侧视图可见轻微相交）。
5. **只有 2 秒待机**、无 VRM 运行时验证。
6. **三套服装仍是模板网格 + 材质因子**：颜色分开了，剪裁/褶皱没有。

## 5. 复现

```bash
cd /home/user/motion-studio
/home/user/bin/blender -b build/round7/r9-characters/GenkiRound/GenkiRound.blend -t 2 --python-exit-code 1 \
  -P workbench/r-experiments/probe_character_r12_genkiround.py -- \
  --workdir build/round8/r12-genkiround --evidence-dir docs/media/evidence/r12-genkiround \
  --out build/round8/r12-genkiround/r12-genkiround.json
# 只调发型：--skip-anim（约 67 s）
```

数据契约（`r12-genkiround.json`，schema `r12-genkiround/v1`）：`hair`（style / shells / strands / tails / tie / ahoge / vertices / bbox / tip_z / generator）、`face`、`outfit`（`lit` + `texture_tint`）、`stance`、`animation`、`renders`、`outputs`、`vrm_ok`、`limitations`。

## 6. 三个人到齐之后该做什么

现在"三个明显不同、可编辑、可动画的角色"这条线在**造型**上成立了，缺的是三件不同性质的事：

1. **发丝级质感**（美术）：现在的锁都是 6–13 mm 的薄片，任何角色凑近看都是"片"。
2. **会动的头发**（动画）：马尾/长发需要尾骨链，否则转头时发型是"焊"在头上的。
3. **服装剪裁**（美术）：三套衣服目前只是同一件制服的三种配色。

如果只做一件，我建议先做 1——它同时改善三个角色的近景，而 2 依赖骨架改动、3 依赖新的网格，都会把范围扩大一轮。