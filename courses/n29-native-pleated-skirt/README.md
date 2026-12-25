# N29 · SEABREEZE 海风百褶裙

与 N28 海风水手衫配套的原创独立服饰，使用 Arachne 0.4.0 原生 CLI 从空工程构建。16 个单向折返、真实面组双色织带、独立腰头和黄铜双扣。12 次实际原生事务，4 个可编辑部件、1976 个三角面；不是 16 件拼接裙片或正弦波纹代替折返。

[在线看制作过程](https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/n29-native-pleated-skirt/index.html) · [原生可编辑 ARCD](https://raw.githubusercontent.com/eghrhegpe/Blender-Ai-Motion-Studio/653be3db7b917501dfbd9eb26c170712bfa72ab4/course-n29-native-pleated-skirt-V1/final.arcd) · [最终 GLB](https://raw.githubusercontent.com/eghrhegpe/Blender-Ai-Motion-Studio/653be3db7b917501dfbd9eb26c170712bfa72ab4/course-n29-native-pleated-skirt-V1/final.glb) · [真实下摆截面图](https://raw.githubusercontent.com/eghrhegpe/Blender-Ai-Motion-Studio/653be3db7b917501dfbd9eb26c170712bfa72ab4/course-n29-native-pleated-skirt-V1/hem-section-proof.png)

## 制作与复现

- `create_skirt.py` 与 `n29-native-pleated-skirt_build.py` 字节相同；后者绑定课程。保留实际执行文件名和三个辅助文件。
- `design.json` 记录原始参数；`validate_skirt.py` 读取实际导出的 GLB，验证网格和截面；`plot_hem_section.py` 可复现截面示意。
- `events.json` / `timeline.json` / `n29-native-pleated-skirt.json` 是现有程序化课程契约，包含源、实际事务、捕获状态与影片的哈希。额外的 nativeEvidence 是实测记录，现有契约绑定事件文件本身，不代替运行时和 ARCD 独立字节校验。对应原始比较、捕获、影片和浏览器报告同目录保存。

使用官方 Linux Arachne 0.4.0 resources（runtime commit `9b5084f59ce06e45e129710192a976996c4f2f61`）。从仓库根运行，输出目录必须不存在：

```sh
python courses/n29-native-pleated-skirt/create_skirt.py --runtime /path/to/arachne/resources --out /path/to/new-output
python courses/n29-native-pleated-skirt/validate_skirt.py /path/to/new-output
```

原生建模与检查点 4.00 秒，实际修改 1.40 秒，含原生六视图共 5.13 秒（单次本地实测）。最终工程的 13 个前缀（含空状态）逐一与建模时保存 GLB 字节一致；12 个实际状态均捕获，13.25 秒/318 编码帧/24fps。没有原始用户键鼠录制、角色绑定或自动 GUI 跟练声明。

## 验收与边界

11 层真实裙身截面各有 16 处反向折返；四部件内部以 1 µm 位置焊接分析，退化面、非流形共享边、同向共享边为零。裙身上下各一个 64 点开口边界环；腰头独立覆盖裙身上缘，70 个裙身截面及 25 个重叠截面采样无相交，最小重叠间隙 3.228 mm。扣脚与薄衣片外侧采样无穿透但亚毫米间隙，并非物理缝合。不是人体适配、全局连续碰撞或布料模拟验证。第一次四边面变形被原生拒绝；第二版三角化后成功但腰头有显著扭曲；最终版保持连续折返并分离腰头。高角度预览因背面剔除出现误导性轮廓，正式成片采用低角度，不改原网格。

- ARCD SHA-256: `90d47a08841eaf016744528b7fc9c21b33776272f6e202b4c9c97282c65c522d`
- GLB SHA-256: `27329197614e597d911db32dcd67de8df7af0afbee4cc3e17b0e6e74c6b311d3`
- 主影片 SHA-256: `a8ee7d375904f3b20ccde70a21060f038dab452f5ffddaa2840c46ba04d57db3`
- 源码 SHA-256: `58f5b7a536d979ee11cbc17106a3cd5cc790ce65f1df565194a79850374a7ee5`
