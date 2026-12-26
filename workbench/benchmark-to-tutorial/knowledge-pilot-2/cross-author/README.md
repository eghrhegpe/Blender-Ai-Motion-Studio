# 原出处未知对照：Jungle Trail 丛林植被

这不是复原整片雨林。完整《Jungle Trail》原始入口固定在 Chromium 145／SwiftShader／作者自带 low 档，240 秒内未出现可用的 `window.__game`；同一机器两次尝试均未产出完整场景截图。为隔离能验证的知识，本实验用原作 `Vegetation._bake`、`_buildSpecies`、`_add`、`update` 和实际风动 GLSL，搭建小型取样台。两种真实植被、18 株；教学脚本设置位置、相机、环境光、材质烘焙尺寸（最高 96 px）、底盘，未复用原作地形、水体、天空、大气及原相机。没有播放或下载音频，无外部资产请求。

原作 [Prasenjit (StarKnightt) · Jungle Trail](https://github.com/StarKnightt/jungle-trail/tree/89820b205d515dbbc1fc084b532d5d7e289ab5b1)，MIT（见 LICENSE.upstream），固定源提交 `89820b205d515dbbc1fc084b532d5d7e289ab5b1`；Three.js r170 固定 npm 依赖，MIT。从原作导入场景模块而非照抄或重新发明植被。渲染器是真实 Chromium WebGL2 / ANGLE + SwiftShader 软件图形实现，不是显卡测速；像素等价结论仅适用于该确定性环境的测试视角。

## 可复现的三个对照

- 删除仓库 43 个 JS 文件中 1,443 个 JavaScript 词法注释，Acorn 比较每个 token 的原词、类型与字节位置。取样台实际加载其中有变化的 11 个模块。GLSL 模板文本内部不改变、HTML 本身未做试验。两次浏览器渲染对账像素；矩阵、颜色、计数、网格属性、索引、两档布局均记录并逐项一致。
- 近远两档沿用相同实例矩阵和颜色。不同档位、叶与木会各占一个记录，槽位计数不能当作植物数。实测代表区块不是手填数据，由近／远基础三角面差最大的配对选择。固定相机后切换远景网格，再复位对照；实际提交面数不是屏幕可见三角面或 GPU 耗时。
- 只将原植被 shader 的 `uTime` 增加 2 秒，冻结世界和相机。用实际 PNG 对账，要求画面变化，真实实例几何和矩阵记录保持完全一致；恢复原值后真实像素差回到 0。这是风动 uniform 的因果对照，不把 CPU 面数等同于 GPU 图像。

## 运行

从本目录执行；依赖 Python Playwright、Pillow、NumPy 和 Chromium。不给浏览器真实网络，也不在原仓写入修改。只保留生成的证据截图，不把原作其他资产或音频打入实验包。

```sh
git clone https://github.com/StarKnightt/jungle-trail original
git -C original checkout --detach 89820b205d515dbbc1fc084b532d5d7e289ab5b1
npm ci --ignore-scripts
node strip.mjs
python run.py --chrome "$CHROME" --module --bake-cap 96 --width 860 --height 510 --stops .04,.96
JUNGLE_CAPTURE=capture-module python make_lesson.py
python test_lesson.py --chrome "$CHROME"
```

交互式文件 `jungle-trail-lesson.html` 可直接离线打开。展示图经 WebP 压缩，逐像素判断使用独立取证原 PNG。用低质量档测试完整原本（当前机器上超时）时，去掉 `--module` 和 `--bake-cap`，其余代码与取样台的结论彼此隔离。
