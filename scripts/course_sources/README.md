# 从固定 GitHub 提交生成源码跟练包

仓库根目录执行。当前适配器需要 Python 3.10+、Playwright Python 包、Chromium（/usr/bin/chromium）、Node.js 与 npm。测试环境为 Linux 和 Node.js 24。

```sh
python studio.py import-source opus-atelier
python studio.py import-source opus-atelier --offline
python studio.py import-source opus-park
```

首次运行下载清单内的模块（画室 14 个，乐园 4 个），按文件校验 SHA-256。GitHub 原始文件服务不可用时尝试清单内的 Git blob。每次在临时目录运行锁定依赖的 npm ci，禁用安装脚本。浏览器在离线模式中由 Playwright 提供本地模块。离线重建需要保留 build/<课程名>/source/ 下的源码及 npm 缓存。未命中或校验失败会中止。

命令末行输出 releases/source-lessons/<课程名>/摘要/index.html。可复制整个摘要目录离线使用。course.json 提供课程页面的导航、步骤和源码范围，source.json 保留来源与指纹，checksums.json 记录文件摘要，目录名为该清单的 SHA-256。相同输出复用目录，不覆盖既有版本。浏览器或图形驱动差异可能导致图片摘要变化。

已接入[已审阅的秋庭画室提交](opus-atelier.json)和[对应适配器](../../workbench/benchmark-to-tutorial/atelier/opus/)。第二个样本是[晴空水上乐园](opus-park.json)的[体素小模型](../../workbench/benchmark-to-tutorial/park/)，运行家具、泳圈与皮筏、机械件三节。命令不接受任意 URL 或执行仓库安装脚本。新增作品前要审核源码、第三方素材授权、依赖以及适配器的观察点和署名链接。验证摘要只证明输入匹配。

源码页使用 source-viewer-v1 导航格式，不能作为 Blender 按键课程回放。当前生成本地实验包，不写正式 releases.index.json、不上传到 Pages 或 GitHub Release。

### 变体练习

导入时，画室和乐园共用 [practice.py](practice.py) 在目录页生成练习。展开源码可离线阅读节选，行号链接跳到固定提交。先预测参数变化，再展开参考答案。观星球和水轮标明对应步骤，天窗属于同一作品的建筑源码拓展，室内图册未演示它。

每页的 `course.json → pages[].practice` 保存文件、SHA-256、行号与节选，以及参数、推导、题目、答案和数值结果。step 从 1 开始，拓展题为 null。三个提取器针对已审核的写法，匹配不到关键公式时中止生成。题目与讲解模板由 BAMS 编写，数值从源码计算。答案没有重渲染变体，不验证整个场景复位、屋面碰撞或取整后的体素接触。
