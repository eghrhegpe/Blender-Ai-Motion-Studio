# N29 百褶裙：从 16 褶迁移至 12 褶

这个独立实验将已有 Arachne 知识变成可重做的设计任务，不修改已公开课程、原档或 Release。

## 学习任务

在原有 11 道轮廓和配色下，将每环 64 个点（16 褶 × 4 点）改为 48 个点（12 褶 × 4 点）。保留真正的单向折返、独立腰头、实际面组织带和双扣。腰头的离散分段也随 `SEG` 改变；**其截面设计参数不变，不是腰头三角面完全不变**。

先预测裙身点数、三角面和每条织带面数；再查看同一相机的两个真实作品及 12 个实际步骤。12 褶裙身 528 个焊接点、960 三角面，每条实际赋材织带 96 三角面。原16褶裙身 704 点、1280三角面。

## 一键复现

以下使用官方 Linux Arachne 0.4.0 的 resources 目录。原作者源文件的五个摘要固定；从空工程实际执行新源，然后检查最终 ARCD 中的 GLB、配色、独立回放的每个检查点、真实 GLB 拓扑与截面。控制组额外要求最终 GLB 与原公开16褶一致。不得用已渲染的终态替代步骤。

```sh
python workbench/arachne-course/skirt_transfer.py --pleats 16 --source-dir build/n29-transfer-source16 --runtime "$ARACHNE_RESOURCES" --out build/n29-transfer16
python workbench/arachne-course/skirt_transfer.py --pleats 12 --source-dir build/n29-transfer-source12 --runtime "$ARACHNE_RESOURCES" --out build/n29-transfer12
python workbench/arachne-course/compare_skirt_transfer.py --result16 build/n29-transfer16 --source16 build/n29-transfer-source16 --result12 build/n29-transfer12 --source12 build/n29-transfer-source12 --out build/n29-transfer-exercise
```

打开 `build/n29-transfer-exercise/index.html`：两条真实原生回放、12 个同步拍摄点、源调用行与输入参数、两个可编辑 ARCD。此离线对照页只用于比较实验，不是新增正式课类型、播放器渲染器或发布渠道。

## 实测结果（官方 Linux 0.4.0，源码提交 33470d940a1320e71ec06b82cf1d9b911e504a4d）

| 指标 | 16 褶控制 | 12 褶变体 |
|---|---:|---:|
| 原生事务 | 12 | 12 |
| 独立重放检查点字节一致 | 12/12 | 12/12 |
| 连续裙身逻辑点 | 704 | 528 |
| 裙身三角面 | 1280 | 960 |
| 全作品三角面 | 1976 | 1560 |
| 实际 11 环折返数 | 每环 16 | 每环 12 |
| 环间 proper crossing 检查 | 70 截面通过 | 70 截面通过 |
| 腰部重叠 proper crossing 检查 | 25 截面通过 | 25 截面通过 |
| 采样最小腰部间隙 | 3.228 mm | 3.154 mm |

16 褶 GLB SHA-256 `27329197614e597d911db32dcd67de8df7af0afbee4cc3e17b0e6e74c6b311d3` 等于原公开作品；12 褶新 GLB `ddfb2c6e1590887c78da1ae341a5935cd101cb9a221424619a6be7d0739738f1`。两组四种实际 PBR 颜色一致；24 张原生图片使用同一个新拟合低角度相机。高角度试验出现了薄壳背面剔除导致的误导性轮廓，淘汰。390px / 1280px Chromium 实际页面逐步切换各 12/12 成功。

检查只证明上述拓扑和采样截面范围，不证明全局连续碰撞、布料物理、人体穿戴或真实 GUI 操作。没有重发历史课程，也没有发布本实验的原档。
