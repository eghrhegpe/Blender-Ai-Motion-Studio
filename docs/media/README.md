# 蝴蝶结宣传动图

`bow-preview.gif` 是真实课程的节选，不是 Blender 原生界面录屏。镜头取自第 1、6、8、9、11 步和片尾，跳过了其余建模操作。

按项目 README 装好 Blender、Python 渲染依赖、FFmpeg 与字体后，在项目根目录用一份临时课程副本生成：

```sh
mkdir -p build/bow-teaser
cp courses/bow/bow.json build/bow-teaser/bow.json
blender -b --factory-startup --python-exit-code 1 --python engine/export.py -- build/bow-teaser/bow.json
python docs/media/render_bow_preview.py build/bow-teaser/bow.json docs/media/bow-preview.gif
```

无窗口 Linux 使用主 README 中的 EGL 和字体配置。不同 Blender、字体和渲染环境不保证输出文件逐字节相同。
