# 床头柜：与办公桌共用一份直建生成器

正式 [48 步床头柜](../../nightstand/nightstand.json) 保持不变。`direct_route.py` 不复制办公桌的代码，而是复用 [courses/_furniture_route.py](../../../_furniture_route.py) 的同一套柜体、顶板、抽屉与装配生成逻辑，仅传入床头柜参数：顶板 48×44×4 cm、柜体 44×40×50 cm、2 抽、无桌腿/后挡板。

## 实测对比（Blender 5.2.5 LTS，真实导出）

| 指标 | 原版 | 直建版 |
| --- | ---: | ---: |
| 章节 | 7 | 4 |
| 步骤 | 48 | 40（含 2 个 `CLEAR` 检查步骤） |
| 编译后按键提示 token | 140 | 116（-17.1%） |
| 暂停点 | 225 | 192 |
| `APPLY` | 3 | 0 |
| `S 0.5` 缩回 | 2 | 0 |
| 物体 | 4 | 4 |
| Mesh datablock | 4 | 3（双抽共享 1 份） |

## 共用生成器如何派生

| 参数 | 办公桌 | 床头柜 | 推导结果 |
| --- | ---: | ---: | --- |
| 柜宽 / 柜深 / 柜高 | 44 / 68 / 72 cm | 44 / 40 / 50 cm | 柜体外尺寸 |
| 墙板厚 | 3 cm | 3 cm | 柜内宽 38 cm，背板厚 3 cm |
| 抽屉侧间隙 | 1 cm×2 | 1 cm×2 | 抽屉宽 36 cm |
| 前 / 后间隙 | 1 / 4 cm | 0 / 3 cm | 抽屉体深 60 / 34 cm |
| 抽屉层数 | 3 | 2 | 抽屉高自动 = 21 cm，层距 = 22 cm |
| 顶层拉出 | 28 cm | 14 cm | 位置独立，网格仍共享 |

## 真实 Blender 证据

`tests/test_nightstand_direct.py` 验证：

- 正式床头柜与直建版最终 4 个物体世界顶点在 `2e-5 m` 内逐点一致（含顶板与拉手倒角拓扑）。
- 4 个物体只使用 3 个 Mesh datablock：两只抽屉共享一份，柜体与顶板各自独立。
- 编辑一只抽屉网格宽度 5%：两只抽屉同步变为 `0.3249 m`，柜体/顶板不变；只移动上层抽屉 3 cm 时其它物体不变。
- 保存并重开后共享关系仍在；独立 `native_replay.py` 签名与导出结果一致。
- 同一生成器传入 `cabinet_h=0.72, drawer_count=3` 得到三抽高柜：5 个物体、4 章、`.36 m` 派生抽屉宽，真实导出与 `engine/check.py` 通过，证明抽屉命名与办公桌的三抽合同已解耦。

## 复现

```sh
python tests/test_nightstand_direct.py --blender /home/user/bin/blender

mkdir -p /tmp/nightstand-direct
python courses/nightstand/variants/direct_route.py /tmp/nightstand-direct/nightstand.json
(cd /tmp/nightstand-direct && /home/user/bin/blender -b -t 2 --factory-startup --python-exit-code 1 \
  --python /home/user/motion-studio-provenance/engine/export.py -- nightstand.json)
python engine/check.py /tmp/nightstand-direct/nightstand.json

# 三抽高床头柜变体（同一生成器）
python courses/nightstand/variants/direct_route.py --cabinet-height 0.72 --drawer-count 3 \
  /tmp/nightstand-tall/nightstand.json
```

## 尚未验证

- 手动 GUI 跟练耗时与真实操作手感未测；按键提示 token 只是编译器展开的提示数量，不是计时。
- 三抽高床头柜已通过几何/绑定/原生回放检查，但没有对应的正式课程名称、成片或人工教学评价。
- 正式 `nightstand.json` 与发布产物未改动；是否替换仍需人工教学评价。