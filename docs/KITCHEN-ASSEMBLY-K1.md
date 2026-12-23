# K1：原生 Blender 水槽地柜装配

> 实验记录 · 2026-12-23。单个可编辑装配作品，不是正式课程、通用装配引擎或施工图。

![900 mm 柜体与 1050 mm 原位加宽后开门检查](media/evidence/kitchen-k1/assembly.webp)

## 本轮复用与目标

正式 [tap 课程](../courses/tap/tap.json) 通过现有 native_replay 导出六件真实水龙头，不重造龙头算法；以独立原生 Blender 网格构造台面开孔、带排水通孔的圆角盆、柜体板、门板与把手、简化竖直排水接管。门板由独立 Empty 控制，修改宽度时不换对象。使用已有 assembly_contract 对真实求值网格测量接触，另以 Blender BVH 射线与门板采样检查空间关系。

| 目标 | 900 mm | 1050 mm |
| --- | --- | --- |
| 柜宽 | 900 | 1050 |
| 柜板厚 / 台面厚 (mm) | 18 / 40 | 18 / 40 |
| 台面开孔控制环 (mm) | 580 × 400 | 原坐标哈希一致 |
| 六件龙头、水槽、接管 | 8 件 | 世界求值顶点与三角序列哈希全部一致 |
| 门板与把手 0°–95° 每 5° 同步开启 | 20 个姿态，检测零相交对 | 同左 |
| 龙头人为抬起 12 mm 负控 | 被接触关系拒绝 | 同左 |

四项表面接触均为 0 mm（龙头底座/台面、盆/台面、盆/接管、左侧板/台面）；出水口在盆内投影约 (0,55) mm。台面孔与盆排水口通过中心射线测试；另有非孔区域命中对照。两个 .blend 重开后 8 件固定网格与开孔哈希一致，并重复接触、孔洞射线与开门检查。完整 [实际 JSON](media/evidence/kitchen-k1/report.json) 记录边界、接触、负控与固定网格签名。

## 复现

从仓库根目录使用 Blender 4.3.2（其他版本尚未验证）：

```bash
python engine/native_replay.py courses/tap/tap.json --out /tmp/k1-tap-replay.py
blender -b -t 2 --python-exit-code 1 -P /tmp/k1-tap-replay.py -- --output /tmp/k1-tap
blender -b -t 4 --python-exit-code 1 -P workbench/kitchen-assembly/sink_study.py -- --tap /tmp/k1-tap/model.blend --out /tmp/k1-result
```

输出目录必须不存在；加 `--no-render` 可跳过 Cycles 渲染，仅验证装配、原地改宽、负控和保存重开。实验未加入教学 DSL 或正式生产链。

## 限制

接触距离不是体积或承重证明；盆壁局部法向厚度未逐点验收。排水接管没有 P 弯、给水孔或真实接头，门铰为旋转支点而非五金装配。门板碰撞只检查离散角度，与静态柜体、盆、台面、接管及对侧门/把手比较；未证明连续运动、潮湿环境结构安全或真实安装可行性。下一步应优先完成有真实视觉价值的连续厨房作品，并验证多柜布局、台面拼接和可变空间关系，不先创建场景 DSL。
