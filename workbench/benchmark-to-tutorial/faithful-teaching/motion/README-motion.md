# 秋庭观星画室 原作构造与运动实练（独立 Workbench）
本课基座的 4 个前缀为原始 buildStarGlobe 的独立执行，额外 32 段为单参数实验。主课来源与完整复现见 opus-original-base-lesson-repro.zip。不是终态裁剪。运动原理练习直接运行固定原作者源码和实际动画回调；CPU 观测使用固定 shade=.5，Canvas 只示意原始四个 mesh 的旋转和首个卫星位置，不冒充原作渲染。网页输入动态执行，不是猜测或播放预录统计。累计 3×131 时刻由 Node 实测，浏览器实测同样的 78 秒 quaternion 平面/卫星坐标，精确到 1e-12，默认参数负控、指定30秒正控通过。未教完完整场景。
 
原作 pinned: Wendystar0628/AI-All-Round-Bench c083134787cb132a1cf887357833838cd430ae6f, archives/aesthetics/Claude/Opus5.6/秋庭观星画室/submission (same as previous 8e61460 faithful-originals). MIT upstream and Three.js licenses in full in combined HTML footer. No protected music, no new formal course publishing.
 
## Reproduce
1. In a fresh directory, restore original submission/ using base lesson repro package or the previous pinned-source restoration tool (source-manifest.json lists all 13 dependencies here, with exact bytes; missing vendor Three r180 supplemented from npm). Use the base lesson repro ZIP to run its own documented rendering and obtain opus-original-base-lesson.html. Copy these scripts into a separate workspace with the restored submission/ directory. Copy previous verified original-quality/view-14.jpg and receipt.json into originals/original-quality/; copy LICENSE.upstream to originals/. Original image is only preview; exact image digest verified by build_motion_section.py.
2. npm ci --ignore-scripts --cache /tmp/lesson-npm-cache
3. npm install --no-save --no-package-lock --ignore-scripts --cache /tmp/lesson-npm-cache esbuild@0.25.12
4. Node: node run_motion.mjs > motion-evidence.json
5. Linux x64: ./node_modules/@esbuild/linux-x64/bin/esbuild motion_lab.mjs --bundle --minify --format=iife --global-name=MotionLab --outfile=motion_lab.bundle.js
6. python build_motion_section.py
7. python integrate_lesson.py /path/to/opus-original-base-lesson.html motion-section-ready.html lesson.html
8. CHROME=/path/to/chrome-headless-shell python test_combined.py lesson.html
