# N30 · SEABREEZE 海风水手领巾

与 N28 海风水手衫及 N29 海风百褶裙配套的第三件独立原创服饰。使用官方 Arachne 0.4.0 原生 CLI 从空工程构建：V 形颈后肩带、前侧叠压的两条垂尾、中央束套与暖金小扣，真实变宽、弯折、截面扭转和面组双色织边。20 次实际原生事务、5 个可编辑部件、1440 三角面。

[在线看制作过程](https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/n30-native-neckerchief/index.html) · [原生可编辑 ARCD](https://raw.githubusercontent.com/eghrhegpe/Blender-Ai-Motion-Studio/f0107d767e19c77cef3258f939e3c183d0381f75/course-n30-native-neckerchief-V1/final.arcd) · [最终 GLB](https://raw.githubusercontent.com/eghrhegpe/Blender-Ai-Motion-Studio/f0107d767e19c77cef3258f939e3c183d0381f75/course-n30-native-neckerchief-V1/final.glb) · [原生视图](https://raw.githubusercontent.com/eghrhegpe/Blender-Ai-Motion-Studio/f0107d767e19c77cef3258f939e3c183d0381f75/course-n30-native-neckerchief-V1/hero.png) · [真实截面证据图](https://raw.githubusercontent.com/eghrhegpe/Blender-Ai-Motion-Studio/f0107d767e19c77cef3258f939e3c183d0381f75/course-n30-native-neckerchief-V1/section-proof.png)

## 制作与复现

- `create_neckerchief.py` 与 `n30-native-neckerchief_build.py` 字节相同；后者绑定课程，前者保留实际执行时文件名；三个原生辅助文件同目录保存。
- `design.json` 保存截面和设计参数；`validate_neckerchief.py` 读取实际最终/中间 GLB 比对拓扑、宽度与扭转；验收需 NumPy；`plot_neckerchief_sections.py` 可复现实际网格的截面证据图（另需 Pillow 和 DejaVu Sans 字体）。
- `events.json`、`timeline.json`、本课课程 JSON 复用现有源绑定契约。实际作者报告、几何检查、前缀比较、原生捕获、影片及浏览器验收记录同目录保存。事件的 `nativeEvidence` 是独立原生实测记录；现有课件契约绑定事件文件本身，并不自动核验 ARCD 或运行时。
- 参考 [三种学习入口与证据边界](../../docs/SITE.md#三种学习入口与证据边界) 和 [作品制作与发布规范](../../docs/RELEASE-CI.md#作品制作与发布规范)：本课是查看制作过程，而非快捷键跟练。

使用官方 Linux Arachne 0.4.0 resources（runtime commit `9b5084f59ce06e45e129710192a976996c4f2f61`）。从仓库根目录运行，输出目录必须不存在：

```sh
python courses/n30-native-neckerchief/create_neckerchief.py --runtime /path/to/arachne/resources --out /path/to/new-output
python courses/n30-native-neckerchief/validate_neckerchief.py /path/to/new-output
python courses/n30-native-neckerchief/plot_neckerchief_sections.py /path/to/new-output
```

原生建模与检查点 16.40 秒、实际修改 4.23 秒、含原生视图共 18.06 秒（单次本地实测）。最终工程的 21 个前缀（含空状态）逐一与建模时保存 GLB 字节一致；20 个实际状态均捕获，21.375 秒/513 编码帧/24fps；固定安全裁切放大 1.304 倍，全状态不裁掉原生模型；逐步解码首帧最大 RGB8 缩略平均误差 0.86。后生成影像来自存档前缀复现，并非原始用户键鼠录制、角色绑定或自动 GUI 跟练。

## 验收与边界

- 独立肩带 19 个截面（宽 12–130 mm、相对截面扭转最大 30°）；左右垂尾各 7 个截面（宽约 5–55/56 mm，扭转最大 32°/30°）。
- 1 µm 位置焊接分析：五部件零退化面、零非流形共享边、零同向共享边；中央束套保留两圈 32 点边界。真实几何测量表明三带无非共面自交；全部部件对的非共面三角边命中最终为 0。
- 两垂尾 49 个采样截面正面投影相叠，最大重叠约 23.20 mm，保守深度间隙不小于 18.25 mm；暖金扣外侧 344 个采样点间隙 0.49–6.07 mm。
- V3 束套与三带跨部件非共面相交三角对 125，V4 减为 32，V5 降到 0。保留复杂叠层与分件形状，不把抽样间距或非共面边命中当成完备自交证明。束套存在真实间隙，非物理打结、缝合或穿戴适配；不含角色权重、布料模拟及连续碰撞验证。

- ARCD SHA-256: `99356d44765398e4105f2d3166ab96584cc13b815526c02f75f77b10f6f534e7`
- GLB SHA-256: `4b7f8f427bf17a657d3378b14c280d0de8cc93760f51c2103db4bbc2ffdc1b14`
- 主影片 SHA-256: `25eba2f897e9fadfa2d4731cede14309dcaa3591ec0b591ea060fafeae9bbbdf`
- 源码 SHA-256: `1a6ab4d7850bdf30fd6d1a0409329df1bd3c14b85c3e0872a51399d8c6ada856`
