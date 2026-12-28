# arac 操作 → 课程步

目标是把「请求一个 py 或 .arcd，就得到一门可播的教程」这条路打通。这一层做的是
最核心的一步：把 Arachne 的操作翻译成课程按键，且保证每一步都保住顶点对应关系，
这样 `engine/film.py` 的 `_evaluate` 能插值，成片里才有操作过程而不是静帧轮播。

## 为什么必须翻译

`engine/film.py` 第 134 行：

```python
NO_MORPH_OPS = ('ARRAY','ADD','CYL','TOR','CIRC','CRAD','APPLY',
                'PLANE','FILL','DELETE_FACE','BRIDGE','PIVOT','MODAPPLY','SPIN')
```

Arachne 的 `loft` 相当于这里的 `ADD`/`CYL`：一次提交、整块重算，只能给静帧。
第 186 行则是插值分支，覆盖 `'I','E','BEVEL','G','S','R','PS','SOFT','TS','PG'`，
它拿 `rec['origins']`（操作前每个角点位置）与操作后位置按进度混合。

所以翻译的判据不是"命令名字像"，而是**每一步前后顶点数相同、位置一一对应**。
`CYL` 一次定下 64 边，之后每步只挤出或缩放，环内顶点数不再变化，正好落进插值分支。

## 现在覆盖什么

`loft_steps.loft_to_steps(op)` 只吃 `type == 'loft'`，输入是 Arachne 的 operation
（`authoring/op-XXX.json` 里的 `operation` 字段），形状是：

```json
{"type": "loft", "segments": 64,
 "sections": [[x, z, y, rx, rz], ...]}
```

`sections` 每行五个数，单位毫米，y 朝上，rx/rz 是椭圆两轴半径。翻译成：

| 步 | 命令 | 说明 |
| --- | --- | --- |
| 1 | `CYL <segments>` | 半径 1 的圆环，环内顶点数在这里定死 |
| 2 | `S <rx0>` | 缩到第一段半径 |
| 3 | `S Y <rz0/rx0>` | 压成椭圆（圆形截面时省略） |
| 每段 | `E Z <dy>` / `S <rx_i/rx_{i-1}>` / `S Y <椭圆比变化>` | 挤出，缩放，必要时再压椭圆 |

`S` 支持分轴是 `engine/command_catalog.py:68` 写明的：`S <轴|XY|XZ|YZ> <倍率>`。

## 对账结果

n29 百褶裙第一步 loft：11 段 × 64 边。翻译出 33 步，跑完：

```
VERTS 704 expected 704
FACES 640 quads 640
ring z=0.0000 rx=0.2500 ry=0.1770 n=64
...
ring z=0.3450 rx=0.1580 ry=0.0800 n=64
```

11 个环的 z 与 rx/ry 逐环等于 `sections` 的原值，顶点数等于 `segments × 段数`，
面数 640 全为四边——与 Arachne 自己 loft 出来的 640 个四边形一致。

跑的时候踩到两个坑，都记在脚本里：

- **挤出后的环还停在上一环位置**，`translate` 要给增量不是绝对高度，否则 8 次挤出会累计到地面（第一次跑出来是条拖地长裙）。
- **每次挤出会把上一环的圆环面留在原地**，`cap=false` 时要显式删掉这些 n-gon，否则多出 11 个 64 边的面（651 个面里 640 四边 + 11 个 n-gon）。

## vertexPatch 为什么翻不了（2026-12-26 实测）

褶皱是 n29 裙子的美感来源，它由 `vertexPatch` 完成：一次提交 704 个顶点的新位置。
原本以为可以归约成「选一批交替顶点 + 沿法向移动」，用两个检查点 GLB 对比后否掉了。

`analyze_vertex_patch.py` 跑 001.glb → 002.glb 的结果：

| 观察 | 数值 |
| --- | --- |
| 移动顶点 | 1,920 / 2,560（含 UV 拆点） |
| 每环唯一角点数 | 48（共 64 个角点，只有 48 个在动） |
| 向外 / 向内 | 8 / 40，不对称 |
| 径向位移 | 顶环 −17.7…+10.5 mm，底环 −11.7…+11.6 mm |
| 相邻角点间隔（单位 1/64 圈） | 顶环 0.72~2.82，底环 0.52~3.91 |

最后一行是要害：**同一环内 48 个移动点的角度分布不均匀，而且这个分布随高度改变**
（0.72 收缩到 0.52）。也就是说每一环参与移动的角点位置都不一样，不是「同一批顶点
被推得更深」，而是「每层换一批顶点」。固定选择 + 一个位移量表达不了它。

结论：`loft` 能翻成 33 步按键，`vertexPatch` 不能。而 n29 的褶正好是前者不含、
后者才有的东西。想按键化褶皱，只有三条路：

1. 在 Arachne 侧把褶做成带参数的径向波（相位、深度、高度梯度、滑移），这样它能像
   loft 一样翻成两三步；
2. 用网格变形器承载褶（Lattice / Curve 修改器），课程里讲修改器参数，不逐点讲；
3. 让课程接受「一步大位移」，但 `vertexPatch` 必须先进 `engine/film.py` 的插值名单，
   那是改播放契约，得先单独做实验再决定。

## 径向比例移动可以替代 vertexPatch 做褶（2026-12-26 实测）

上一节说 `vertexPatch` 翻不了按键，于是提出三条出路（改 Arachne、用修改器、改 film 插值名单）。
回头看 `engine/mesh_ops.py` 的 `PG`，三条都不必：它本来就不调 `bpy.ops`，而是自己用 KDTree
算平滑权重、再逐个顶点位移，方向写死在 `co[k] += delta * w`。把方向换成「从截面中心指向
该顶点的径向单位向量」只多四行，其余（选区、衰减、插值记录）全部复用。

`radial_fold_probe.py` 离线模拟了这条命令，用 n29 自己的 section 表建管（704 顶点 / 640 面，
全四边），两种做法都跑：

| 做法 | 按键步数 | 顶点 / 面 | 结果 |
| --- | --- | --- | --- |
| A 选 20 个峰点，一次径向外推 20 mm，衰减 12 mm | 1 | 704 / 640 全四边 | 20 条 V 形折痕，谷是平的 |
| B 再加一次谷内收 10 mm + Solidify 2.5 mm | 3 | 1408 / 1408 全四边 | 有明暗层次和布厚，接近成衣 |

放在 loft 的 33 步之后，整条裙子 = 36 步按键，全部落在 film 已支持的插值名单里
（`PG` 在第 186 行的名单上，`SOLID` 是静帧）。对比图：
`docs/media/evidence/skirt-art/radial-fold-vs-vertexpatch.webp`（A / B 与 n29 hero 并排）。

与 n29 的差别是褶密度：我按 20 条做，n29 的褶更密更窄（每环 48/64 点在动，约 32~40 条）。
密度是 `pleats` 参数，不影响结论。

两个坑写进脚本注释：其一，`bm.verts[i]` 是跨环的全局索引，必须按 `r * segments + i` 逐环展开，
否则每环峰位错开、褶变成螺旋；其二，`scripts/form_shots.py` 把 72 mm 相机放在 1.25 倍包围盒处，
0.345 m 的裙子会顶到镜头，评审渲染要按人体尺度放大（`--scale 5`）。

## 纠偏：衰减方向、半径默认、真实选区（2026-12-26）

审查 a86e274 时发现三处问题，都影响"已经复现 PG"这个结论，先修再看下图。

**衰减方向反了。** `smoothstep(x) = 1 - 3x^2 + 2x^3` 本身是下降函数：x=0 得 1，x=1 得 0。
engine 的 `PG` 传的是 `x = dist / r`，所以近处权重 1、远处 0。探针传的是 `1 - best/falloff`，
正好把它翻过来：被选中的峰点权重 0，影响圈边缘权重 1。改成 `smoothstep(best / falloff)` 后
`maxdisp` 从 0.00000 变成 0.02000（外推 20 mm 生效）。

**默认半径从 0.5 m 改成 0.012 m。** 原来的默认值和文档示例都是 `--falloff 0.5`，对一条
20 cm 半径的裙子等于全选，下次实验很容易再踩。

**第三处是 k 公式本身写错。** 加"腰头不褶、褶深沿高度张开"时把区间搞反了：
`t = (v.co.z - top - waist) / (height - waist)` 在 section 表里（下摆 z=0、腰 z=345 mm）
恒为负，clamp 后 k 全是 0，位移被乘成零。正确写法是以下摆为起点量到腰：
`t = (band - v.co.z) / (height - waist)`，`band = top - waist`。

### 真实选区：现有选择器凑不出来，需要一行放宽

探针用 `bm.verts[r * segments + i]` 直接索引建选区，课程里必须走选择命令。
`LOOP where='open-chains'` 加上 `every N` 看上去正合适（每 N 条纵向边链取 1 条），
但 `engine/mesh_ops.py:169` 有一句 `if len(ends) != 1: raise ValueError('Open chain needs
one boundary endpoint')`——它要求每条链**恰好一个**边界端点。裙子是两端开口的筒，
每条纵向链两端都是边界，于是直接抛错，一条都选不出来。

在 `verify_open_chains_selection.py` 里复制了一份只放宽这一句的实现，其余（共面续边追踪、
排除闭合环、按极角排序、every-N）完全照搬，结果：

| 截面 | every | 选中边 | 顶点 | 每环 | 角度间隔 | 螺旋 |
| --- | --- | --- | --- | --- | --- | --- |
| 椭圆（现状） | 2 | 320 | 352 | 32 | 4.14°~24.41° | 有 |
| 椭圆（现状） | 4 | 160 | 176 | 16 | 7.06°~41.22° | 有 |
| 圆 | 2 | 320 | 352 | 32 | 11.25° 恒定 | 无 |
| 圆 | 4 | 160 | 176 | 16 | 22.50° 恒定 | 无 |

**椭圆截面选不准是几何决定的**：同一个纵向列在摆部（rx/rz = 250/177 mm）和腰（158/80 mm）
的极角不一样，按极角排序时列与列对不齐，每环选到的角度就会漂。圆截面上不漂。

所以课程顺序必须是「圆上做褶 → 再分轴压成椭圆」，而不是先建椭圆裙子再加褶。
`radial_fold_probe.py` 现在按这个顺序跑（`--round-first 1`，默认开），
`--round-first 0` 保留旧路径供对照。

`CHECKER` 也试过：它在整圈 704 个顶点上按极角每 2 留 1，跨环混排会得到螺旋；
带步长的写法要求每个选中点恰好 2 个邻点在选区内，全选时是 4 个，直接报错。只能用于单环。

### 精修后的参数与结果

| 参数 | 值 | 作用 |
| --- | --- | --- |
| `--pleats 32` | 32 | 每 2 条纵向链取 1（64/2，满足 every 的整数倍要求） |
| `--depth 0.020` / `--valley 0.008` | 20 / 8 mm | 峰外推、谷内收 |
| `--waist 0.030` | 30 mm | 腰头一段不褶 |
| `--gradient 1.0` | 线性 | 褶深从腰 0 张开到下摆 27 mm（实测 pleat 78.0 → 97.9 mm） |
| `--hem 0.0035` | 3.5 mm | 下摆起伏，实测 zspan 7.0 mm |
| `--thickness 0.002` | 2 mm | Solidify，1408 顶点 / 1408 面全四边 |

对比图：`docs/media/evidence/skirt-art/pleated-refined-vs-n29.webp`
（A 椭圆上做褶 24 条无渐变 / B 圆上做褶 32 条带渐变与起伏 / C n29 原始）。

## 按键复现不了 PGF（2026-12-26 实测，未修）

`PGF` 的按键写成 `O → Alt+S → 距离 → Enter`，理由是 Shrink/Fatten 有原生快捷键。
但"有快捷键"不等于"按键能复现同一形状"。`verify_pgf_keystrokes.py` 在同一个
64×11 圆管、同一个 32 列选区上跑两条路径，半径给 60 mm（让相邻列落进影响范围）：

| 指标 | 引擎 PGF | O + Alt+S |
| --- | --- | --- |
| 移动顶点 | 704 | 352 |
| 峰点权重 | 1.0 | 1.0 |
| 相邻列权重 | 0.6351 | 0.0 |
| 最大位置差 | — | 12.703 mm（平均 6.351 mm） |

后台无视图时，`shrink_fatten` 的比例编辑衰减完全不生效，只移动精确选中的点。
Blender 的 `proportional_size` 在有视图时按屏幕空间解释，无头环境退化为零影响，
所以这里的 12.7 mm 不能直接推广成"GUI 下也不一致"——GUI 行为尚未验证。

但它已经说明一件事：**"按键可复现"这句话目前没有证据支撑**，不能写进课程。
两条出路：

1. 把 `PGF` 改成无衰减（只有选中点移动），这样与"不开 O 的 Alt+S"严格一致，
   代价是褶变成硬尖峰，要柔化就得选更宽的顶点集；
2. 保留衰减，课程里明示"O 开启后影响范围由 Blender 视图决定，渲染结果与本课几何
   有差异"——教学上不精确。

顺带一个系统性问题：`engine/scene.py` 只校验 `len(hints)==len(keys)`，不校验按键
是否真的能产生该步几何；`render_plan.py` 把 `keys` 逐 token 高亮上屏。所以按键写错
也照样显示，成片不会报任何异常。

## 现在还不覆盖什么

- `vertexPatch`：褶皱是顶点位移，要翻译得先解决"选哪批顶点"。课程的选择只有模式 + `RAD`/循环那几种，按角度选 20 组交替顶点还没验证。
- `assignMaterial`：可以翻成 `MAT` 命令，但面组归属要先映射到课程的面选择，没做。
- 课程 JSON 生成器：现在只产出命令序列，还没拼成 `chapters/steps` 结构，也没跑 gate 和 film。

## 两个脚本

- `loft_steps.py`：纯函数，不依赖 bpy，给测试用。
- `build_loft_steps.py`：bpy 执行器，把序列真跑一遍并逐环报尺寸，用于对账。
- `skirt_steps.py`：手写的 19 步版（含褶），用来验证"含褶的裙子也能全用按键做出来"，是目标形态的样件，不是自动派生结果。

## 复现

```bash
python3 tests/test_arachne_course_loft_steps.py
blender -b --factory-startup -P workbench/arachne-course/build_loft_steps.py -- \
    --op /home/user/arachne-lab/work/pleated/authoring/op-001.json --out /tmp/loft-steps.blend
```
## 按键在成片里怎么显示，以及它到底校不校验（2026-12-25 实测）

从已渲染的 `_site/practice/cup/lesson.mp4` 抽帧（`docs/media/evidence/keys/hud-keys.webp`）：

- 每一步把 `keys` 按 ` → ` 拆成若干行，每行左边一个圆角方块放 token，右边一行说明。
- token 原样上方块，不解释也不限形态：倒角那步的 `滚轮至 3 段` 同样是一个方块。
- 已经按过的行标绿色对勾、文字变青；当前行橙色高亮；数值行的方块显示实际输入（`目标 -1.8`、`宽度 0.06 米`）；`Enter` 单独一行写「回车 / 确认」。
- 左上角 `op_hud` 还画一张小卡，标题取 `hints[0]`，方块是当前那个键。

校验只到条数为止。`engine/scene.py:420`：

```python
if not hints or len(hints)!=len(keys): raise ValueError('Check hints: '+cmd)
```

负控（`E Z -1.8` 是 4 个 token）：

| 输入 | 结果 |
| --- | --- |
| 4 条任意说明：`按住 Ctrl+Shift+Alt` / `同时滚动滚轮` / `用鼠标右键确定` / `双击空格` | **通过**，照常出 keys `E → Z → -1.8 → Enter` |
| 3 条说明 | 被拦：`Check hints: E Z -1.8` |

也就是说写错操作、写错修饰键、把不存在的按键塞进去，只要条数对得上就一路过到成片，画面上照样高亮、照样打勾。`PGF` 那个 12,703 mm 的差异属于同一类问题：token 是字符串，没有任何环节把它真跑一遍再和对几何。

### Archive-only cardcase preview experiment

The opt-in `run_cardcase_archive_preview.py` reconstructs a short local movie from
one editable ARCD, not an authored Python modeling script. It extracts the
registered GLB, runs the official native evaluator on the embedded recipe, and
requires final GLB byte equality. The official native viewport captures every
prefix with actual camera and mesh inventory readback; the existing pinned V8
compositor and floating HUD generate the movie. The clip's holds are *new*
teaching timings, not original author/GUI timestamps. No historical input keys
or per-transaction CLI receipts are claimed. This pilot covers flat identity
node recipes containing retopology/assignMaterial with no transform frames;
the cardcase camera and three stages are explicit experiment constraints, not a
general director or a new DSL. Raw material names remain in source provenance.

Tested with the clean official Linux 0.4.0 CI build `fefa56c33d593cef0d112ed7af4baac38e156b97`.
The cardcase's 13 prefixes reproduced the 908-triangle final registration byte
for byte; local native viewport captures and exact source pixels were verified,
13 active anchors were found. Two full runs yielded the same 318-frame, 13.25-second MP4 SHA-256 (`5c96ed88…`); 26 decoded hold samples were checked. The composer rejects mismatched archive and replay/capture digests. A native CLI attempt to open the empty base GLB
was rejected (no registrable triangle mesh); opening prefix one succeeded, but
material reassignment was rejected because the active paint material would
lose its UV binding. No fake CLI receipts were created. The original archive
remained unchanged and the independent direct recipe evaluator is the basis of
this preview. The movie is not a formal registry entry.

```bash
python workbench/arachne-course/run_cardcase_archive_preview.py \
  --archive /path/to/cardcase.arcd --runtime /path/to/official/resources \
  --v8-file /path/to/pinned/lesson-visuals.mjs --out /tmp/cardcase-preview
```

### Real object-mode UI Flow evidence (same cardcase)

The official UI Flow, not a second executor, recorded a real selection of node 5
and actual `G Y 0.005 Enter` input in its native viewport using the package's
sandboxed browser launcher. Eight trusted input events, revision 0→1, undo
1→2, and official `ui run --teach` 2→3 were observed; a stale-revision replay
was rejected. The recording stores an object matrix gesture, not historical key
strings. Keep independent input evidence if reporting keys. Registration GLB is
the unchanged base: the official Rust `model-glb` materializes effective
geometry from the saved ARCD manifest. All 1,816 vertex records across seven
nodes were compared: only node 5's 200 vertices move 5 mm in glTF −Z; other
nodes, UVs and indices remain unchanged; max world error ≈ 2.91e-18m.
The effective replay buffer is byte-identical to the real input result, with
only revision metadata differing. This is one object-mode movement, not a
claim about edit-mode selections or automatic CLI-to-GUI translation.

```bash
export ARACHNE_RESOURCES=/path/to/verified/official/resources
node workbench/arachne-course/cardcase_ui_flow.mjs /path/to/cardcase.arcd /tmp/cardcase-ui-proof
python workbench/arachne-course/verify_cardcase_ui_flow.py /path/to/cardcase.arcd /tmp/cardcase-ui-proof
```

### Stored rigid matrix frame and fitted camera extension

The same archive preview入口 now accepts the native recipe's embedded rigid
object-matrix frame before an actual mesh operation. It rejects duplicate,
terminal, non-rigid, UV/vertex, or hierarchical frame shapes outside this
pilot. The native evaluator receives the original committed prefix and exact
baked bytes as separate inputs; the intermediate display is explicitly a stored
matrix frame, not an extra committed mesh operation. Independent JSON/BIN
comparison checks that only the archived node matrices changed. The plan
compares every operation/frame against the archive's embedded recipe and binds
actual native capture SHA, mesh inventory and camera. No synthesized input keys.

`--camera-profile fitted-oblique` derives one safe common camera from the
actual native loader's union of all prefix bounds, rather than copying the
cardcase-specific camera. Existing cardcase default and film remain unchanged.
The 26-operation folded Sea Breeze eyewear ARCD yields 27 real viewport captures
(26 mesh operations + one embedded 4-object rigid frame), 768 video frames at
24fps (32s), final GLB byte-identical to the original. The transform row derives
82°/90° from actual relative matrices; no continuous folding trajectory or GUI
recording is invented. 24 visible target anchors; missing anchors are suppressed,
not guessed. The initial full material title on state 22 did not fit; reusing the
existing short operation card restores the action and actual color, while the
full source material name remains in proof. All 27 semantic cards remain
visible. Complete cardcase rerun still yields original MP4 `5c96ed88…`.

```bash
python workbench/arachne-course/run_cardcase_archive_preview.py \
  --archive /path/to/folded-eyewear.arcd --runtime /path/to/official/resources \
  --v8-file /path/to/pinned/lesson-visuals.mjs --title '海风·椭圆太阳镜' \
  --camera-profile fitted-oblique --out /tmp/eyewear-preview
```

Real UI extension evidence (separate experiment source ZIPs): the original
foldable eyewear, without modifying its mesh or object origins, was opened in
the official sandboxed GUI. Numeric 3D cursor, pivot mode, Ctrl multi-selection
and actual `R Z -90 Enter` then `R Z 82 Enter` rotated each pair of barrel/arm
objects. Each isolated operation was officially recorded, undone, and replayed;
wrong model fingerprint or stale revision were rejected. Official Rust effective
GLB export compared all 21 nodes and 21,712 vertex records against the authored
folded reference, max world difference 3.836e-17m, UV/index equality; only the
selected hinge pairs rotated. The second undo preserved the first hinge action.
This demonstrates real GUI rotation, not automatic semantic translation of every
archived matrix; the earlier separate cardcase screenshot verifier supported only one object
translation. The later rotation-specific binding is described below.

### Optional archive-derived hero and exact cover

`--intro` adds an opt-in 3-second, 15-degree native camera orbit from the exact
registered final GLB; 72 different rendered images, unchanged model geometry.
It reuses `arachne_native_intro_capture.mjs` and `arachne_native_intro_compose.py`
with the existing `engine.render_plan.hero_layout`. Archive-prefix mode binds
archive/GLB/plan/replay/native capture digests to an exact clean official Linux
CI runtime and CLI hash. The official Windows x64 0.4.0 package also has a
descriptor-based entry using the same pinned Windows package/CLI as the
registered scene renderer; the older published-course runtime pin is unchanged.
Windows layout/argument/pin contracts are tested offline, not a claim of a
real Windows capture or byte-exact replay acceptance. Install once with the
existing runtime installer (`python scripts/arachne_runtime.py --runtime-dir
<fresh external path> --install` with Node 24.22.3 on PATH), retain its JSON
outside the runtime/output, pass the descriptor's `resources` as `--runtime`
and its file as `--runtime-descriptor`. An explicit different replay runtime
requires its own `--replay-runtime-descriptor` on Windows. Linux's existing
no-descriptor invocation remains valid. A failed exact replay or camera/geometry
readback must stop, regardless of platform.
The subtitle derives from the first archived operation; all title text is fitted
to the common real native image bounds across the orbit, retaining one font
size. Existing `attach_procedural_intro` stream-copy verifies all decoded
frames and does not change the teaching operation time axis. The exact cover
extractor verifies the 1200×675 lossless WebP is identical to frame 0 resized;
`local-preview` sidecar is not a release registry entry.

On the folded eyewear archive, the 3s hero plus 32s source geometry movie
produced 840/840 identical decoded frames, including all 768 original teaching
frames. The title is 「海风·椭圆太阳镜 / 从四边面网格开始」, with no fabricated
human keys. To generate the independent local preview, append `--intro` to the
previous archive-only command. The geometry-only film remains available as the
unchanged source track.

### 归档动画与真实键鼠交叉验证

- 原生 ARCD 片头在眼镜、薄卡包两份独立最终工程上实际渲染，每份 72 个不同的相机角度帧（3 秒、15°）；分别与原 768/318 帧合成并逐帧验证，首帧封面不另行排版。
- 真实 UI 验证扩展到眼镜左右镜腿的 R Z -90 / +82，以及 NAGI 滑轨注册副本的两个选择对象 G Z -0.025。后者来自原 Blender 工程六个部件的隔离注册副本（只为副本补 UV），不是原作者 GUI 操作证据。真实记录、轴/枢轴、对象矩阵及不变部件经独立核对；X 轴尚无真实样本。普通 CLI 配方仍为程序化，不由相似快捷键升级。
- [动画归档恢复实验](animation_archive/README.md) 复用了现有 timing projection，对保存的眼镜 ARCD 独立读回 386 个关键帧、5 条轨道、28 步历史，重渲染 96 帧并由运动变化识别六章。只读观察使用标准 WebVTT，不把动画帧当作建模步骤。只在此验证过的刚体根对象和访问器结构内使用，不是通用动画验证器。

### Rounded tray (native topology probe)

`python workbench/arachne-course/rounded_tray_probe.py --runtime RUNTIME --out NEW_DIR`
uses the existing native authoring helper to create a plane, set its true proportions,
round each original corner independently (12 mm, six segments), extrude, inset and
extrude the cavity. The saved archive, request/receipt pairs and GLB checkpoints are
the evidence; no keypress or GUI recording is claimed. Material assignment can be
rejected by the native registration when the original painted material would lose
all valid UV faces; the probe deliberately retains the default material.
The same `replay.mjs` accepts archived append-only primitive creation (its stored
node is an output index, not an edit target) and `archive_prefix_plan.py` translates
the archived parameters into the existing transaction visual. This is an opt-in
local geometry experiment, not a published course or release.

The rounded-tray archive now exercises the original transaction visual with an
actual second-camera corner inset. Its native evaluator returns the *new*
selection during replay (not the original authoring receipt). The corner
adapter accepts one unambiguous planar polygon corner, validates the removed
point, unchanged bystanders and connected generated boundary, then records
the exact arc coordinates. The capture uses the existing native camera fit,
restores the original camera and requires identical main RGBA bytes. The plan
independently checks the position delta and first-visible boundary-adjacent
samples; unsupported or hidden geometry gets no purported corner locator.
The retained geometry timing is unchanged; the optional native 72-frame
title orbit remains a separate prefix and the card is the movie's frame zero.
Multi-corner, nonplanar, split/split-UV ambiguity, or unmapped selection
continues without the local inset. This is not a GUI keyboard trace.

### Rounded two-slot strap slider

`python workbench/arachne-course/rounded_slider_probe.py --runtime RUNTIME --out NEW_DIR`
shares the same actual native rounded profile helper as the tray. The 12-step
route opens the inset face, subdivides two inner edges, bridges the central
segments, region-extrudes the whole perforated sheet, and assigns a warm
brass-tone material to selected top and side records (leaving the original
paint registration on the underside). The geometry is one connected closed
genus-2 shell (44 × 32 × 4 mm), not intersecting primitive parts. The original
and split-material triangle POSITION/UV/NORMAL inventories match exactly in
the verified fixture. The colour is not a metallic PBR claim.

The alternative union prototype committed geometry but later failed native
history digest verification; the bridge-then-solidify prototype refused
the same sheet that successfully region-extrudes. The latter has two logical
faces with consecutive collinear corners, despite positive render triangle
areas; that observation does not establish the native kernel cause. Neither
failed route is used for the final archive. Keep the scope local; these do
not by themselves justify a new upstream PR.

### Threading the existing two-slot slider

`python workbench/arachne-course/threaded_slider_probe.py --buckle V5.arcd --runtime RUNTIME --out NEW_DIR`
takes the actual previously verified buckle archive, not its Python author
script. It extracts the registered GLB, independently evaluates all twelve
embedded operations and compares each native CLI transaction to that prefix
before adding three new operations: a guided loft, native vertexPatch to give
the webbing a rounded rectangular cross section, and material assignment.
The route is specific to the verified 44 × 32 × 4 mm buckle; arbitrary
buckle geometry is refused rather than silently reused. The native loft
has 32 control sections, 16 around each cross section and two samples per
interval. All 1008 logical points map uniquely to its evaluated loft,
max correspondence distance 3.73e-9 m. The final model has 2 editable objects;
the first twelve checkpoints and final output were independently replayed
byte-for-byte. The source archive remains unchanged.

Run the independent static clearance and surface audits on the resulting
directory, using its extracted `buckle-source.glb` as the reference:

```bash
python workbench/arachne-course/verify_threaded_slider.py NEW_DIR/final.glb \
  --reference NEW_DIR/buckle-source.glb --belt-node 1 --out NEW_DIR/strap-geometry-proof.json
python workbench/arachne-course/audit_threaded_slider.py NEW_DIR \
  --reference NEW_DIR/buckle-source.glb
```

For this exact extruded buckle, every clipped belt triangle inside the
buckle's thickness slab lies in one convex slot; the 320 clipped triangles
have minimum supporting-line clearance 3.627 mm. Both holes are passed
at both slab boundaries; measured cross sections are 28 × 1.4 mm.
The independent audit rejects the two translated collision controls,
tests 2174 non-shared-vertex AABB candidate triangle pairs, and compares all
oriented POSITION/UV/NORMAL triples and node transforms across the material
operation. The side section is reconstructed from actual triangle-plane
intersections. This proves a relaxed static threading route, not a sewn
locking loop, physical friction, load capacity, or shared-vertex self-overlap.

The unchanged archive-only preview runner generated a 24.5-second native
movie (516 teaching frames plus 72 camera-orbit frames, 588/588 decoded
parity); its caption also includes the verified later loft capability.
This is a local experiment, not a new Release or GUI-recorded course.

### Folded anchoring strip and two static adjustment positions

The previous threaded-slider archive can be reused without recreating its
authored script. `folded_slider_probe.py --source THREADED.arcd --runtime RUNTIME
--out NEW_DIR` checks the exact source GLB, replays fifteen native transactions
and compares every checkpoint before appending three real operations: a
second loft, rounded rectangular reprofile, and warm terracotta colour.
The new 24 × 0.9 mm independent anchor strip wraps the middle bar inside
the existing 28 × 1.4 mm running strip and returns to two overlapping tails
underneath it. These are separate editable mesh nodes, not a complete sewn
bag strap. The second strip has 1264 unique geometric vertices and 2524
triangles (one closed connected surface).

`slider_adjustment_probe.py --source FOLDED.arcd --runtime RUNTIME --out NEW_DIR`
reuses the exact folded fixture, preserves all eighteen previous checkpoints,
then reparameterizes two straight running-strip tails in a native vertexPatch.
The ends move from −42/+68 mm to −32/+78 mm, with the central region fixed.
This is a second static state, **not** sliding material-point motion.
Both actual archives independently replayed byte-exact (18/18 and 19/19).
The observed native ring centrelines measure 128.671554672 and
128.671550947 mm (difference < 0.000004 mm); 848 central ring vertices are
unchanged, the buckle/anchor are exact, and the observed section perimeter
and area agree. Verification of both three-mesh GLBs uses the earlier
convex through-slot clipping plus independent cross-mesh separating axes:
minimum conservative distances are 1 mm between straps and 0.712 mm from
anchor to buckle. Self-check excludes shared-vertex pairs; two translated
contact negative controls must fail. Run:

```bash
python workbench/arachne-course/verify_folded_slider.py A/final.glb \
  --buckle-ref V5.glb --strap-ref THREADED.glb --out A/fold-geometry-proof.json
python workbench/arachne-course/verify_folded_slider.py B/final.glb \
  --buckle-ref V5.glb --strap-ref THREADED.glb --out B/fold-geometry-proof.json
python workbench/arachne-course/compare_slider_positions.py A B
RUNTIME/runtime/node/bin/node workbench/arachne-course/verify_fold_static_pose.mjs RUNTIME A B B/static-pose-proof.json
```

The actual mesh cut (X=0.123 mm) produces a matched-scale section diagram.
No stitching, lock, load or cloth simulation is claimed. The archive plan
can now conservatively describe a one-axis paired endpoint redistribution
when ordered triangle records demonstrate a fixed middle, unchanged
bystanders, same span, and matching endpoint motion. Otherwise display the
original vertexPatch description; no GUI route is inferred.

The archive-only preview also has an opt-in `--reference-archive THREADED.arcd`
to recap already taught knowledge. Embedded native recipe v2 base metadata
and base BIN, operation and stored transform prefixes, the unique boundary
checkpoint and actual archive GLB bytes must agree. The renderer verifies
that reference proof again, retains every state with the original teaching
clock in the manifest, and changes only the derived holds: earlier states
8 frames, reused boundary 18, subsequent states unchanged. Missing or
different reference rejects rather than silently compressing. Default
preview and release paths are unchanged. On the actual second pose, the
full film is 29.5 s (72 opening + 636 teaching frames); the opt-in reference
version is 13.42 s (72 + 250) with all nineteen states, retaining normal
timing for the four new operations.

### N29 海风百褶裙：源时钟与完整教学预览（2026-12-28）

原 V1 发布中的 ARCD/GLB/lesson.mp4/source-evidence.zip 逐一核对登记摘要，19 个原始源码证据文件与仓库字节一致。直接从 ARCD 的 embedded recipe 重新回放，使用正式 Linux CI artifact 17906432449（clean 0.4.0 / 33470d940a1320e71ec06b82cf1d9b911e504a4d，CLI SHA256 `12145fec7310932343bb18101501071d2fd2ee3d21b5321cbd77c932eb7b68cf`），12/12 历史检查点 GLB SHA 完全一致，最终 GLB 263744 B、原 ARCD 65894 B 不变；无需修改原模型或历史运行时，也不声称历史 GUI 执行。原始 318 帧的 PTS（24 fps，1/12288，每帧512 ticks）保持。沿用 archive source-camera，并使用 pinned V8、三份精确 Noto CJK 字体和现有浮窗合成。

新 sourceTiming `semanticPolicy=source-event-label-v1` 只在已绑定、完整采样的真实程序事件中投影 sourceEvent.name/line/短标签；源 label 标明「源：」，不替代几何测量或提升证据等级。不改变 archive-only 的 sourceLine:null；旧无 marker 计划原样验证。真实 N29 第2/3步从相同「704 个顶点位置」分别显示原事件「单向褶皱起形」与「加深16个真实折返」，继续保留同一实测数值。实际新版12/12 源标签与数值卡可见，0 fallback；12/12 原生捕获 SHA 与无源标签版逐项相同，尺寸5/6（第3步和第2步尺寸相同，因空间安全抑制）、操作/引线或尺寸卡11/12，原机位12/12。伪造源名、行号、标签、换序、错误/丢失 policy 及 source event SHA 的实际回验失败，原 plan 仍通过。

原生相机72个独立帧、15°旋转，独立片头3秒；新版完整影片390帧、16.25秒，源正文318帧和前缀72帧均逐解码 MD5 一致。正文24抽样 MAE2.188/8，片头72抽样 MAE1.664/8。同源完整影片 SHA256 `db7c5795cb58fc76d2f369bf35e0d636afca33fb2c7d0189372a4b48e43fb191`；首帧1200×675封面逐像素重算，SHA256 `6f1517346d26f43b9a96a3b84ff65cb543f81ea2b35ac8e776cffddf9b056172`。源课程的 `--source-course --source-film --camera-profile source-camera --intro` 同时生成现成三切片离线播放器和 player-report，旧影片、正文、含片头版本及原源码同一个教学事件/时间轴，旧历史 Release 不覆盖。此次为本地预览，不在 Git 中存放视频，不新增正式 Release 或第二索引。

浏览器实际以封闭原生 runtime Chromium 运行，HTTP及 file:// 两种入口 × 3切片 × 12步骤全部72次跳转对应相同原始源码行/精确时间，390/1280px 无横向溢出；两项既有浏览器用例也实际通过。下一步正式发布应复用已有 registry/immutable Release 路径而不是将本地证据误作公开索引。

### Source-bound archive course Release
Use the existing **Procedural completion cover release** workflow on master
with an already registered native archive course tag (e.g.
`course-n29-native-pleated-skirt-V1`), a new version, `native_archive=true`,
`recover_intro=false`, `publish=false` first. It downloads/validates every
original registered asset, uses the official pinned Windows runtime, rebuilds
the exact source-clock preview, invokes the existing shared player/cover code,
tests actual HTTP and file playback, and independently verifies the frozen
package on Ubuntu. The old Release and source clock remain immutable. Only
the existing publication workflow may register a new Release, in
`releases.index.json`; no videos or local preview evidence are committed.
Do not treat this opt-in production path as a fully validated Windows release
until the real proof run passes.

The first Windows pilot (run `52224880890`) verified the original Release
assets and installed the pinned runtime, visual source, fonts and FFmpeg,
but stopped before viewport capture: the official 0.4.0 Windows console
exports `hardwareRenderArgs`, not `launchRenderBrowser`. Archive capture,
intro capture and existing scene capture now use a shared launcher. It
selects the official newer export when present; otherwise it uses the
verified console's packaged Playwright with the same native executable,
hardware arguments, and `chromiumSandbox: true`. A failed modern launch
never falls back. The new unit controls exercise both export shapes without
claiming a real Windows render; the next proof-only run is the acceptance.

A separate source-clock check now reads actual integer presentation
timestamps via FFprobe for every frame (not just frame count, mean rate,
duration or decoded RGB). A stream-copy negative control changes one PTS
without changing the decoded image sequence or aggregate video metrics;
the frame-clock gate rejects it. The retained real N29 three-cut package
passes 318/318/390 exact timestamps, and its offline player again passes the
72 HTTP/file playback and source-line seeks on official Linux Chromium.

After a successful proof-only run on the unchanged master commit, reuse its
run number as `source_package_run` with the same old tag/version, native
archive mode enabled, `recover_intro=false`, and `publish=true`. This path
skips both producer jobs and downloads the actual run-bound GitHub artifact
ZIP by ID/SHA/size. It accepts a successful, unambiguous first-attempt run
with both native preparation and Ubuntu independent verification successful
and publication skipped. It rechecks the complete frozen package before
release creation and registers only through the existing Release index.
If the proof source or package cannot be verified, the artifact expired, or
an actual producer input changed, stop rather than rerendering implicitly.
A later master may reuse the frozen proof only if it is a true descendant
and its entire changed-file set is limited to the narrow verifier, tests,
docs and publisher allowlist; the workflow's full producer/check prefix
must be byte-identical. The Release tag points to the current publication
verifier; the Release notes explicitly bind the original production commit,
run, artifact ID and ZIP digest. The original 16 assets and source entry
remain byte-identical. Leave `source_package_run` empty for the normal proof path.

If native preparation succeeded but the independent checker failed, the
ordinary single-run input still rejects it. Run the read-only
`native-package-revalidate.yml` first; after it succeeds, pass
`source_package_run=PRODUCER_RUN:REVALIDATION_RUN` to the same existing
publisher. Both official first-attempt runs, the original package ZIP,
the revalidation receipt ZIP, and the frozen entry SHA must agree. The
publisher performs the full check again, records both run identities in
Release notes, and never rerenders or modifies the original media. Failure,
expiration, changed producer inputs, or missing receipts stop publication.


The real Windows proof run `52240537368` passed Windows capture and Chromium
player checks and independent Ubuntu package verification. A separate
publication runner `52248160385` refused the package before creating any
Release: the same NumPy/Pillow versions selected a different OpenBLAS CPU
kernel. Independent recomputation of the actual ZIP revealed 57 differences
exclusively in screen-space `targetRect` and `axisDirections`, at most
1.14e-13 pixel and 1.12e-16 dimensionless respectively. Verification now
compares only those two derived screen-space fields within four binary64
ULPs with absolute caps; all other plan fields, including selected geometry,
world dimensions, ray anchors, source rows, original plan hash, time clock
and every actual asset digest remain exact. The original plan bytes are not
modified. The actual frozen 16-file package passes both SkylakeX and Haswell
OpenBLAS kernels, and tests reject even a one-ULP change in any world-space
measurement or anchor, as well as a five-ULP screen-space change.
