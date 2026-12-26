# 从原作到自动源码导览（独立实验）

基于上一版 [观星球十页导览](../README.md)，锁定同一[上游提交](https://github.com/Wendystar0628/AI-All-Round-Bench/tree/c083134787cb132a1cf887357833838cd430ae6f/archives/aesthetics/Claude/Opus5.6/秋庭观星画室/submission)。
图片来自本地真实 Three.js 几何，采用简化教学材质和通用拟合相机，不是原作完整光效。
不将程序行为冒充 GUI 按键或作者历史。不扩展正式课程契约或发布流程。

| 入口 | 自动执行状态 | 自动源码章节 | 生成三角面 | 可见三角面 |
|---|---:|---:|---:|---:|
| buildStarGlobe | 43 | 13 | 52,372 | 52,372 |
| buildStudio（未适配盲测） | 105 | 29 | 91,386 | 91,362 |

建筑的24个投影代理三角面是隐藏几何。四个静态 Batch、独立玻璃网格的
属性和索引与未插桩执行一致；独立三次提前停止实验验证七个 Batch 前缀。
Node 与 Chromium 自动追踪数据去掉来源元数据后逐字段一致。
全部42个章节截图从已验证的实际索引范围与对象身份生成，绘制三角数逐张对账。
原版9/21/69秒三个简化截图独立重跑 JPEG SHA/RGB 完全一致，运动证据另存。

trace.mjs 解析入口模块的顶层函数声明及每个函数体直接语句，循环保持整体；
在原 Batch/Ctx 调用外观察几何写入，保留每个真实事件。顶点属性和索引
前缀与最终 flush 精确核对；对可见 mesh 还检查身份、世界变换、可见性、drawRange。
5个负控（修改旧位置、索引、颜色、删除网格、移动网格）应拒绝；双 Batch 追加正控通过。
FX 与可见实例化 shader 变换不能假装成已验证的历史像素，后者在预览阶段明确拒绝。

group_trace.mjs 通过 AST 顶层语句之间的独立注释、调用范围与真实增量归纳章节。
同行注释不误传到下一语句。调用点范围不表示已追踪全部依赖 helper 内部源码；
FX / 隐藏代理按实际区分。原43/105状态保留。注释是名称提示，不是几何证据。
未声称通用自动意图理解或全部JS可用。

## 复现

使用已审阅、授权的固定上游本地副本。源目录 SOURCE 的父目录放置本文件夹
source-manifest.json；仅列明已核对依赖。npm ci --ignore-scripts，
复制 node_modules/three/build/three.{module,core}.js 到 SOURCE/vendor/。
本次 Node v24、Three 0.180.0、Acorn 8.15.0、JS-SHA256 0.11.1；
真实浏览器为本地 Arachne 打包的 Chrome for Testing 145。
Python 需 playwright/Pillow；提供本地 Chromium executable。

    npm ci --ignore-scripts
    node --experimental-vm-modules trace.mjs SOURCE src/scene/starglobe.js buildStarGlobe globe.json source-manifest.json globe-browser
    node --experimental-vm-modules trace.mjs SOURCE src/scene/studio.js buildStudio studio.json source-manifest.json studio-browser
    node group_trace.mjs studio.json SOURCE studio-groups.json
    python capture_groups.py --root SOURCE --transformed studio-browser --trace studio.json --groups studio-groups.json --browser CHROMIUM --sha-js node_modules/js-sha256/build/sha256.min.js --renderer render_trace.mjs --out studio-capture
    python make_lesson.py --trace studio.json --groups studio-groups.json --captures studio-capture --template ../template.html --license ../../../LICENSE.upstream --out studio-lesson.html --title '秋庭观星画室 · 建筑构造'
    python test_trace_controls.py --source SOURCE --out controls
    python motion/run_motion.py --source SOURCE --browser CHROMIUM --out motion-observed
    python motion/verify_motion.py motion-observed/actual-motion.json --source SOURCE --out motion-proof.json

对 globe 只替换入口文件及函数名，复用 trace/group/capture/make_lesson。
两个实际离线文件在1280px和390px浏览器验证成品封面、下一步、章节选择、
无横向溢出。test_lesson_ui.py --root OUT --browser CHROMIUM 验收。
原浏览器动画世界四元数和法向在21→69秒 signed dot 为 −1,+1,−1,+1；
五卫星均移动。全环静止和相位错误两个执行负控不能通过整组采样。

上游已声明 MIT（../../../LICENSE.upstream），导览保留许可及出处；
这不替其他参赛作品或第三方素材提供授权。依赖安装于本地，不随实验分发。
