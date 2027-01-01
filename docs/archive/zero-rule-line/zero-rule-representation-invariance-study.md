# 零规则第十四轮：表示不变性研究（旋转 / 平移 / 重三角化 / 细分 / 分辨率 / 表面采样）

本轮仍是独立研究原型：`engine/zero_rule_representation_invariance.py` 仅由研究脚本与单测导入，`zero_rule_shadow.py` 与 `engine/zero_rule_l2.py` 零改动、未导入新模块。零训练、无课程专属规则、无对象名称/材质/训练数据捷径，全部输出 `mode=shadow, blocking=false`。

核心结论先行：

- 共 10 个模型、60 次表示扰动比较，跨全部扰动的平均 S 为 **0.9199**。
- 非轴对称任意旋转下，旧平面轴顺序估计平均 S=0.86；改用面积加权三角面质心平面 PCA + 偏度定向的规范坐标架后平均 S=**1.0**（2/10 个模型改善）。
- 旋转/平移后角色签名保持的模型分别为 10/10、10/10；几何本征对称导致规范平面轴 tie 的模型 2/10，定向偏弱/符号弱约束的模型 3/10。
- 表面采样与分辨率改变仍是最弱环节；规范坐标架只修复“同一几何表示被刚体旋转/平移后坐标系漂移”的问题，不消除体素采样相位与分辨率敏感性。

## 一、扰动矩阵（按模型）

S 定义沿用第十三轮：ID-free 同角色空间匹配区域数占两次运行总区域数的比例；角色签名 = 角色计数多重集；组件签名 = 组件类型计数。

| 模型 | 组别 | 旋转 | 平移 | 重三角化 | 细分 | 分辨率16→18 | 仅表面采样 | 旋转旧框架 S |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| welded_table | structured_fixtures | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| tilted_support | structured_fixtures | 1.0 | 1.0 | 1.0 | 1.0 | 0.4286 | 0.9091 | 0.6 |
| bracket_rib | structured_fixtures | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 | 0.6667 | 1.0 |
| segmented_beam | structured_fixtures | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.8 | 1.0 |
| adjacent_decoration | structured_fixtures | 1.0 | 1.0 | 1.0 | 1.0 | 0.8 | 0.9231 | 0.0 |
| cup | known_courses | 1.0 | 1.0 | 0.6154 | 1.0 | 0.7273 | 1.0 | 1.0 |
| goblet | known_courses | 1.0 | 1.0 | 0.8889 | 1.0 | 0.08 | 1.0 | 1.0 |
| cable-tray | unseen_models | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| dual-axis-lamp | unseen_models | 1.0 | 1.0 | 0.75 | 0.75 | 0.8571 | 1.0 | 1.0 |
| folding-stand | unseen_models | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |

### 扰动汇总

| 扰动 | 平均 S | 角色签名不变模型数 | 组件签名不变模型数 | 角色变更合计 |
|---|---:|---:|---:|---:|
| rotation | 1.0 | 10/10 | 10/10 | 0 |
| translation | 1.0 | 10/10 | 10/10 | 0 |
| retriangulation | 0.9254 | 8/10 | 9/10 | 2 |
| subdivision | 0.975 | 10/10 | 10/10 | 0 |
| resolution_shift | 0.6893 | 4/10 | 5/10 | 14 |
| surface_only | 0.9299 | 6/10 | 7/10 | 0 |

### 分组汇总（已知课程与未见模型分开）

| 组别 | 模型数 | 平均 S | 旋转 S | 平移 S | 重三角化 S | 细分 S | 分辨率 S | 仅表面 S | 角色签名不变率 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| structured_fixtures | 5 | 0.9176 | 1.0 | 1.0 | 1.0 | 1.0 | 0.6457 | 0.8598 | 0.7667 |
| known_courses | 2 | 0.8593 | 1.0 | 1.0 | 0.7521 | 1.0 | 0.4036 | 1.0 | 0.6667 |
| unseen_models | 3 | 0.9643 | 1.0 | 1.0 | 0.9167 | 0.9167 | 0.9524 | 1.0 | 0.9444 |

## 二、规范坐标架与歧义记录

| 模型 | 基线角色签名 | 平面轴特征比 | 轴余量 | 定向偏度 | 特征 tie | 符号定向弱 |
|---|---|---:|---:|---:|:--:|:--:|
| welded_table | {'bearing_surface': 1, 'connector_brace': 1, 'support_column': 2} | 1.0108 | 0.0107 | 0.32655 | True | False |
| tilted_support | {'bearing_surface': 1, 'support_column': 2, 'unresolved': 2} | 1.0951 | 0.0868 | 0.00137 | False | True |
| bracket_rib | {'column': 1, 'unresolved': 1} | 1.3013 | 0.2315 | 0.0201 | False | False |
| segmented_beam | {'bearing_surface': 1, 'connector_brace': 1, 'support_column': 2} | 1.4953 | 0.3312 | 0.00021 | False | True |
| adjacent_decoration | {'body': 2, 'column': 2, 'unresolved': 2} | 1.0232 | 0.0227 | 0.1159 | False | False |
| cup | {'auxiliary_attachment': 1, 'bearing_surface': 1, 'mounted_column': 1, 'mounted_mass': 2} | 1.4866 | 0.3273 | -0.19716 | False | False |
| goblet | {'body': 8, 'unresolved': 5} | 1.0003 | 0.0003 | -0.02949 | True | False |
| cable-tray | {'bearing_surface': 1} | 49.7236 | 0.9799 | -0.0 | False | True |
| dual-axis-lamp | {'bearing_surface': 1, 'mounted_column': 2, 'mounted_mass': 1} | 1.9878 | 0.4969 | 0.16035 | False | False |
| folding-stand | {'bearing_surface': 1, 'body': 1} | 3.825 | 0.7386 | -2.32633 | False | False |

- 规范架只负责让同一几何体在刚体变换下落入同一局部坐标系；它没有修改分类规则、没有新增角色，也没有把 unresolved 改成确定角色。
- `in_plane_eigen_tie` / `orientation_sign_weak` 是显式歧义记录：对近圆形或镜像对称物体，平面主轴或符号本身不可由几何唯一决定，不能把这种情形包装成“系统已恢复物体坐标系”。
- `up_hint` 依赖仍然存在；本轮旋转扰动的 `up_hint` 由已知旋转矩阵同步旋转，不代表完全自主恢复上方向。

## 三、边界与未解决风险

- 表面采样仍会改变体素语义：实心体用仅表面采样时，表壳与内部体积差异会改变区域数/角色；这是表示差异，不能用后处理强行拉平。
- 分辨率偏移（16→18）的平均 S 见上表；规范坐标架不解决体素网格相位和离散化阈值边界。
- 重三角化/细分会改变三角面见证编号与采样落点，即使角色未变，见证覆盖率也可能下降；本轮只报告 ID-free S 与见证统计，不声称三角面级见证跨重三角化完全一致。
- 未见模型误分类率与远端 CI 仍未独立核验；所有结论仅在上述 10 个模型与 6 类扰动上成立。
- 正式检测器未接入；`zero_rule_l2.py`、`zero_rule_shadow.py` 无改动。

## 四、复现

```bash
python3 scripts/zero_rule_representation_invariance_study.py --write
python3 -m unittest tests.test_zero_rule_round14
python3 run_tests.py --fast
```

报告由 `python3 scripts/zero_rule_representation_invariance_study.py --write` 生成。
