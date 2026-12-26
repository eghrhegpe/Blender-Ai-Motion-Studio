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

`MOTION_STUDIO_FILM_SEGMENTS=1` 把整片按章切段：每段用 `MOTION_STUDIO_FRAME_RANGE` 单独渲染成无声 mp4，全部完成后 `-c copy` 拼接、再与共享 cue 轨合成。新版 schema2 的每段 key 绑定**完整课程顶层输入/总步数、绝对帧区间、章节前缀和实际求值几何、取景与指针采样、引擎/字体/主题/编码**。首尾段额外绑定最终成品几何；修改末章可能同时失效首段，只有完整依赖未改变的中间章继续复用。

| 场景 | 整片单次 | 分段首跑 | 无改动重跑 | 改末章 |
| --- | --- | --- | --- | --- |
| `cable-tray`（1 208 帧 / 4 章） | 39.3 s | 43.9 s（+12%） | **2.4 s**（16×） | 16.7 s（2.4×） |
| `study-scene`（14 800 帧 / 22 章） | 499.8 s | 563.9 s（+13%） | **6.6 s**（75×） | **42.5 s**（11.8×） |

三次读数说明三件事：

1. **画面完全等价**。`cable-tray` 分段与整片的逐帧 RGB 指纹 **1208/1208 完全一致**（`MOTION_STUDIO_FRAME_HASHES` 对齐比对），切章不改任何一帧。
2. **首跑要付 12–13% 的启动税**：22 段就是 22 次进程启动 + 加载课程状态，一次性的；之后都走缓存。
3. **迭代成本从「整片」降到「一章」**：改末章 42.5 s vs 500 s。章越长省得越少，`study-scene` 每章 84–1 325 帧（中位 799），所以最坏情况约 45 s。

新版缓存落在 `build/<course>/film-segments/<key>/`，每段 receipt 验证影片与帧指纹。
`segments.json` schema2 记录每段的帧区间、key、命中情况与独立音轨 SHA；真实 cue 按内容摘要命名 `cue.<sha256>.wav`，即使所有段命中也会核验/恢复当前音轨，旧 schema1 无法确保音轨匹配，分集前须重建。上表是旧版实测，不能直接当作新版修改末章耗时。副产品：**每段本身就是一章 mp4**，所以「按章切 B 站分集」不需要二次渲染，直接从缓存取。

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
### 显式共享呈现与发布身份（单一 Release，暂未启用课程）

本地试验入口仍由已有冻结工作流负责：

```bash
python studio.py build shelf --presentation shared --v8-visuals /path/to/pinned/lesson-visuals.mjs
python scripts/build_identity.py compute shelf --presentation shared --v8-visuals /path/to/pinned/lesson-visuals.mjs --out build/shared-identity.json
python scripts/build_identity.py stamp shelf --identity build/shared-identity.json
python studio.py pack shelf --version V0.1
```

这是同一个 `studio.py` build/pack，不是第二套发版入口。使用原生冻结 replay、原有 geometry check、真实原始视口、原有片头片尾与原 cue 音轨，完整保留原30fps帧数；共享操作画面先以原始960×810像素完整居中放入正式1440×810画幅，不拉伸。旧播放器只对共享影片启用 contain，原几何/按键时间索引不变。正式注册要求网页 poster 指向成片第0帧的无损 `cover-source.png`，JPEG 仅保留兼容派生物，不能作为另一事实源。旧课程原样不动。

已有 `courses/<id>/catalog-entry.json` 可显式声明 `"presentation":"shared"`；未声明即 legacy。本轮不设置任何课程的公开选择。相同 `course-release.yml` 从冻结课程侧车读取选择；仅 shared 安装 Node、固定外部 V8，BuildID、receipt、pack、Release registry 与每日有效输入使用相同的 shared dependency SHA 及 V8 blob/SHA，不另建索引。旧发布仍按其原有模式和输入比较。实际当前16门正式课程的离线规划在本轮合并候选前后都为16门（旧发布本来已经过期，不能把它归因于本轮）；隔离把 shelf 选为 shared 后改变共享HUD，只改变 shelf 的有效输入而不改变 legacy desk。真正公开迁移应先审查完整候选，单门明确选择，再让现有每日流程接管。

本地完整书架试验使用初始显式共享源码，最终媒体的无损首帧已归档；本次最终源码将网页与注册poster统一指向该无损资产，旧JPEG试验产物不得冒充按新规则发布的成品。未改变任何公开课程文件或上传Release。

第一次本地试跑在最后至少2251/2695张正式画面合成时执行机断线，临时构建被清空。已保存冻结几何五文件SHA一致、全部2530操作帧/约2.96亿保护像素无变化、全部165真实片头片尾生成的验证；不能声称完成影片/pack。随后在保留下来的120张实际合成RGB上验证直接流式编码，与旧PNG物化路径的解码逐帧哈希一致；本次样本落盘+编码23.1s、直接流式5.4s，最终实现再次通过120帧对照，并且独立解码抽样MAE1.78<6。这不是全片耗时倍数。正式共享组装以源PNG SHA和送入编码器的每帧RGB SHA独立记录，不再物化第二套全量PNG，保留完整源帧；每步抽样和首尾实际解码对账。

同一个 Course release 工作流现在支持手动 `verify_only=true`、`proof_presentation=shared`（仅验证可覆写课程模式）；正常发版仍由冻结课程元数据选择模式。验证方式运行原 build、BuildID、pack、校验以及 canonical registry 的内存投影，仅上传 Actions artifact，禁止创建 tag、上传 Release、注册索引或部署 Pages。这样可将完整试验交给云端而不阻塞本地建模。
