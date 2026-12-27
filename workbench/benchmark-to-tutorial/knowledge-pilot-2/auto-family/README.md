# 运行证据自动选构造族
隔离 workbench，扩展 BAMS `f0dd5415c9791022d0321239cf780b3e43a44277` 的重复构造实验，不增加课件 DSL，不改变发布，不写入原作项目。

## 结果
| 原程序入口 | 实际迭代 | 可见终态三角面 | 自动选择 |
|---|---:|---:|---|
| buildStarGlobe | 1,004 | 52,372 | 4 个转环、4 个弯臂、48 个星座珠／杆细分 |
| buildStudio | 422 | 91,362 | 36 组础石短柱、6 组旋转构件、4 组盒体组合 |
| maple（buildTrees 第一组调用参数） | 14 | 8,824 | 11 枝、3 根 |

8 个构造族，15 个特写。章节文字和代表构造由数据自动选，入口模块和每模块最多 3 章预算人为决定。课堂扫掠不是原作镜头、材质、环境进阶效果或 GUI 跟练。

* 比较每个循环调用点和运行调用上下文，所有迭代 ID 在候选回执里保留。只计可渲染的正向 CPU 几何变化，明确拒绝无增量、只执行一次和不受支持的实例几何。
* 不靠“做了多少个”排序：中位三角面、方法类型及序列、面/顶点计数变化、可见贡献比例、封顶的迭代数/原始标量变化、内容多样性给出解释性排序。标量是实际绑定值，可能是循环下标、位置或控制量，不等同模型语义。最后的排序同分才用稳定循环 ID 做顺序，不将行号作为选段阈值。不识别作者目的，不用大模型。
* 子族只有在祖先关系与逐对象有序几何区间恰好覆盖父项时才能去掉冗余父层；不能用面数相同代替此判定。选入父项后不另选与其重叠的子族。代表特写仍复用 f0dd541 的方法序列＋主轴包络签名，不宣称其为几何全等判别。未选的榻榻米仍存在回执，是预算限制，不是识别失败。
* 同样的三个实际输入全部重新执行 Acorn 去注释版（保持行和 UTF-16 源码位置，全部依赖 `src/` 去注释，第三方 vendor 未改）。几何状态、排名、候选理由、所有迭代保持一致。浏览器独立实跑三组原版，追踪同 Node 完全一致、可视几何以真实 draw count 核对。
* 观星球、建筑原版状态/终态/刷新摘要/原迭代完全匹配 f0dd541 保存的原始追踪。枫树终态由无插桩原程序另行执行，顶点属性、索引、对象状态、材质管线简化边界与刷新摘要对账相等。只选原作 `trees.js` 的真实 `maple` 配置作为未接入构造函数，先不追末端 GPU 实例树叶。第一份配置忠实抄录 `trees.js:196` 及 `REDS.orange`。不同入口间无合并/模型；这仍是同作者同 Batch/Ctx 的迁移，不冒充跨作者试验。
* 裸 `buildTerrain` 需要浏览器 DOM Canvas (Node ReferenceError)；全范围 `buildTrees` 因所有中间态按字节校验 90s 超时。当前只展示有证据的小范围原样结果，没有重建缺失场景、伪造树叶或隐去这些反例。
* 离线 HTML 实际 Chromium 1280、390px 遍历 8 页、尺寸投影线、图片加载、键盘下拉、零请求无溢出。

## 复现
将新增源文件放在隔离复现目录，再从固定 BAMS 基线复制 `workbench/benchmark-to-tutorial/atelier/opus/auto-trace` 的 `trace.mjs`、`observer.mjs`、`render_trace.mjs`、`package*.json`，和 `workbench/benchmark-to-tutorial/knowledge-pilot/repeat` 的 `extend_trace.py`、`capture_repeat.py`、`repeat_visual.mjs`、`make_repeat_lesson.py`、`repeat_lesson.html.in`。原作品 `submission/` 各文件按本扩展的 `source-manifest.json` 固定承诺取用；依赖 Three.js r180 的生成构件和原作源码未随本包重复分发。按基线文档安装锁定依赖并准备可见 WebGL 的 Chromium，默认 cap/failure 保持严格。
```sh
npm ci --ignore-scripts
# 在隔离目录使用上一步从基线复制的脚本。
trace_script=extend_trace.py
test -f "$trace_script" || exit 1
python "$trace_script"
python extend_auto_trace.py
python extend_auto_lesson.py
export CHROME=/path/to/chromium
export NODE_NO_WARNINGS=1
# 原路线回归，或解压本轮父报告之前保存的这两个原始追踪文件。
node --experimental-vm-modules repeat_trace.mjs submission src/scene/starglobe.js buildStarGlobe globe.json source-manifest.json
node --experimental-vm-modules repeat_trace.mjs submission src/scene/studio.js buildStudio studio.json source-manifest.json
node --experimental-vm-modules auto_trace.mjs submission src/scene/starglobe.js buildStarGlobe globe2.json source-manifest.json globe2-browser
node --experimental-vm-modules auto_trace.mjs submission src/scene/studio.js buildStudio studio2.json source-manifest.json studio2-browser
node --experimental-vm-modules auto_trace.mjs submission src/scene/trees.js maple maple.json source-manifest.json maple-browser maple-options.json
node --experimental-vm-modules auto_trace.mjs submission src/scene/trees.js maple maple-base.json source-manifest.json maple-base-browser maple-base-options.json
node strip_comments.mjs source-manifest.json submission stripped
bash run_ablation.sh
python test_auto_plan.py
bash render_auto.sh
# 由 extend_auto_lesson.py 生成。
lesson_script=make_auto_lesson.py
test -f "$lesson_script" || exit 1
python "$lesson_script" --out opus-auto-family.html globe-auto.json:globe-auto-captures studio-auto.json:studio-auto-captures maple-auto.json:maple-auto-captures
python test_auto_ui.py --browser "$CHROME"
```
浏览器渲染文件夹必须不存在。CLI 追加输出不会覆盖原始证据；在新目录复现。原始文件仅以摘要和定位链接保存；原著及 MIT 许可信息见基线原件。模型以简化材质展示，仅小段代码节选，而非重新托管原作或贴图。
