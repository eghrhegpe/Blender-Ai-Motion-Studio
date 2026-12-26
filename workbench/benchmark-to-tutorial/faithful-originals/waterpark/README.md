# 晴空水上乐园 · Astra 6.2 原作实跑
原作参赛软件来自 [Wendystar AI-All-Round-Bench 固定提交](https://github.com/Wendystar0628/AI-All-Round-Bench/tree/c083134787cb132a1cf887357833838cd430ae6f/archives/aesthetics/GPT/6.2Astra/晴空水上乐园/submission)。保留作者归属与归档 MIT 声明，原作者自带 Three r160 与 THREE-LICENSE.txt。源中有内嵌 WebP 云图，实验包不重新托管原作文件/素材；从明确的上游完整取回 14 个固定视觉软件 blob 并逐字节核验。
 
真实 Chromium 145 / ANGLE SwiftShader，原始 index.html 的 19 自由机位、15 导演镜头（原 90 秒）。原造景、颜色、相机轨迹、渲染管线完全未改；采样输出 640×360 与 960×540，6fps 短片仅取原 tour 25–26.833 秒的 12 实际帧、2 秒，无插值、无音轨。不是完整 90 秒成片，也不宣称与作者评测录像逐像素一致。原始实拍含完整场景、海水/云/游乐设施和原始后期。页面资源全部本地虚拟地址，0 外部请求、0音频初始化。初次 GPU 读回较慢；此非 GPU 性能测试。旧 640 截图收据字段 triangles 是最后一遍全屏后期合成的 1 个三角形，绝不能当作场景面数。
 
## 复现
在空目录放本文件、脚本和 source-manifest.json：
 
    python restore_pinned.py
    python -m http.server 8000 --bind 127.0.0.1 --directory original
 
浏览器打开 http://127.0.0.1:8000/，原生页面用鼠标选择观景点。代码包含原作者 index 和相机，无需自制网页。自动取证需要 Python Playwright、Chromium：
 
    python capture.py --browser /path/to/chromium --out capture-640
    python capture.py --browser /path/to/chromium --width 960 --height 540 --out hero-960 --hero-only
    python capture.py --browser /path/to/chromium --out motion-640 --motion-only
    ffmpeg -framerate 6 -i motion-640/motion-%02d.png -c:v libx264 -preset slow -crf 17 -pix_fmt yuv420p -an -movflags +faststart waterpark-original-tour-25s.mp4
 
source-manifest.json 包含所有源及 Git blob、SHA-256、字节数。capture/ motion 的 result.json 记录原时刻、相机、帧哈希；motion-proof.json 给实际 MP4 SHA、帧数/时长、首末解码误差。没有把截图当作实际构建步骤。
