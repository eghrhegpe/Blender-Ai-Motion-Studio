# 燕尾迁移小实验（不属于必做课程）

> 这里只检验“燕尾选点决策”在换编号、加宽、转向与缺中点夹具上的可靠性；同一套骨架在宽扁支撑线、离原点束带、不对称飘带、燕尾深浅与加环拓扑下的规则与可执行变体见 [VARIATIONS.md](VARIATIONS.md)。

问题：不给顶点编号与实际解法，换个宽度、尺寸或朝向后，几何意图卡能否比原步骤更可靠地指向正确选点和位移？

## 准备题目与运行

先按课程文档独立回放蝴蝶结，得到 `bow-replay-out/topology.json`。然后：

```sh
mkdir build
python courses/bow/transfer_benchmark.py make bow-replay-out/topology.json build/bow-probe --seed 441
python tests/test_bow_transfer.py --blender blender
```

20 个夹具都源于这门课的第 63–64 步编辑网格，包括换编号、加宽、转向、组合变动和还没有切出中点的场景。每只夹具出现三次（共 60 题）：传统步骤、等信息普通文字、几何意图卡。三组的任务、网格、束带连接端、目标深度和输出格式完全相同。后两组逐字使用同一组几何说明，句序和标点不变，只在普通段落与分点排版之间切换。用新种子做未见样本，不用这个公开示例种子测训练效果。

组织者从 `build/bow-probe/runner.json` 读取匿名 trial ID。每次只导出一个题目：

```sh
python courses/bow/transfer_benchmark.py prompt build/bow-probe/runner.json <trial>
```

每题使用一次独立会话，同版本、同设置，禁用外部搜索或读取仓库，不提供另一组提示。不要给模型整个 `runner.json`、答案目录或同一夹具的另一份材料。呈现形式一看就不同，这不是双盲；只是固定评分不看提示内容。

## 对照评分

收齐输出并固定下来，保存成 `results.json`（键是匿名 trial ID，值是模型返回的顶点/向量 JSON）。不要人工修正答案；无效回答可记为 JSON null：

```sh
python courses/bow/transfer_benchmark.py score results.json build/bow-probe/private/answers.json
```

按夹具看两两配对的共同通过、仅左组通过、仅右组通过和共同失败；同时统计选点、方向（5° 内）、深度（5% 内）与缺中点时的正确拒答。正例要三项都对才算成功；负例要顶点和位移都报 null。评分用独立答案，不把输出翻译成 Blender 命令；尤其旋转后的斜向向量，不假装能由当前课程的一条世界轴 `G` 执行。


比较 `prose_vs_legacy` 只能说明补充几何说明是否有帮助；比较 `intent_vs_prose` 才检验**这份说明的分点排版**是否有用。旧两组答案仍能评分，但旧意图组文字未分点，不能和新三组答卷合并计算。保持模型版本、设置与会话隔离，避免按组连续跑造成时间顺序偏差。

内置测试只比较一个从输入网格推导的几何参考和“总用世界 Z”的机械负控。它证明夹具和评分器能区分明显失败，不是模型 A/B 结果，也不证明迁移到陌生资产或真人教学收益。
