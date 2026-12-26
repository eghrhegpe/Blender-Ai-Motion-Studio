# KAZE · 低跨城市自行车

[可编辑模型](kaze.blend) · [产品图](kaze.png) · [滚动预览](roll.mp4)

在 Blender 4.3.2 打开模型播放 1–97 帧。沿 +X 前进，Z 向上，轮径 670 mm，轴距 1080 mm。直行由 Travel 的局部 X 驱动。两个车轮的局部 Y 角度为位移除以 0.335 m，曲柄角度为其一半，踏板反向抵消曲柄转角。4 秒经过 4.210 m，两轮各转两周。

在此目录运行
```sh
blender -b --factory-startup --python-exit-code 1 -P build.py
blender -b kaze.blend --python-exit-code 1 -P check.py
blender -b kaze.blend --python-exit-code 1 -P preview.py
blender -b kaze.blend --python-exit-code 1 -P preview.py -- --steer
```

产品图使用 Cycles。跟拍视频用 Workbench 每隔一帧取样，地面标线仅用于预览，间距 0.5 m。摄影机与灯光随车移动。检查脚本验证 97 个整数帧的轮心位移、转角、曲柄及踏板姿态，在起始帧检测轮胎和挡泥板与部分固定结构之间的表面相交。未做全车连续碰撞仿真。皮带是静态路径，传动比由驱动器保证，未模拟带面运动、曲线骑行或制动。

## 复用记录

三位子代理分别按[索引](../MODELING.md)制作车轮、车架和藤篮。复用圆柱、倒角、材质、圆角轮廓及 BVH。为轮胎和轮圈编写旋转截面连接，为车座、交错藤编和弧形挡泥板编写局部几何。两轮共享对应零件网格。首次装配查出下管与前胎、前挡泥板相交，四根撑杆接反。修正后复测通过。本机定稿整车生成及视图更新 0.58 秒，产品图 40.36 秒，均不含脚本编写时间。

## [停车转向](steer.mp4)

第 97–193 帧保持停车。选择 Travel，在自定义属性中编辑 steering_deg 的关键帧。第 121 帧为 +30°，169 帧为 −30°，193 帧回正。车把、前叉、前轮、挡泥板、藤篮和前灯绕头管轴转动。后刹车线用 Hook 带动手柄端三个控制点，车架端保持固定。车架绕后轴小幅俯仰以补偿前胎接地高度，公式仅适合当前轮胎和角度范围。

check.py 逐帧检查前部装配变换和轮胎最低顶点，另每 8 帧检测前胎、前挡泥板与下管、跨管和座管的表面相交。未验证所有附件间隙、轮胎侧滑或骑行平衡。

## [连续 S 弯](ride.mp4)

[ride.blend](ride.blend) 是独立的 24 fps 动作文件。播放第 1–145 帧，先向左压弯，再向右回正。跟拍相机保持朝向，虚线固定在地面。修改 ride.py 的速度、转向曲线后从原始 kaze.blend 重建，避免只改转角造成轨迹与车轮不同步。

```sh
blender -b kaze.blend --python-exit-code 1 -P ride.py
OPENBLAS_NUM_THREADS=1 blender -b ride.blend --python-exit-code 1 -P check_ride.py
blender -b ride.blend --python-exit-code 1 -P preview.py -- --ride
```

后轮名义滚动速度 2.6 m/s。以准稳态倾角近似侧倾，每帧分四步，根据轮胎截面求最低点并迭代修正车架俯仰。用前后接触点的水平速度约束求偏航、平移和前轮转角，曲柄跟随后轮。关键帧保存到车身、俯仰节点与相机，可脱离脚本播放。

Blender 4.3.2 重读后，按整数帧轮心折线累计，前轮约 15.75 m，后轮约 15.51 m。两轮最低网格顶点距地面绝对误差均小于 0.025 mm。对内侧 143 个采样时刻用相邻帧位姿估算胎面最低点水平位移残差，峰值约 0.32 mm/帧。该估计受网格离散和差分精度影响。未模拟骑手、轮胎受力变形或动态平衡。
