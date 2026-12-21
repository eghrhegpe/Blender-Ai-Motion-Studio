# 蘑菇台灯：DEL 开口薄壳复用验证（隔离分支 `course-lamp-del`）

在独立 worktree `/home/user/motion-studio-lamp-del` 中，把通用 `DEL` 用于真实薄壳灯罩：删除圆柱底面封盖后再挤出圆顶并实体化。原 `course-lamp` 工作区与课程文件未改动。

## 复现

```bash
cd /home/user/motion-studio-lamp-del
/opt/python3.12/bin/python studio.py preview lamp-del --blender /home/user/blender-5.2.5-linux-x64/blender
/opt/python3.12/bin/python studio.py preview lamp --blender /home/user/blender-5.2.5-linux-x64/blender
/home/user/blender-5.2.5-linux-x64/blender -b --factory-startup \
  --python /home/user/motion-studio-tshirt-b/courses/tshirt-b/tools/audit_blend.py -- \
  build/lamp-del/preview/output/lamp-del/model.blend /tmp/lamp_del_audit.json lamp-del
```

`lamp-del` 44 步 195 暂停点，preview `geometry OK`；基线 `lamp` 42 步 191 暂停点。

## 结果（灯罩对象，修改器求值后）

| 指标 | 封闭基线 `lamp` | `DEL` 开口 `lamp-del` |
| --- | --- | --- |
| 步数 / 暂停点 | 42 / 191 | 44 / 195（+2 步：`FACE normal -Z near [0.7,0,-1]` → `DEL`） |
| 实体化前边界环 | 0（闭合） | 1（底口 64 边，z=1.40） |
| 最终连通分量 | **2**（外/内壳互不相连） | **1**（连续薄壳） |
| 边界环 / 非流形 | 0 / 0 | 0 / 0 |
| Euler 示性数 | 4 | 2 |
| 体积 (m³) | 0.1513 | 0.1027（去掉封闭内腔的多余体积） |
| 自相交（非相邻） | 0 | 0 |
| 壁厚中位数 | — | 24.75 mm（名义 25 mm） |
| 包围盒尺寸 | 1.7636 × 1.7636 × 0.7177 | 1.7877 × 1.7877 × 0.7196 |

底部视角证据：[closed](evidence/lamp-underside-closed.png)（封死平盘） vs [open](evidence/lamp-del-underside-open.png)（可见内壁与真实口沿壁厚）。

## 这次验证暴露并修复的通用缺口

1. **`FACE` 的 `near` 原来只用于挑面，可见性/点击目标仍取面中心。** 灯罩底面中心 `[0,0,1.40]` 被黄铜立柱（半径 0.075、顶到 z=1.47）遮住，即使鼠标点在底面外侧，检查器仍报 `Hidden target in step 21`。修复：`engine/mesh_ops.py` 在提供 `near` 时把点击目标投影到所选面平面（实际鼠标落点），并在 `test_edits.py` 增加 `FACE near [0.5,0.5,1]` 目标为 `[0.5,0.5,1]` 的回归；修复已合入 `course-tshirt-contract`（2e8c3eb）。
2. **`DEL` 本身可直接复用。** 删除底面后，实体化会自动补口沿，得到单一连续薄壳；无需任何灯罩专用命令。删除后轮廓略变（1.7636→1.7877），因为开口边界在细分/实体化时不再受封底约束，需更新尺寸断言。
3. 灯罩与立柱/扩散片仍有跨对象穿插（audit 的 `cross_object_overlaps`），属装配关系，不是灯罩自身非流形/自相交问题；本轮未改灯具造型。