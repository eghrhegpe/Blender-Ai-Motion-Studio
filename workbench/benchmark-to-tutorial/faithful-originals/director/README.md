# 秋庭观星画室：读原机位，不改作品
离线：打开 guide.html；有真实取景的站位嵌图，其余只显示相机参数。镜头表末尾可打开固定源码行。
复现：python make_guide.py /path/to/original/submission --out guide.html [--receipt /path/to/capture/receipt.json]。只采用原作 __dev.shot 帧；逐项验证源码摘要、机位参数、实际相机位置与 JPEG 摘要。
验证：CHROME=/path/to/chrome-headless-shell python check_guide.py guide.html；遍历 18 站位与 14 镜，在 390/1280 px 浏览器验证页面、图像解码、没有横向滚动。
可选真机互动：将 tour-reader.html 复制到已有的原作 index.html 旁，在该目录起静态 HTTP 服务打开前者。它调用原程序中的 VIEWS/rig.go 和 videoExport.begin/frame/end。原作的模型、渲染、相机曲线和场景事件均不经替换。该附件不含原作和 Three.js。
18 个 VIEWS 为可操作机位，没有单独的镜头时间；14 个 SHOTS 才是原片时间刻度。后者 stage() 还会调度猫、落叶、池鱼和观星球，不能以同一自由机位的静帧冒充原片。
源码锁定：Wendystar0628/AI-All-Round-Bench @ c083134787cb132a1cf887357833838cd430ae6f；views.js blob 9000b4e70b410a4a93f3072021c27dbfe2a65749，tour.js blob 98a57c593fdf688bed0e028309fb5496ca22d1da。
