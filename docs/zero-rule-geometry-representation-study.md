# 零规则第十二轮：几何表示研究（坐标不变性 / 薄壳表面采样 / 曲面分区 / 多证据）

本轮继续保持**独立研究原型**：`zero_rule_shadow.py`、`engine/zero_rule_l2.py` 未导入新模块、未修改正式判定；所有输出 `mode=shadow, blocking=false`，零训练、无课程专属规则。新增 `engine/zero_rule_geometry_evidence.py` 与 `scripts/zero_rule_geometry_representation_study.py`。

## 实验 A：任意旋转后的坐标不变性

方法：对面积加权三角面法线聚类，取正交三轴，并用 `up_hint` 消解上方向符号；法线不足时退回 PCA，同时记录对称轴歧义、正交误差与主轴特征值比。

| 用例 | 帧方法 | 角色结果 | 关系结果 | 与基线一致 | 耗时(ms) |
|---|---|---|---|:--:|---:|
| table_yaw17 | face_normal_clusters | bearing_surface=1, connector_brace=1, support_column=2 | bearing_surface + support_column :: supports:2, connector_brace + support_column :: braces:2 | ✅ | 2354.81 |
| table_yaw30 | face_normal_clusters | bearing_surface=1, connector_brace=1, support_column=2 | bearing_surface + support_column :: supports:2, connector_brace + support_column :: braces:2 | ✅ | 2319.99 |
| table_yaw47 | face_normal_clusters | bearing_surface=1, connector_brace=1, support_column=2 | bearing_surface + support_column :: supports:2, connector_brace + support_column :: braces:2 | ✅ | 2384.69 |
| table_3d_rx35_ry20_rz47 | face_normal_clusters | bearing_surface=1, connector_brace=1, support_column=2 | bearing_surface + support_column :: supports:2, connector_brace + support_column :: braces:2 | ✅ | 2374.78 |
| bracket_yaw30 | face_normal_clusters | bearing_surface=1, mounted_column=1, reinforcement=1 | bearing_surface + mounted_column :: mounted_on:1, bearing_surface + reinforcement :: reinforces:1, mounted_column + reinforcement :: reinforces:1 | ✅ | 2820.1 |
| lamp_yaw30 | face_normal_clusters | bearing_surface=1, mounted_column=1, mounted_mass=1 | bearing_surface + mounted_column :: mounted_on:1, mounted_column + mounted_mass :: mounted_on:1 | ✅ | 1456.87 |

- 坐标不变性：**6/6**。
- 17°、30°、47° 平面旋转以及三维旋转（rx35/ry20/rz47）均恢复与基线一致的焊接桌角色关系；支架与灯在 30° yaw 下也保持基线签名。
- 边界：上方向符号并非总能从纯几何唯一确定，原型显式依赖 `up_hint`（默认世界向上）并记录歧义；不能把该结果表述为“无任何外部约定下任意旋转必然可识别”。

## 实验 B：薄壁/薄壳表面采样

| 样本 | 内部采样单元 | 表面+内部采样单元 | 恢复角色 | 三角见证 | 通过 |
|---|---:|---:|---|:--:|:--:|
| 薄板（厚 0.03m） | —（无网格） | 400 | bearing_surface=1 | True | ✅ |
| `cable-tray`（截面约 11mm） | —（无网格） | 64 | bearing_surface=1 | True | ✅ |

- 薄壁恢复：**2/2**。
- 内部中心采样在薄板与 `cable-tray` 上均未产生可用网格（`applicability=no_interior_or_surface_cells_sampled`），并非“测量了 0 个单元”；表面光栅采样依靠三角面点采样命中薄壁，恢复了可用区域和三角面见证，不再出现“没采样到就当作不存在”。
- 边界：薄壁表面采样对分辨率敏感，粗网格可能把薄截面填满为单区域；它证明的是“采样路径可恢复”，不是薄壳全部内部结构角色已经准确。

## 实验 C：曲面结构分区与多证据账本

| 模型 | 第十一轮区域数 | 第十二轮区域数 | 变化 | 第十二轮角色 | unresolved | 证据账本完整 | 见证区域 |
|---|---:|---:|---:|---|---:|:--:|---:|
| cup | 13 | 5 | 61.54% | auxiliary_attachment=1, bearing_surface=1, mounted_column=1, mounted_mass=2 | 0 | 是 | 5/5 |
| goblet | 27 | 14 | 48.15% | body=7, column=1, unresolved=6 | 6 | 是 | 14/14 |

- 曲面分区改善：**2/2**（区域数下降且证据账本/见证完整）。
- 杯：13→5 个区域；高脚杯：27→14 个区域，但仍有 6 个 `unresolved` 区域，且高脚杯主承载面恢复为 `None`。这意味着曲面连续体上的结构身份仍未可靠解决，只是把“强行给角色”改成“保留证据覆盖与无法判定原因”。
- 每个区域输出 `evidence`：方向/方向性（slab/column/fill）、截面变化、空间连续性、支持证据 `supports`、反对证据 `opposes`、覆盖度 `coverage`、未判定原因 `unresolved_reason`。
- 风险：分辨率 12–20 时高脚杯区域数在 4–14 间波动，说明当前区域划分仍对体素分辨率敏感。

## 负向实验

| 用例 | 角色结果 | 通过 | 说明 |
|---|---|:--:|---|
| negative_gusset_like_decoration | auxiliary_attachment=1, bearing_surface=1, connector_brace=1, support_column=2 | ✅ |  |
| negative_tilted_support_columns | bearing_surface=1, body=2, support_column=6 | ✅ | role survives but axis-column decomposition splits tilted legs into fragments (expected 2, got 6) |
| negative_curved_bearing_surface | unresolved=1 | ✅ | curved surface is reported unresolved rather than misclassified as a planar bearing surface |

- 负向实验：**3/3**。
- 与加强筋相似的装饰楔块被标为 `auxiliary_attachment`，没有误判为 `reinforcement` 或第二个承载面。
- 倾斜支撑柱：`support_column` 角色和 `supports` 关系没有完全丢失，但轴对齐列分解把两根斜柱切成 6 段；这是下一阶段需要修复的结构碎片化边界。
- 弯曲承载面：不再被误报为 `bearing_surface`，但被标记为 `unresolved`；也就是说“避免错误结论”通过，“真正识别弯曲承载面”仍未完成。

## 纪律、改动与风险

- 正式检测器导入新模块：shadow=False，l2=False；正式检测器零改动。
- 证据账本完整（所有新管线区域）：True；新管线区域见证完整：True。
- 禁止词命中：[]；`blocking=False`；零训练。
- 未解决风险：上方向符号依赖 `up_hint`；薄壳采样分辨率敏感；曲面区域不稳定性；倾斜支撑被切成多段；真实未见模型误分类率尚未重新统计；未接入正式检测器，集成仍应暂缓。

复现：

```bash
python3 scripts/zero_rule_geometry_representation_study.py \
  --base-root /tmp/zero_round4 --blind-root /tmp/zero_round8 --write
python3 -m unittest tests.test_zero_rule_round12
python3 run_tests.py --fast
```

报告由 `python3 scripts/zero_rule_geometry_representation_study.py --write` 生成。
