# 从评测到教程 · Benchmark to Tutorial

先看题面，写下一个能被验证的判断，再打开工程。做完后关掉示范，改变一个条件，看看判断是否还成立。下面三题各练一种判断。只有法兰毛坯一段转成了 BAMS 按键课。

| [机械 03 · 从尺寸链到空腔](mechanical/) | [温室 · 让玻璃的边缘显形](greenhouse/) | [秋庭 · 安排视线落点](atelier/) |
|---|---|---|
| ![阀壳](mechanical/valve.png) | ![钟罩](greenhouse/finish.png) | ![画室](atelier/study.png) |
| [剖面](mechanical/section.png) · [工程](mechanical/valve.blend) | [白模](greenhouse/clay.png) · [工程](greenhouse/cloche.blend) | [特写](atelier/globe.png) · [工程](atelier/atelier.blend) |
| 外形相同，孔道是否连通？ | 保持机位，怎样同时看清罩子与幼苗？ | 从全景换到近景，怎样保留主题？ |

[观看 28 秒教学视频](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/flange-replay-lesson.mp4)。第一次跟练推荐从[九步法兰回放](replay/)开始。能解释为什么中心在 (66, 43) mm，再进完整阀壳。美术题建议对照上面两组图，指出画面里能支持判断的具体边缘、明暗或遮挡。让同伴或另一位 AI 只看你的解释复做变体，记录第一次出现分歧的步骤。

## 与原评测的边界

* 机械原题要求手推 25 份 JSON，允许题供预览，禁用 CAD 和建模工具。原评分结合 0.2 mm 与 2 mm 两档表面 F 分数，权重 80% 和 20%。这里参考公开解答用 Blender 重建一件，尺寸、射线和拓扑检查不能换算成原分数。
* 温室原题要求保留指定白模及镜头，交付十机位游览和六张静帧。这里实读原文件，按局部尺寸另建钟罩练习，专注材质和光线。
* 秋庭原题为 Three.js 交互场景，限制子代理。这里在 Blender 中重组 BAMS 资产，只研究桌边构图。审美专题的展示与投票不由几何误差替代。

三个实验允许参考资料、分工与脚本。操作记录来自本次重做，不能用来推断参赛者当时按过哪些键。未参加榜单，也未做学习者迁移率测试。

## 来源与许可

题目与规则来自望月星逸 Wendystar 的 [AI-All-Round-Bench 固定版本 c083134](https://github.com/Wendystar0628/AI-All-Round-Bench/tree/c083134787cb132a1cf887357833838cd430ae6f)。Copyright (c) 2026 Wendystar，保留上游 [MIT 原文](LICENSE.upstream)。各课附题面及参考资料入口。

公开提交只用于对读。上游未公开全部作答历史，也未逐项确认参赛作品中第三方素材的再分发权。这里不打包上游原图、白模、参赛工程或贴图。图示为本次渲染，仓内资产沿用各自原许可。
