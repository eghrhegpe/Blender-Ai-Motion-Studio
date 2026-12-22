# 复用柜体的空腔：从柜体到抽屉

这不是替换已经发布的 [正式课](../nightstand.json)，而是可实际导出、独立原生回放的两条路线。两条都使用原有命令：柜体做好后用 **Shift+D** 独立复制到柜前（Y −0.6 m），全局 **R X −90°** 使开口朝上，分别沿 X/Y/Z 缩放到 36×34×21 cm。应用缩放后仍保留物体旋转，制作世界正面拉手时选择朝向实际柜前的外壁，不能误拿局部 −Y 当作世界 −Y。最后只需调整高度、推入柜腔，再用 Alt+D 关联复制第二抽并单独拉出。

## 两条真实路线怎么选

| 指标 | 原课 | 直接复用 | 精确校正 |
| --- | ---: | ---: | ---: |
| 课程命令步骤 | 48 | 42 | 47 |
| 跟练暂停点 | 225 | 203 | 245 |
| 抽屉外盒（cm） | 36×34×21 | 同左 | 同左 |
| 左右壁厚（mm） | 20 | 24.545 | 20 |
| 前后壁厚（mm） | 20 | 20.4 | 20 |
| 底板厚度（mm） | 20 | 15.75 | 20 |
| 拉手宽、高、凸出（cm） | 20、5、4.5 | 同左 | 同左 |
| 两只抽屉网格数据块 | 2 | 1 | 1 |

直接路线适合以外形、装配、形体复用为目标的练习。**若工程要求等厚20mm，不能直接接受非等比缩放的结果。** 精确路线在抽屉空腔上额外选择上下内圈8点，沿X/Y校正内宽深，再单独选择内底4点抬高4.25mm；原有外壳不动。实测省1条命令但暂停点多20个，不应为追求命令数将它宣传为更快的标准路线。正式课仍适合练习内插与挖腔。

真实 Blender 4.3.2 验证：原课和两种变体的柜体、顶板世界几何相同，抽屉均为36V/68E/34F、闭合有向单连通、正体积；左右缝、层间缝均10mm，上下各5mm，下抽背后30mm，上抽拉出140mm。既有行程测试检查141个离散位置，并用射线核查九个内底位置和四壁、拉手尺寸。精确路线与原课四件物体的世界顶点和有向面循环签名（10µm坐标量化）相同；两条变体各自与冻结原生回放逐步签名一致。三类故障（错误开口、抽屉穿柜、底板异常变薄）均被对应检测拒绝。

## 正式替换演练（临时 worktree，未落地）

把 `courses/nightstand/nightstand.json` 换成 42 步直接复用版，旧 48 步版存到 `variants/legacy_48/nightstand.json` 后：

- `studio.py check nightstand` 通过；`test_nightstand_direct.py`、`test_nightstand_linked.py`、`test_nightstand_rotated.py` 通过。`test_nightstand_rotated.py` 增加正式源与 `rotated_route(legacy, exact=False)` 的一致性断言后仍通过；141 个行程位置与 3 类负控保持通过。
- 同一 worktree 执行 `python tools/semantics_ledger.py --write`、`python scripts/command_quickref.py --write` 后，相关派生文档测试通过。
- 仍未落地：`course-nightstand-V2` 的 `course_sha256`、线上 48 步成片和离线包都对应旧源；只替换 JSON 会让课程页与跟练视频不一致，必须走新的 `course-nightstand-V3` 发布流程。教学上，正式入门课仍以 48 步原版练习内插/挖腔更合适，42 步版更适合作为进阶复用练习。

## 复现

在仓库根目录、已安装运行依赖和 Blender 的环境执行：

```sh
python tests/test_nightstand_rotated.py --blender blender --evidence /tmp/nightstand-rotation-proof
mkdir /tmp/nightstand-direct /tmp/nightstand-exact
python courses/nightstand/variants/rotated_route.py /tmp/nightstand-direct/nightstand.json
python courses/nightstand/variants/rotated_route.py /tmp/nightstand-exact/nightstand.json --exact
python engine/native_replay.py /tmp/nightstand-direct/nightstand.json --out /tmp/nightstand-direct/replay.py
blender -b --factory-startup --python-exit-code 1 --python /tmp/nightstand-direct/replay.py -- --output /tmp/nightstand-direct/native
```

输出路径必须是未占用的路径；证据目录保留三组 .blend 和几何 JSON。正式课程 JSON 不被修改，不重做视频或覆盖 release。步骤、暂停点不是人工操作耗时；未验证真实 GUI 跟练手势与跨 Blender 版本，行程测试非物理滑轨/承重认证，也不声称连续碰撞或完整自相交证明。

## 另一条更通用的思路：先做开口壳，再实体化

若从头设计柜体和抽屉，先生成五面外壳，柜体用原生 Solidify（向内 Offset=-1、Even Thickness 开启、厚30mm），独立复制外壳、旋转缩放、应用旋转和缩放后，将副本修改器厚度改20mm。此时厚度不再被非等比缩放扭曲，参数仍独立可编辑。脚本只验证开口壳，不改课程 DSL。

```sh
blender -b -t 2 --factory-startup --python-exit-code 1 --python courses/nightstand/variants/solidify_reuse.py
# 可选追加：-- --save /tmp/new-shell-proof.blend
```

实测两种正确壳体求值后均16V/28E/14F、零非流形边，外形、内壁坐标平面、体积均通过解析对照。办公桌迁移时发现旧原型未显式限制旋转轴，后台执行会将抽屉开口朝下；已按原生导出器显式限制 X 轴，修正内底坐标，并增加从开口射线验证柜腔37cm、抽屉腔19cm，反向开口负控被拒绝。42/47步完整替代路线原本使用显式轴约束，不受影响。默认 Even Thickness 关闭的反例仍有正确外尺寸和闭合拓扑，却在内角处厚度错误。不能把当前 SOLID 的默认设置直接当成同等效果。若要做原一体式拉手，先应用 Solidify 会失去副本的动态厚度；独立拉手则改变设计意图。因此该路线暂作可编辑壳体实验，不算成完整教程，不为它新增 DSL。
