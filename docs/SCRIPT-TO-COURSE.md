# 脚本 → 课程草案：能自动到哪一步

[项目首页](../README.md) · [写课入口](FIRST-PASS.md) · [写课详表](COURSE-AUTHORING.md) · [文档索引](INDEX.md)

> 当前事实源 · `tools/scene_blocking_probe.py` + `tools/script_to_course_draft.py` 的口径、实测读数与已知边界。卧室线的美术读数见 [BEDROOM-BED.md](BEDROOM-BED.md) 第 10 节。

## 一句话结论

方块（含倒角方块）可以从脚本或**直接从几何**还原成 `ADD/S/APPLY/G/BEVMOD` 课程草案，逐件 bbox 误差 **0.00000 m**、顶点数**逐个相等**，用真引擎 `engine/export.py` 导出后自证；bmesh/Curve/Cloth/材质不在覆盖内，覆盖率会被量出来并写进产物，而不是被默默丢掉。

## 一条命令

```bash
# 探针录制 + 生成草案 + 真引擎导出 + 逐件比对（床架约 4 s）
python3 tools/script_to_course_draft.py --from workbench/bedroom/bed_build.py \
  --out build/draft/bed.json --verify --report build/draft/bed-verify.json
```

| 参数 | 作用 |
| --- | --- |
| `--from <script.py>` | 先跑探针再生成（省掉手动两步与 argv 陷阱） |
| `--module <path>` | 探针打补丁的共享模块，默认 `workbench/bedroom/bed_common.py` |
| `--derive-boxes` | 额外教学**探针没录到、但几何上确定是方块**的物体（从世界包围盒与倒角宽度反推） |
| `--bevel w/s/deg` `--sub n` | 全局美术覆盖（注意：会让零件胀到成品的好几倍，一般不要用） |
| `--no-dedupe` | 关闭 Shift+D 去重，一块一件地教 |
| `--verify` `--report` | 用真引擎导出并逐件比对 bbox（派生件另比顶点数） |

## 探针怎么录

`tools/scene_blocking_probe.py` 在 Blender 里给共享模块的 `box/plane` 打补丁（记录后调原函数），`shoot`/`save_as_mainfile` 置空，然后 `runpy.run_path` 跑原脚本——循环、常量、`np.linspace` 全部照常求值，比 AST 猜常量可靠。录制字段：`name / size / loc / finish{bevel,segments,subsurf}`。

探针必须**不改动**被探测的课：`bpy.ops.wm` 每次访问都会重建，给它赋值是无效的（旧代码就是这样，结果探针把厨房课的 `.blend` 和三张渲染图重写了一遍）。现在改成把 `bpy.ops.wm` / `bpy.ops.render` 在 `bpy.ops` 模块里换成影子对象，只吞 `save_*` 与 `render`，其余转发；跑完 `git status` 对这些课是干净的。

坑（都已踩过）：① 脚本读 `sys.argv[-1]` 当输出目录，`run_path` 前必须重写 `sys.argv`；② `D` 步的对象名写 `object` 字段，写 `name` 会静默生成 `slat_00.001`；③ 探针里的 `from toolchain import ...` 需要先 `sys.path.insert(0, engine/)`。

## 覆盖率：三桶 + 可推导

探针退出前把最终场景逐物体量一遍（**评估后**顶点，倒角/细分都算进去），缺口按**形状**而不是名字分类：

| 桶 | 判据 | 处置 |
| --- | --- | --- |
| 已录制 | 走了被打补丁的 `box/plane` | 直接生成步骤 |
| `helper` | 名字以 `_section` / `_sec` 结尾的剖面诊断件 | 永远不进课 |
| `box_shaped` | 8 顶点、6 四边面、顶点都在包围盒角上；或顶点数是 8/24/56/96/152（= 倒角 0–4 段）且六个面的内缩量一致 | `--derive-boxes` 时按几何反推 `size/loc/bevel/segments` 并教学 |
| `procedural` | 其余（bmesh 床垫、Cloth 被子、Curve 缝边、圆柱器皿…） | 真缺口，只能人工补 |

倒角宽度由「面内缩量 = 宽」反解：六个面的估计必须一致（容差 2 mm），否则拒收——**不猜**。

## 实测（2026-12-24）

卧室线各脚本（不含 `--derive-boxes`）：

| 脚本 | 步数 | 物体 | 顶点 | 占场景 |
| --- | --- | --- | --- | --- |
| `bed_build.py` | 79 | 29/35 | 1,652/13,879 | 11.9%（去剖面件 13.2%） |
| `bed_duvet_lanes.py` | 27 | 4/5 | 10,018/43,684 | 22.9% |
| `bedroom_scene.py` | 76 | 28/39 | 1,548/25,844 | 6.0% |
| `bedroom_final.py` | 86 | 31/45 | 1,664/39,650 | 4.2% |
| `bed_pillow_lanes.py` | 10 | 4/10 | 292/50,102 | 0.6% |

证据：`media/evidence/bedroom/course-draft-coverage.json`。

**跨线验证（脚本完全不用共享 `box()`）**：`workbench/kitchen/build_scene.py` 的 107 件全是它自己的 `cube()` 造的，探针一件都录不到（0%）。用 `--derive-boxes` 从几何反推：

| 指标 | 读数 |
| --- | --- |
| 派生件数 | 60 / 107 |
| 步数 | 404（43 章，43 教 + 17 复制） |
| bbox 最大误差 | **0.00000 m** |
| 顶点数最大差 | **0**（每件 96/24/56 全部对上） |
| 覆盖 | 24.1% 顶点 |

证据：`media/evidence/course-draft/kitchen.json`、`kitchen-verify.json`。剩下的 47 件是 192–2464 顶点的把手、盆、水龙头、植物，属于 `procedural`。

## 边界（别指望这些）

- **软体**：床垫（bmesh + Subsurf）、枕头（参数化壳）、被子（Cloth 120 帧）不在覆盖内；用户已明确不做 Cloth DSL。
- **材质**：`MATNEW/MATCOLOR` 之外的节点树（噪波、slub、quilt）没有录制，草案不含材质。
- **装配**：`bpy.data.libraries.load` 进来的别课资产（床头柜、台灯）没有 DSL 动词可教；`bedroom_scene` 的 `DeskBase`/`Stem` 会被标成 `box_shaped` 但**不该**重教，正确做法是引用那门课。
- **步数不是越少越好**：`S`/`G` 单轴是原生操作的样子，压成一条 `S XYZ` 会牺牲教学保真度，所以没做。