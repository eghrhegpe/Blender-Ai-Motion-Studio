# 书架：关联侧板 + 可调层数与间距阵列

现有 [array_route.py](array_route.py) 已把三次层板换成恒定偏移 `ARRAY`；本变体再补两项原生复用：

- 右侧板改为 `Alt+D` 关联复制（`D X 0.78`, `linked: true`），左右侧板共享同一份 Mesh datablock，位置独立。
- 把阵列数量与局部 Z 间距作为参数：`layers` 2–128、`pitch > 0`，并拒绝超出 1.2 m 侧板高度的组合。

实现见 [linked_route.py](linked_route.py)。正式 `shelf.json` 未改动。

## 实测（Blender 5.2.5 LTS）

`tests/test_shelf_linked_array.py` 用 4 层 / 0.32 m 间距变体真实导出并验证：

| 指标 | 原版 | 4 层关联变体 |
| --- | ---: | ---: |
| 步骤 | 31 | 30 |
| 暂停点 | 159 | 152 |
| 物体 | 6 | 4（源层板 + 2 侧板 + 背板） |
| Mesh datablock | 6 | 3（两侧板共享 1 份） |
| 层板阵列 | 3 个独立物体 | 1 个物体、4 层（ARRAY） |

- 源层板厚度 20 mm、边缘倒角不变；4 层中心高 `.11 / .43 / .75 / 1.07 m`，`engine/check.py` 的 `modifiers=["ARRAY"]`、`components=4`、`euler=8` 契约通过。
- 编辑左侧板网格宽度 95%：左右两侧板同步缩小，背板/层板不变；物体模式移动右侧板 3 cm 时仅右侧板移动。
- 在保存的 `.blend` 原生修改器上把数量改 5、间距改 0.26 m：求值后 5 层中心变为 `.11 / .37 / .63 / .89 / 1.15 m`，无需重做几何。
- 独立 `native_replay.py` 的签名与导出结果一致；保存的 `.blend` 重开后共享 Mesh 与 `ARRAY` 修改器仍在。

## 复现

```sh
python tests/test_shelf_linked_array.py --blender /home/user/bin/blender

mkdir -p /tmp/shelf-linked
python courses/shelf/variants/linked_route.py /tmp/shelf-linked/shelf.json --layers 4 --pitch 0.32
(cd /tmp/shelf-linked && /home/user/bin/blender -b -t 2 --factory-startup --python-exit-code 1 \
  --python /home/user/motion-studio-provenance/engine/export.py -- shelf.json)
python engine/check.py /tmp/shelf-linked/shelf.json
```

## 尚未验证

- 只验证了 4 层 / 0.32 m 静态导出与原生修改器调参；未验证 128 层上限的预览、成片或性能。
- 真实 GUI 按键耗时、手动跟练与正式发布产物未更改。
- 层数/间距变化不会自动重算背板或层板厚度；超出侧板高度会在生成时拒绝，但设计变更仍需人工确认。