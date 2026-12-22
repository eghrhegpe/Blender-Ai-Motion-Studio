# 办公桌：真实尺寸直建 + 柜口派生抽屉

正式 [57 步课程](../desk.json) 已采用本路线；原 64 步版保存在 [legacy_64/desk.json](legacy_64/desk.json) 作为 A/B 基准。本路线（`direct_route.py`）与 [床头柜直建版](../../nightstand/variants/DIRECT.md) 共用一份实现 [courses/_furniture_route.py](../../_furniture_route.py)，从熟练建模顺序出发，验证三件事：

- **A 真实尺寸直建**：桌面、柜体、抽屉在编辑模式按最终尺寸缩放，去掉两倍尺寸起稿、`APPLY` 和 `S 0.5`。
- **B 整体优先 + 关联复制**：先做桌面，再做柜体、桌腿/挡板、抽屉；三只抽屉与两条左腿分别使用 `Alt+D` 关联复制。
- **C 柜口派生抽屉**：`FurnitureSpec` 由柜宽/柜深、板厚、安装间隙和抽屉数量推导抽屉宽、深、高与位置；教学标题、射线契约和后桌腿 Y 坐标也随参数生成。

## 实测对比（Blender 5.2.5 LTS，真实导出）

| 指标 | 原版 | 直建版 |
| --- | ---: | ---: |
| 章节 | 9 | 6 |
| 步骤 | 64 | 57（含 2 个 `CLEAR` 检查步骤；去掉则 55） |
| 编译后按键提示 token | 201 | 181（-10.0%） |
| 暂停点 | 327 | 301 |
| `APPLY` | 3 | 0 |
| `S 0.5` 缩回 | 2 | 0 |
| 物体 | 8 | 8 |
| Mesh datablock | 8 | 5 |
| 抽屉共享 | 3 份 | 1 份（三抽联动） |
| 桌腿共享 | 2 份 | 1 份（两腿联动） |

> 原版实际有 2 处 `S 0.5` 缩回（柜体、抽屉各一处），直建版不含任何 `S 0.5` 或 `APPLY`。`CLEAR` 是教学检查步骤，删掉会变成 55 步，不是 54 步；编译后的按键提示 token 仍减少 10%，比只看 DSL 步数更接近操作成本，但不等同于人工计时。

## 参数化补齐（本轮）

- 抽屉高度由 `(柜高 - 2×板厚 - (层数-1)×层间隙 - 2×底间隙) / 层数` 推导；办公桌默认仍为 21 cm。
- 抽屉命名按层数生成，不再强制等于 3；办公桌仍输出 `下层/中层/上层抽屉`，床头柜输出 `下层/上层抽屉`。
- 后桌腿与后挡板 Y 坐标由 `桌深/2 - 边距` 推导，默认边距 8 cm，得到 30 cm。
- 柜体射线起点与命中距离由柜深和板厚计算，不再写死 `[0.81, 0.84]`。
- 抽屉底板与两侧壁也生成随 `drawer_wall`、`drawer_w`、`drawer_h` 变化的射线断言；此前直建版只校验外盒尺寸，无法像原版那样拒绝错误的内插/挤出。旋转复用变体因对象已旋转，会移除这组轴对齐射线并由原生厚度 oracle 校验。
- 标题、结果说明中的厘米数和层数全部从参数生成。
- `FurnitureSpec.validate()` 在生成前拒绝：柜体超出顶面、抽屉宽/深/高非正、拉手内插过大、倒角过大、抽屉完全拉脱、挡板/腿部尺寸不合法等情况。

## 真实 Blender 证据

`tests/test_desk_direct.py` 会导出原版和直建版、运行 `engine/check.py`，并验证：

- 原版与直建版最终 8 个物体的世界顶点在 `2e-5 m` 内逐点一致（含桌面和拉手倒角拓扑）。
- 直建版 8 个物体只使用 5 个 Mesh datablock：三只抽屉共享一份、两条左腿共享另一份，柜体/挡板/桌面各自独立。
- 编辑一只抽屉网格宽度 5%：三抽同步变为 `0.342 m`；编辑一条桌腿网格宽度 5%：两腿同步变为 `0.057 m`。
- 物体模式单独移动顶层抽屉或左后腿只影响该物体；保存并重新打开 `.blend` 后共享关系仍在。
- 独立生成的 `native_replay.py` 在干净进程中回放，签名与导出结果一致。
- 结构参数实验：`cabinet_w=0.50 m` 时派生出 `drawer_w=0.42 m`，真实 Blender 导出的抽屉 X 尺寸为 `0.4200 m`，并仍通过 8 物体/5 网格检查。

`tests/test_furniture_route.py` 纯 Python 覆盖参数推导、动态标题、射线与 8 类非法几何。

## 复现

```sh
# 一条命令跑通：原版/直建版导出、几何比对、共享网格、保存重开、原生回放、柜宽派生
python tests/test_desk_direct.py --blender /home/user/bin/blender

# 参数化与非法几何单测
python -m unittest tests.test_furniture_route

# 单独生成候选课程并检查（默认尺寸）
mkdir -p /tmp/desk-direct
python courses/desk/variants/direct_route.py /tmp/desk-direct/desk.json
(cd /tmp/desk-direct && /home/user/bin/blender -b -t 2 --factory-startup --python-exit-code 1 \
  --python /home/user/motion-studio-provenance/engine/export.py -- desk.json)
python engine/check.py /tmp/desk-direct/desk.json

# 改动柜宽，观察抽屉派生
python courses/desk/variants/direct_route.py --cabinet-width 0.50 /tmp/desk-wide/desk.json
```

## 正式替换记录（course-desk-V3）

正式 `courses/desk/desk.json` 已切换为 57 步直建版，旧 64 步版保存为 `variants/legacy_64/desk.json` 作为 A/B 基准，验证结果：

- `studio.py check desk` 通过；`test_desk_layout.py` 的 5 类几何负控（含更新后的章节索引）全部被声明契约拒绝；`test_desk_direct.py`、`test_desk_linked.py`、`test_desk_rotated.py` 通过。
- 派生文档由 `python tools/semantics_ledger.py --write` 和 `python scripts/command_quickref.py --write` 重新生成，相关文档测试通过。
- `linked_route.py` 已改为指向 `legacy_64`，保留历史 A/B；正式直建课本身已使用两组 `Alt+D` 关联复制。
- 已发布 `course-desk-V3`：`course-release.yml` 在 GitHub 托管 runner 上重新构建并登记 `releases.index.json`（回执 `course_sha256` 与本地一致），Pages 随后切到 V3。课程页与在线跟练均为 **57 步 / 6 章**，`site-manifest.json` 的 `mirror.desk` 为 `ready / V3`、`published.desk` 为 `current / 57 步`；V2 保留为历史版本。

## 已核验与尚未验证

- 已核验：正式课程 `courses/desk/desk.json`、`course-desk-V3` Release 回执、Pages 课程页与在线跟练数据一致；`tests/test_desk_layout.py` 的 5 类几何负控、`test_desk_direct.py` 的 8 物体 `2e-5 m` 几何对照与共享网格/重放、`test_desk_linked.py` 的历史 A/B、`test_desk_rotated.py` 的旋转对照均通过；`run_tests.py --fast` 807 项通过。
- 未验证：手动 GUI 跟练的真实鼠标/按键耗时与 `Shift+R` 重复上次操作；后台 Blender 的 `screen.repeat_last` 因无窗口上下文无法 poll，当前 DSL 也没有 repeat-last 命令，未将其写入课程。
- 实验 C 已覆盖办公桌与床头柜（2/3 抽及改柜高），但尚未接入书架或其他家具类型。
- 教学效果仍需人工评价；本路线只证明几何、共享网格、独立位置、原生回放与发布链一致性。

柜壳复用及为何保留直建为推荐路线见 [旋转复用与实体化顺序实验](ROTATED-REUSE.md)。
