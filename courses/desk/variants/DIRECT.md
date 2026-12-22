# 办公桌：真实尺寸直建 + 柜口派生抽屉

正式 [64 步课程](../desk.json) 保持不变。此变体（`direct_route.py`）从熟练建模顺序出发，验证三件事：

- **A 真实尺寸直建**：桌面、柜体、抽屉在编辑模式按最终尺寸缩放，去掉两倍尺寸起稿、`APPLY` 和 `S 0.5`。
- **B 整体优先 + 关联复制**：先做桌面，再做柜体、桌腿/挡板、抽屉；三只抽屉与两条左腿分别使用 `Alt+D` 关联复制。
- **C 柜口派生抽屉**：`DeskSpec` 由柜宽/柜深、板厚、安装间隙和抽屉数量推导抽屉宽深与位置；改一个柜宽参数，抽屉尺寸自动跟随。

## 实测对比（Blender 5.2.5 LTS，真实导出）

| 指标 | 原版 | 直建版 |
| --- | --- | --- |
| 章节 | 9 | 6 |
| 步骤 | 64 | 57（含 2 个 `CLEAR` 检查步骤；去掉则 55） |
| 暂停点 | 327 | 301 |
| `APPLY` | 3 | 0 |
| `S 0.5` 缩回 | 2 | 0 |
| 物体 | 8 | 8 |
| Mesh datablock | 8 | 5 |
| 抽屉共享 | 3 份 | 1 份（三抽联动） |
| 桌腿共享 | 2 份 | 1 份（两腿联动） |

> 原版实际有 2 处 `S 0.5` 缩回（柜体、抽屉各一处），桌面和拉手倒角均在已应用缩放下完成；直建版不含任何 `S 0.5` 或 `APPLY`。`CLEAR` 是教学检查步骤，删掉会变成 55 步，不是 54 步；这是对理论推演的一次小幅修正。

## 真实 Blender 证据

`tests/test_desk_direct.py` 会导出原版和直建版、运行 `engine/check.py`，并验证：

- 原版与直建版最终 8 个物体的世界顶点在 `2e-5 m` 内逐点一致（含桌面和拉手倒角拓扑）。
- 直建版 8 个物体只使用 5 个 Mesh datablock：三只抽屉共享一份、两条左腿共享另一份，柜体/挡板/桌面各自独立。
- 编辑一只抽屉网格宽度 5%：三抽同步变为 `0.342 m`；编辑一条桌腿网格宽度 5%：两腿同步变为 `0.057 m`。
- 物体模式单独移动顶层抽屉或左后腿只影响该物体；保存并重新打开 `.blend` 后共享关系仍在。
- 独立生成的 `native_replay.py` 在干净进程中回放，签名与导出结果一致。
- 结构参数实验：`cabinet_w=0.50 m` 时派生出 `drawer_w=0.42 m`，真实 Blender 导出的抽屉 X 尺寸为 `0.4200 m`，并仍通过 8 物体/5 网格检查。

## 复现

```sh
# 一条命令跑通：原版/直建版导出、几何比对、共享网格、保存重开、原生回放、柜宽派生
python tests/test_desk_direct.py --blender /home/user/bin/blender

# 单独生成候选课程并检查（默认尺寸）
mkdir -p /tmp/desk-direct
python courses/desk/variants/direct_route.py /tmp/desk-direct/desk.json
(cd /tmp/desk-direct && /home/user/bin/blender -b -t 2 --factory-startup --python-exit-code 1 \
  --python /home/user/motion-studio-provenance/engine/export.py -- desk.json)
python engine/check.py /tmp/desk-direct/desk.json

# 改动柜宽，观察抽屉派生
python courses/desk/variants/direct_route.py --cabinet-width 0.50 /tmp/desk-wide/desk.json
```

## 尚未验证

- 手动 GUI 跟练的真实鼠标/按键成本及 `Shift+R` 重复上次操作的效果；当前 DSL 没有 repeat-last 命令，未将其写入课程。
- 实验 C 只验证了办公桌宽度参数派生；尚未把生成器扩展到床头柜/书架等不同抽屉数量的命名与装配合同。
- 教学效果仍需人工评价；本变体只证明几何、共享网格、独立位置和原生回放等价。
- 正式 `desk.json` 及其发布产物未改动；是否替换正式课程需要结合教学评价另行决定。
柜壳复用及为何保留直建为推荐路线见 [旋转复用与实体化顺序实验](ROTATED-REUSE.md)。
