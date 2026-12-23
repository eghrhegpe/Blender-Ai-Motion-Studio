人体素体 GT 探针工作台（2026-12-22，分支 feat/body-gt-probe）

结论、数据表与风险见 docs/BODY-GT-PROBE.md；本文件只给复跑顺序。

脚本
  probe_anny.py    需要研究环境（pip install --user anny==0.6.2 + CPU torch，缓存约 2 GB）。
                   导出 anny-quads / makehuman 中性素体 + 7 个 phenotype/几何变体到 out/。
  run_probe.py     调 tools/body_metrics.py，对 8 个候选逐个打分，写 out/metrics_report.json、
                   out/overlays/<候选>/silhouette-*.png 与 out/overlay_montage.png（约 2 min）。
  blender_probe.py 在 Blender 5.2.5 里导入 anny-quads OBJ，报告拓扑清洁度，并对膝部做一次
                   比例编辑冒烟（只读探针，不改引擎）。

复跑
  python workbench/body-gt/probe_anny.py
  python workbench/body-gt/run_probe.py
  blender -b --factory-startup --python workbench/body-gt/blender_probe.py -- \
      workbench/body-gt/out/anny_neutral_anny_quads.obj workbench/body-gt/out/blender_probe.json
  python -m unittest tests.test_body_metrics

out/ 不入库（.gitignore）；归档证据在 docs/media/evidence/body-gt/。

三个事实（避免重复踩坑）
  - 引擎 68 条命令没有导入/基网格命令，export.py 每次从空场景 read_factory_settings(use_empty=True) 起步；
    要把 Anny 素体接进课程流水线，先要加“基网格入场”的新引擎能力，不是纯算法接入。
  - anny-quads 与 makehuman 两个默认输出的脚趾区表面差 0.09–0.12 m，选定 GT 拓扑后不要混用。
  - 度量默认 --align bbox：Z 高度等比缩放 + XY 居中 + Z 落地；均匀缩放会被完全抵消（IoU 1.0000）。
    想测“绝对尺寸差异”用 --align none。
E1 参数盲测（2026-12-22，分支 exp/body-e1-recovery；结论见 docs/BODY-GT-E1.md）
  e1_param_recovery.py   隐藏 Anny 4 个 phenotype 参数，用逐顶点 MSE 反馈恢复；对照 absolute（原坐标）与 aligned（bbox 对齐）两种口径，
                         输出 out/e1_report.json（参数恢复误差、分区域顶点误差、body_metrics 两口径分数、损失轨迹）。
  e1_identifiability.py  中性点 6 参数位移方向余弦/量级 + weight 固定错值(0.32)时其余参数的补偿残差，写 out/e1_identifiability.json。
  复跑：python workbench/body-gt/e1_param_recovery.py --iters 120 && python workbench/body-gt/e1_identifiability.py
  两个坑：绝对 MSE 被大位移参数(age/height, cos 0.978)主导，Adam 会收敛到 weight 0.32/muscle 0.77 的补偿解；
         aligned 口径从 0.5 出发能精确恢复，但从随机初值又会掉进另一个补偿解（非凸 + 弱可辨识）。

E1 补充 Jacobian SVD（2026-12-23，分支 exp/body-jacobian-svd；结论见 docs/BODY-GT-JACOBIAN-SVD.md）
  e1_jacobian_svd.py  对逐顶点坐标关于 6 个 phenotype 参数的中心差分 Jacobian 做 SVD（中性/E1隐藏/3 个随机点），
                      同时算 17 维粗量体（身高+8 层截面宽深）的测量 Jacobian；写 out/e1_jacobian_svd.json。
  复跑：python workbench/body-gt/e1_jacobian_svd.py --out workbench/body-gt/out
  要点：原始列范数差 66×（age 490 vs weight 7.4 mm/单位），列归一化后 cond 18-20 但 σ_min 稳定在 0.082-0.092，
        最弱方向 5 个点都是 age +0.75 / height -0.64 对消；有效自由度 4-5/6；粗量体坐标不自动更良态。

E1 补充：只用几何度量的优化器对照（2026-12-22，分支 feat/body-gt-e1；结论见 docs/BODY-GT-E1-OPTIMIZER.md）
  e1_param_blind.py    隐藏 3 组 phenotype 参数，用 60k 采样 Chamfer + Powell 恢复（对照 Adam + 顶点 L2 oracle），写 out/e1/e1_report.json。
  e1_composite.py      负对照：IoU+Chamfer 复合损失交给 Powell（分段常数 IoU 破坏线搜索），写 out/e1/e1_composite_report.json。
  e1_metric_grad.py    主结果：可微单向 Chamfer（3k 固定重心采样 + 每 10 步刷新最近点）+ Adam，3/3 恢复，写 out/e1/e1_metric_grad_report.json。
  复跑：python workbench/body-gt/e1_param_blind.py && python workbench/body-gt/e1_composite.py && python workbench/body-gt/e1_metric_grad.py
  三个坑：cKDTree 采样 Chamfer 有采样密度底线（2500 点/侧同网格自比就有 12.3 mm，60k 才 ~2.5 mm）；
         每次候选评估必须固定种子独立采样，共用 rng 会让目标函数带噪声坑优化器；
         非光滑 IoU 不适合直接喂无导数 Powell，改用可微 Chamfer 或换优化器。
  度量新增：tools/body_metrics.py --bands N（默认 5）给按参考 Z 等分的 z_bands 局部 Chamfer，
            --align bbox = 形态/比例口径，--align none = 资产适配（绝对尺寸）口径；单测 tests/test_body_metrics.py 现 11 例。

E4 网格空间直接语义控制（2026-12-23，分支 exp/body-e4-direct-controls；结论见 docs/BODY-GT-E4-DIRECT-CONTROLS.md）
  e4_direct_controls.py  固定 Anny 中性素体，构造 leg_len(+5%)/calf_girth(+8%)/shoulder_width(+6%) 三个保拓扑形变场，
                         输出 18 个量体的变化矩阵（泄漏检查）、网格健康、顶点/量体 Jacobian（列余弦与 SVD）；写 out/e4_direct_controls.json。
  复跑：python workbench/body-gt/e4_direct_controls.py --out workbench/body-gt/out
  要点：其余 14 个量体变化 <0.01mm；3 列余弦=单位阵、归一化 cond 1.0（区域互不重叠）；
        单位控制量灵敏度仍差 64×（leg_len 311 vs calf_girth 4.9 mm RMS）；骨骼/权重/姿态变形与自相交未验。

审查修复（2026-12-23，详见 docs/BODY-REVIEW-FIXES-2026-12-23.md）
  e1_contract_check.py      两套 E1 前向模型逐顶点等价核对 + identity vertices vs rest_vertices 平移量 + 目标偏移
  e4_rest_binding.py        rest 空间 leg_len +5% 形变 + 34 根后代骨骼重定位 + 独立 NumPy LBS（供 Blender 对照）
  blender_e4_lbs_check.py   Blender 原生 Armature 对照 E4 新绑定（rest/膝屈40/髋摆30/组合），数值一致性 ≤0.0005 mm
  e1_metric_grad.py         新增 --precond colnorm / --lr / --tag：显式列归一化重参数化（结论：仅 T2 改善，T1/T3 变差）
  重跑：python workbench/body-gt/e1_jacobian_svd.py; python workbench/body-gt/e1_metric_grad.py --precond colnorm --lr 0.01 --tag colnorm_lr01

E1 交叉靶 + E3 拓扑迁移（2026-12-23，分支 feat/body-gt-e3；结论见 docs/BODY-GT-E1-CROSS.md 与 docs/BODY-GT-E3.md）
  e1_cross_target.py    把上一会话失败的 4 参数隐藏目标（height .68/weight .64/muscle .62/proportions .66）交给：
                        vertex_mse_m2_exact（原样复现 m² MSE 补偿解）/ rms_mm_adam（仅把损失改写成 mm RMS）/ icp_chamfer（可微 ICP Chamfer）；
                        起点 neutral + 6 个随机初值；写 out/e1/e1_cross_report.json。
                        复跑：python workbench/body-gt/e1_cross_target.py --out workbench/body-gt/out/e1 --random-runs 6
                        加长版本：python workbench/body-gt/e1_cross_target.py --out workbench/body-gt/out/e1_1200 --outer 120 --routes icp_chamfer
  e3_topology_transfer.py SDF 造形（C 拟合 Anny 腿 + 风格化 踝/小腿/膝）→ marching cubes 目标；
                        路线1 6 参数 phenotype ICP 拟合对照；路线2 保持 Anny 腿 1635 顶点/1617 四边面，SDF 残差+ARAP 约束拟合；
                        质量（ARAP 局部旋转翻转、边长/面积比例、轴段/足部分区）+ 40° 屈膝 LBS 冒烟；
                        写 out/e3/e3_report.json + 三份 OBJ + e3_compare.png + e3_wireframe.png（约 60 s CPU）。
                        复跑：python workbench/body-gt/e3_topology_transfer.py --out workbench/body-gt/out/e3
  注意：Anny 默认坐标 +X 侧的骨骼链名是 *.L（上/下/脚 .L）；BODY-SDF 里按 x>0.01 叫「右腿」是按视图叫法，指同一块网格。
  E3 关键发现：6 参数 phenotype 只能到 IoU .90/.85、SDF 残差 4.74 mm；拓扑迁移到 IoU .979/.968、残差 0.815 mm（93% ≤2mm）、
              同拓扑同顶点顺序、40° 屈膝 0 翻转；足部 32 个翻转来自 SDF 椭球脚没有脚趾，轴段 0 翻转。
  e4_sock_experiment.py      A/B/C/D 袜片适配实验：小腿表面 offset patch 袜（3 mm），同侧右髋30/膝40/踝20 LBS，trimesh signed_distance 穿入统计

E5 独立服装适配（2026-12-23，结论见 docs/BODY-GT-E5-INDEPENDENT-SOCK.md）
  e5_independent_sock.py     E5-A 截面法向偏移封闭过膝袜筒（64 环×40 段，4.5/2.5 mm 壁厚 2 mm）+ E5-B 三种独立权重转移
                             （nearest_bone / surface_interp / volume_weights）+ E5-C 三角相交/自交/稠密采样间隙/体积/袜口；写 out/e5/e5_report.json（~208 s）
                             结果：C(surface_interp) 静态/动态均 0 三角相交、0 自交，动态最差间隙 −0.262 mm；B 旧袜+新人体 1206/1037 相交
  e4_leg_boundary_check.py   leg_len z 阈值边界的几何连续性（跨边界三角面积/法线、跨边拉伸、双腿间隙、翻转）；写 out/e4_leg_boundary_check.json

E5-D 姿态优化权重 + 间隙达标 + 靴筒泛化（2026-12-23，见 docs/BODY-GT-E5-INDEPENDENT-SOCK.md §7）
  e5d_pose_optimized.py      真 3D 距离环点（56 环×80 段 / 靴筒 44×64，壁厚 2 mm，静态间隙目标反馈收敛）+
                             D 组权重（surface_interp → Laplacian 平滑 4 轮 + DQS 双四元数蒙皮）+
                             三角穿插/自交/稠密间隙/拉伸/体积验收 + z-buffer 渲染；写 out/e5d/e5_report.json、e5d_views.webp（~160 s）
                             结果：设计档（静态目标 4.0 mm）D 组 静态 3.97 / 动态 3.02 mm、0 三角穿插、0 自交、拉伸 1.79/0.53；
                             贴体档（2.5 mm）动态 1.79 mm；C0（LBS k=0）动态 2.69 mm + 5 自交 + 拉伸 2.87/0.39；
                             靴筒 D 组 静态 3.97 / 动态 4.18 mm、0/0、拉伸 1.84/0.61

E6 全袜系统（2026-12-23，结论见 docs/BODY-GT-E6-SOCK-SYSTEM.md；证据 docs/media/evidence/body-gt/e6/）
  e6_sock_system.py          连续局部坐标系全袜（竖直段+踝弧+Y 截面脚掌+袜尖封口站；逐环局部间隙反馈；自适应/均匀环分布）+
                             权重平滑 k 扫描 + DQS + 姿态矫正（内外壁成对推挤，稠密采样反馈）+ 稠密/精确三角验收 +
                             内部 3D 拉伸（经/纬/剪切/法线转角/壁厚/袜口）；--phase fullsock|density|sweep|sweep_corrective|all
                             复跑：python3 workbench/body-gt/e6_sock_system.py --phase fullsock --out workbench/body-gt/out/e6
                             （fullsock ~7 min；density ~5 min；sweep 3 体型×75 姿态 + 48 精确 ~5 min；sweep_corrective ~5 min）
  e6_blender_sock.py         Blender 5.2.5 原生校验：E4 rest/pose 骨架 + 袜 Armature 修改器 Preserve Volume OFF/ON
                             对比 NumPy LBS/DQS（0.001 / 0.0012 mm，负控 4.08 mm）+ 柱面 per-loop UV 统计 + Cycles 渲染
                             blender -b -t 4 --factory-startup --python-exit-code 1 -P workbench/body-gt/e6_blender_sock.py -- \
                                 --npz workbench/body-gt/out/e6/e6_fullsock.npz --out workbench/body-gt/out/e6/blender --render --samples 20 --res 840
  e6_character_demo.py       角色演示装配：双侧全袜（左袜镜像+骨列 .R↔.L）+ 双侧 E5-D 靴筒 + 程序化 JK 百褶裙（96×14，24 褶）
  e6_blender_character.py    Cycles 渲染角色（全身/服装近景/背面）；输入 out/e6/char/e6_character.npz，输出 3 张 PNG
  负结果（勿重复踩坑）：4,864 三角袜 + 姿态矫正可在 flex≤20° 达 4 mm 但产生 48 自交；flex≥40–60° 推挤矫正直接失效
                         （−7.5…−15.6 mm、200–300 对穿插）；3,224 三角档不合格；全袜参考档仍 16,576 三角（未达 ≤4,096 目标）
  x_blender_native_probe.py  X1 成熟流程对照（30 min）：同场景渲染 E6 基线 vs 原生方案（单层袜+Solidify / 躯干主导裙权重+静止贴合 / 靴筒+袜壳派生鞋面+鞋底）
                             blender -b -t 4 --factory-startup --python-exit-code 1 -P workbench/body-gt/x_blender_native_probe.py -- \
                                 --npz workbench/body-gt/out/e6/char/e6_character.npz --out workbench/body-gt/out/e6/x1 --render
  x2_artist_boot.py          X2 美术师结构靴子探针：鞋楦/鞋面分区/外底/沿条/靴筒/靴口 6 分区参数化生成（from E6 右脚地标），渲染 5 视图（--variant 多一只高筒厚底靴）
                             blender -b -t 4 --factory-startup --python-exit-code 1 -P workbench/body-gt/x2_artist_boot.py -- --out workbench/body-gt/out/e6/x2 --render --variant

  x3_common.py               X3 共用：渲染/灯光/相机/线框副本/剖面副本(bmesh bisect)/网格统计
  x3_lanes_ab.py             X3 A 传统挤出（A3 打磨版：40 射线轮廓/8 环穹顶+10mm/23 面踝口/闭合后跟块/鞋头收窄/按面心 t 分区）+ B 修正参数化 两路靴子：实测脚→楦→构建→静态/线框/剖面渲染→绑袜权重 D4 姿态→单表面间隙探针
                             blender -b -t 4 --factory-startup --python-exit-code 1 -P workbench/body-gt/x3_lanes_ab.py -- --npz workbench/body-gt/out/e6/char/e6_character.npz --out workbench/body-gt/out/e6/x3 --render
  x3_lane_c_import.py        X3 C 路：CC0 VRoid GLB → out/e6/x3/C/vrm_e.blend（VRM add-on 不可用时走 gltf）
  x3_lane_c_asset.py         X3 C 路：按材质槽 F00_002_01_Shoes_01_CLOTH 拆出两只鞋 → C/c_shoes.blend + c_asset_stats.json
  x3_lane_c_render.py        X3 C 路渲染：右脚黏土三视图/线框/剖面/原贴图
  x3_pack_evidence.py        X3 证据打包：png→webp + X2/A/B/C 拼版 + 合并 x3_boot_lanes_report.json → docs/media/evidence/body-gt/e6/x3/
