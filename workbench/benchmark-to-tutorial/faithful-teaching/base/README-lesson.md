# 秋庭观星画室：旋转基座的原作教学实验
原作：Claude Opus 5.6，十项全能评测归档 Wendystar0628/AI-All-Round-Bench，c083134787cb132a1cf887357833838cd430ae6f。作者源文件与锁定的 Three.js 0.180.0 两个 vendor 文件分别可由 source-manifest.json 核查，保留 MIT 署名和授权范围。没有原作者 vendor 的字节，故不声称作者原版本一致。无音频。未发布。
  
**真实前缀而非最终裁剪。** 通过 build_lesson.py 按实际原语语句结束位置生成可解释的隔离副本，只在原函数执行到指定边界时恢复外层批次变换栈并 return；后续画室、环境、材质及原渲染流程照常执行。前缀未执行的发光星球和实时动画不会被伪造，但早期原着色器的默认 uniform 可能依旧显示星光投影。画面是教学隔离后的原环境重放，并非原作者实际历史录屏。Node proof 使用原 Batch.lathe/geo 与原函数前缀独立运行，统计的是基座局部而非全景渲染面数。
  
- 8 边底盘：96 三角；首件渲染实际顶部敞开，原母线到最大高度 y=.19、半径 .47。
- 32 边上部柱身：累计 992 三角。
- 四道金属箍：3552 三角。
- 12 莲瓣：4704 三角。
- 单参数练习，首个原 lathe 的分段 8→32：384 三角、包围盒不变。没有人工另建任何几何。
  
截图统一为真实 Chromium 145 SwiftShader，作者 lite（原阴影与抗锯齿降档）、640×360、t21、样本1，除成品原机位 hero 外为明确标注的派生教学近景：根据原 VIEWS14 下移相机与目标以观察基座，同样的镜头配置贯穿全部 6 个教学截图。full final 原函数未改，包含完全原始的场景。图像、实际源资源、相机配置、时长、声画安全收据均在 evidence 同名目录；源代码展示取原始作者行（练习仅将 8 改为 32）。
  
## 查看
直接打开 opus-original-base-lesson.html，离线浏览，无网络依赖。已真实测试 390 和 1280 宽度的 5 章切换与练习页。源页面不采用额外 DSL，不作真实 GUI 操作声称。
  
## 复跑
需要 Node、Python、Playwright/Pillow 与 Chrome 兼容浏览器。先执行：
  
```sh
python materialize.py > current-source-manifest.json
python build_lesson.py
node probe.mjs > node-proof.jsonl
python capture.py --chrome /path/to/chrome --root lesson/plate --out repro-plate --view 14 --teach-detail --lite --size 640x360
```
  
probe.mjs 对五个真实前缀单独执行；其余截图将 root 分别指定为 lesson/plate32、lesson/column、lesson/bands、lesson/lotus 与 submission（final-detail）。供本轮 UI 重跑，路径由 make_page.py 指定为 evidence/对应名，需确保输出目录不存在。materialize.py 校验原35源文件和 vendor；Node 包边界仅 package.json 的 type:module，不改变原浏览器入口。原 trace 旧验证的基座总计3552三角，与本轮独立前缀一致。
