# 成片输出成本：一次被自己证伪的成本拆解

**状态**：实验记录（2026-12-23）。场景课已经把「一门课 = 一间房」跑通，接下来的真问题是**成片要花多久、花在哪**。本轮原打算「把编码换成更快档位来省时间」，实测后有三个假设被证伪，留下了可复现的读数与两个默认安全的旋钮。

![每帧成本拆分与编码档位实测](media/evidence/furniture/film-output-budget.webp)

## 1. 结论：8 分钟的片，8 分钟出片，约 1× 实时

`courses/study-scene`（22 章 / 183 步 / 21 物体）成片 **14 800 帧 = 8 分 13 秒**，`render` 阶段 **499.8 s**，每帧 31.9 ms。

拆开看：

| 分量 | 每帧 | 说明 |
| --- | --- | --- |
| 渲染 + HUD 合成 | 28 ms | llvmpipe 光栅 + 1440×810 读回 + PIL 拼装 |
| 等编码（重叠） | 3.4 ms | 写管道被 x264 回压，已被 writer 线程隐藏 |

也就是说：**这套引擎的「渲染」是毫秒级的实时画面，不是 Cycles**。真正固定在那里的 28 ms/帧，是每帧一次读回与合成的成本；它与物体数几乎无关（15 步的 `cable-tray` 28.3 ms/帧，21 物体的 `study-scene` 31.9 ms/帧，只差 13%）。

## 2. 三个被证伪的假设

**假设 A：编码回压是大头（一开始看起来像 70%）。**
`study-scene` 首轮读数里 `pipe_write_s` 331.8 s / 499.8 s = 66%，看起来编码吃掉三分之二。于是换 `ultrafast crf18` 跑完整片：**461 s vs 500 s，只快 8%，体积 41.7 MB → 108.7 MB（2.6 倍）**。原因是 `encoder_overlap` 早把编码藏进了渲染线程的间隙，`pipe_write_s` 记的是「等编码」的墙钟，不是额外成本。

**假设 B：管道缓冲太小（Linux 默认 64 KiB，一帧 3.5 MB 要切 56 次）。**
用 `F_SETPIPE_SZ` 提到 1 MiB：等编码 20.0 s → 16.5 s（−18%），整段墙钟 38.1 s → 37.5 s（**−1.6%**）。方向对，量级可忽略。

**假设 C：x264 多线程抢走了光栅的核。**
把编码线程限制成 1 / 2：39.3 s / 37.2 s，与默认 38.1 s 在噪声内。**这个开关没有收益，已经删掉**，不留无用的旋钮。

结论：在 4 核无 GPU 的机器上，`frame_s` 稳定在 27.8–28.5 ms/帧，三种管道/线程设置墙钟相差 <6%。**成本由渲染器自身决定，编码只能被隐藏，不能被省掉。**

## 3. 本轮真正留下的东西

| 改动 | 行为 | 是否值得用 |
| --- | --- | --- |
| `--encode {final,fast}` | `final` = veryfast/crf15（默认），`fast` = ultrafast/crf18 | 只值 8% 时间、2.6 倍体积；**审片用 fast，归档用 final** |
| `MOTION_STUDIO_PIPE_BYTES` | 默认 1 MiB（best effort，非 Linux 自动退回默认） | 无副作用，等编码 −18%，墙钟 −1.6% |
| `MOTION_STUDIO_ENCODE_PRESET/CRF` | 单独覆盖任一项 | 给以后调档留口子 |

```bash
python3 studio.py build study-scene                # final（默认）
python3 studio.py build study-scene --encode fast  # 快审：快 8%，体积 2.6 倍
MOTION_STUDIO_PIPE_BYTES=0 python3 studio.py build study-scene   # 回到 64 KiB 管道做对照
```

## 4. 真正的省法还没做

排名按「收益 ÷ 改动风险」：

1. **章节级分段缓存**（最大收益）。现在改一章要重跑整片 8 分钟。按章切段，每段 key = 该章及其之前所有步骤的状态哈希 + 引擎哈希 + 主题，改末尾一章就只重渲该章（约 20–40 s）。这要动 `render.py` 的出片契约与 `silent.mp4` 拼接，是结构改动，留作下一轮。
2. **HUD 静态层缓存**。标题栏、键位图、页脚每帧重画一遍；缓存成贴图可省掉一部分 PIL 合成，估计能砍 3–6 ms/帧。
3. **读回减量**。14800 帧读回 8.3 GB 颜色 + 2.2 GB 叠加层；内部分辨率与 HUD 分层后可以减少。
4. **帧率 30 → 24**：屏幕录制类内容观感几乎无损，帧数 −20%，但要先让时间轴支持 24 fps，别为此改契约。

## 5. 复现

```bash
# 成本拆分
MOTION_STUDIO_RENDER_STATS=1 python3 studio.py build study-scene 2>&1 | grep -o '"frame_s":[^,]*\|"pipe_write_s":[^,]*'
# 三种管道设置（cable-tray，约 38 s 一轮）
for v in 0 1048576; do MOTION_STUDIO_PIPE_BYTES=$v MOTION_STUDIO_RENDER_STATS=1 python3 studio.py build cable-tray; done
MOTION_STUDIO_ENCODER_OVERLAP=0 MOTION_STUDIO_RENDER_STATS=1 python3 studio.py build cable-tray
```

## 6. 边界

- 数据来自本机：4 核 CPU、无 GPU、`llvmpipe (LLVM 15.0.7, 256 bits)`。有 GPU 时渲染会更快，但编码重叠的结论不变。
- 帧数 14 800 ≠ 课程标称 11 889：成片含片头与章间过渡，实际帧数是 `round(total*30)`。
- `--encode` 只影响交付视频的编码参数，不改几何、时间轴与 `built.sha256`。