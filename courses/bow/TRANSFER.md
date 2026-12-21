# 燕尾迁移小实验（不属于必做课程）

问题：不给顶点编号与实际解法，换个宽度、尺寸或朝向后，几何意图卡能否比原步骤更可靠地指向正确选点和位移？

## 准备题目与运行

先按课程文档独立回放蝴蝶结，得到 `bow-replay-out/topology.json`。然后：

```sh
python courses/bow/transfer_benchmark.py make bow-replay-out/topology.json bow-probe --seed 441
python test_bow_transfer.py --blender blender
```

20 个夹具都源于这门课的第 63–64 步编辑网格，包括换编号、加宽、转向、组合变动和还没有切出中点的场景。每只夹具出现两次：传统步骤、几何意图卡。两边的网格、束带连接端、目标深度和输出格式完全相同。用新种子做未见样本，不用这个公开示例种子测训练效果。

组织者从 `bow-probe/runner.json` 读取匿名 trial ID。每次只导出一个题目：

```sh
python courses/bow/transfer_benchmark.py prompt bow-probe/runner.json <trial>
```

每题使用一次独立会话，同版本、同设置，禁用外部搜索或读取仓库，不提供另一组提示。不要给模型整个 `runner.json`、答案目录或同一夹具的另一份材料。两个条件的提示一看就不同，这不是双盲；只是固定评分不看提示内容。

## 对照评分

收齐输出并固定下来，保存成 `results.json`（键是匿名 trial ID，值是模型返回的顶点/向量 JSON）。不要人工修正答案；无效回答可记为 JSON null：

```sh
python courses/bow/transfer_benchmark.py score results.json bow-probe/private/answers.json
```

按夹具看配对通过数和两个条件的单独成功数；同时统计选点、方向（5° 内）、深度（5% 内）与缺中点时的正确拒答。正例要三项都对才算成功；负例要顶点和位移都报 null。评分用独立答案，不把输出翻译成 Blender 命令；尤其旋转后的斜向向量，不假装能由当前课程的一条世界轴 `G` 执行。

内置测试只比较一个从输入网格推导的几何参考和“总用世界 Z”的机械负控。它证明夹具和评分器能区分明显失败，不是模型 A/B 结果，也不证明迁移到陌生资产或真人教学收益。
