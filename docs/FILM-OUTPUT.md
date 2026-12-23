# 成片输出成本：一次被自己证伪的成本拆解

**状态**：实验记录（2026-12-24）。场景课已经把「一门课 = 一间房」跑通，接下来的真问题是**成片要花多久、花在哪**。本轮原打算「把编码换成更快档位来省时间」，实测有三个假设被证伪；真正的解法是**按章分段缓存**——现在改一章只重渲一章，14 800 帧的场景课从 500 s 降到 42.5 s。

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

## 4. 章节分段缓存（本轮已实现）

`MOTION_STUDIO_FILM_SEGMENTS=1` 把整片按章切段：每段用 `MOTION_STUDIO_FRAME_RANGE` 单独渲染成无声 mp4，全部完成后 `-c copy` 拼接、再与共享 cue 轨合成。每段的 key 覆盖**该章及其之前所有章节的内容 + 引擎哈希 + 主题 + 编码参数**，所以改第 k 章只失效 k 及以后，永不失效之前。

| 场景 | 整片单次 | 分段首跑 | 无改动重跑 | 改末章 |
| --- | --- | --- | --- | --- |
| `cable-tray`（1 208 帧 / 4 章） | 39.3 s | 43.9 s（+12%） | **2.4 s**（16×） | 16.7 s（2.4×） |
| `study-scene`（14 800 帧 / 22 章） | 499.8 s | 563.9 s（+13%） | **6.6 s**（75×） | **42.5 s**（11.8×） |

三次读数说明三件事：

1. **画面完全等价**。`cable-tray` 分段与整片的逐帧 RGB 指纹 **1208/1208 完全一致**（`MOTION_STUDIO_FRAME_HASHES` 对齐比对），切章不改任何一帧。
2. **首跑要付 12–13% 的启动税**：22 段就是 22 次进程启动 + 加载课程状态，一次性的；之后都走缓存。
3. **迭代成本从「整片」降到「一章」**：改末章 42.5 s vs 500 s。章越长省得越少，`study-scene` 每章 84–1 325 帧（中位 799），所以最坏情况约 45 s。

缓存落在 `build/<course>/film-segments/<key16>/`，`segments.json` 记录每段的帧区间、key 与命中情况。副产品：**每段本身就是一章 mp4**，所以「按章切 B 站分集」不需要二次渲染，直接从缓存取。

```bash
MOTION_STUDIO_FILM_SEGMENTS=1 python3 studio.py build study-scene   # 首跑建缓存，再跑命中
```

## 5. 渲染器还能不能更快：四次否证

分段缓存解决的是「别重复渲染」，剩下的问题是「一帧还能不能更便宜」。逐项量过（`study-scene` 第 6101–6403 帧窗口，热缓存，无编码）：

| 试法 | 读数 | 结论 |
| --- | --- | --- |
| 读回变体：`read(3)` / `read_into` 预分配 / `read(4)` / `frombytes` | 0.9 / 0.9 / 0.1 / 0.3 ms | 读回本身不贵；剖析器里 63 ms 的读数归属的是 llvmpipe 首次 flush，不是拷贝 |
| llvmpipe 线程数 4 / 3 / 2 | 49.9 / 50.1 / 61.4 s（整片构建） | 默认 4 线程已最优，线程多是净损失 |
| 关掉材质通道（第二遍全量光栅） | 18.8 → 10.6 ms/帧 | **材质通道约占计算帧 40%**，但关掉就没有木/金属/织物的配色，不能砍 |
| HUD 绘制（把视口换成纯色图只跑 HUD） | 2.2 ms/帧 | 静态层缓存最多省 1 ms 级，不值得动 |

所以渲染器已经贴近 4 核 CPU 的地板：热帧 11–29 ms 的差别主要来自「这一帧是否命中缓存」，而不是某个具体阶段慢。**唯一还有意义的实现是把材质 ID 并入几何通道、只光栅一次**（需要改着色器与几何缓冲），预期计算帧 −30~40%，整片约 −60~80 s。但收益远小于分段缓存，且会让画面着色路径变成风险面，暂不做。

## 6. 还没做的省法

排名按「收益 ÷ 改动风险」：

1. **材质通道单遍化**（唯一还剩的大头）：把材质 ID 并进几何缓冲，只光栅一次，预期计算帧 −30~40%，代价是着色器改造。
2. **读回减量**：实测读回 0.9 ms/帧，只在 llvmpipe 首次 flush 时显形，优先度低。
3. **帧率 30 → 24**：屏幕录制类内容观感几乎无损，帧数 −20%，但要先让时间轴支持 24 fps，别为此改契约。
4. **段落并行**：4 核已被 llvmpipe 吃到 2.8 核，整片并行上限约 1.4×，优先级最低；真要做也就把 22 段丢进 `xargs -P2`。

## 7. 按章分集：从段缓存直接出三集

段缓存里每章是一个独立的无音 mp4，cue 音轨是整片一条。`tools/chapter_episodes.py` 按帧数均衡分组（不切章）、从 cue 切出对应区间、`-c copy` 拼接，**没有重渲一帧**：

| 集 | 章 | 帧数 | 时长 | 体积 |
| --- | --- | --- | --- | --- |
| EP1 | 1–6 | 4 667 | 2:36 | 14.2 MB |
| EP2 | 7–16 | 4 965 | 2:46 | 13.7 MB |
| EP3 | 17–22 | 5 168 | 2:52 | 14.5 MB |

![分集首尾帧：切点全部落在章边界](media/evidence/furniture/study-scene-episodes.webp)

- **切点落在章边界**：三集首尾帧分别是开场卡 / 办公桌 60/183 · 抽屉 / 靠背横档 122/183 · 竖档 / 收尾卡，没有半句被切断的口播。
- **无丢帧**：三集帧数合计 14 800 = 整片帧数，音轨按 `start/30` 从同一条 cue 切，不重新生成。
- **产出 6.6 s**：三次 `-c copy` 拼接 + AAC 封装，对比整片重渲 499.8 s。
- 想要 6 集就是 `--count 6`，切点自动重新选；单集时长与章节长度的关系由 `episodes.json` 记录。

```bash
MOTION_STUDIO_FILM_SEGMENTS=1 python3 studio.py build study-scene   # 1) 建段缓存
python3 tools/chapter_episodes.py study-scene --count 3              # 2) 切集，输出 build/study-scene/episodes/
```

## 8. 复现

```bash
# 成本拆分
MOTION_STUDIO_RENDER_STATS=1 python3 studio.py build study-scene 2>&1 | grep -o '"frame_s":[^,]*\|"pipe_write_s":[^,]*'
# 分段缓存：首跑建段，再跑全命中，改一章只重渲该章
time MOTION_STUDIO_FILM_SEGMENTS=1 python3 studio.py build study-scene
# 三种管道设置（cable-tray，约 38 s 一轮）
for v in 0 1048576; do MOTION_STUDIO_PIPE_BYTES=$v MOTION_STUDIO_RENDER_STATS=1 python3 studio.py build cable-tray; done
MOTION_STUDIO_ENCODER_OVERLAP=0 MOTION_STUDIO_RENDER_STATS=1 python3 studio.py build cable-tray
```

## 9. 边界

- 数据来自本机：4 核 CPU、无 GPU、`llvmpipe (LLVM 15.0.7, 256 bits)`。有 GPU 时渲染会更快，但编码重叠的结论不变。
- 帧数 14 800 ≠ 课程标称 11 889：成片含片头与章间过渡，实际帧数是 `round(total*30)`。
- `--encode` 只影响交付视频的编码参数，不改几何、时间轴与 `built.sha256`。
- 分段模式默认关闭；开启后成片字节与整片单次编码不完全相同（每段各自以 IDR 开头），但**解码后的每一帧一致**，已用 1208 帧逐帧指纹验证。