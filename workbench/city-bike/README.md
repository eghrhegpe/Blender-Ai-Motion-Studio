# KAZE · 低跨城市自行车

[可编辑模型](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/city-bike-kaze.blend) · [产品图](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/city-bike-kaze.png) · [滚动预览](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/city-bike-roll.mp4)

下载链接指向已归档的真实成果，不再随 Git checkout 下载。四个工程都可在 Blender 4.3.2 里按以下顺序从源码重建（以下命令在本目录执行，只生成工程，不渲染）：

```sh
blender -b --factory-startup --python-exit-code 1 -P build.py -- --no-render
blender -b kaze.blend --python-exit-code 1 -P ride.py
blender -b ride.blend --python-exit-code 1 -P rider.py
blender -b rider.blend --python-exit-code 1 -P street.py
```

运行下文的检查与拍摄入口即可再生成预览。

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

## [停车转向](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/city-bike-steer.mp4)

第 97–193 帧保持停车。选择 Travel，在自定义属性中编辑 steering_deg 的关键帧。第 121 帧为 +30°，169 帧为 −30°，193 帧回正。车把、前叉、前轮、挡泥板、藤篮和前灯绕头管轴转动。后刹车线用 Hook 带动手柄端三个控制点，车架端保持固定。车架绕后轴小幅俯仰以补偿前胎接地高度，公式仅适合当前轮胎和角度范围。

check.py 逐帧检查前部装配变换和轮胎最低顶点，另每 8 帧检测前胎、前挡泥板与下管、跨管和座管的表面相交。未验证所有附件间隙、轮胎侧滑或骑行平衡。

## [连续 S 弯](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/city-bike-ride.mp4)

[ride.blend](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/city-bike-ride.blend) 是独立的 24 fps 动作文件。播放第 1–145 帧，先向左压弯，再向右回正。跟拍相机保持朝向，虚线固定在地面。修改 ride.py 的速度、转向曲线后从原始 kaze.blend 重建，避免只改转角造成轨迹与车轮不同步。

```sh
blender -b kaze.blend --python-exit-code 1 -P ride.py
OPENBLAS_NUM_THREADS=1 blender -b ride.blend --python-exit-code 1 -P check_ride.py
blender -b ride.blend --python-exit-code 1 -P preview.py -- --ride
```

后轮名义滚动速度 2.6 m/s。以准稳态倾角近似侧倾，每帧分四步，根据轮胎截面求最低点并迭代修正车架俯仰。用前后接触点的水平速度约束求偏航、平移和前轮转角，曲柄跟随后轮。关键帧保存到车身、俯仰节点与相机，可脱离脚本播放。

Blender 4.3.2 重读后，按整数帧轮心折线累计，前轮约 15.75 m，后轮约 15.51 m。两轮最低网格顶点距地面绝对误差均小于 0.025 mm。对内侧 143 个采样时刻用相邻帧位姿估算胎面最低点水平位移残差，峰值约 0.32 mm/帧。该估计受网格离散和差分精度影响。未模拟骑手、轮胎受力变形或动态平衡。

## [Sora 骑行跟拍](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/city-bike-rider.mp4)

[可编辑场景](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/city-bike-rider.blend) 在原 S 弯动作上增加原创分件骑手。头盔、外套、手套与运动鞋都在 Sora 集合。播放第 1–145 帧，视频取前 144 帧，24 fps。没有使用外部角色网格或人体数据。

```sh
blender -b ride.blend --python-exit-code 1 -P rider.py
blender -b rider.blend --python-exit-code 1 -P check_rider.py
blender -b rider.blend --python-exit-code 1 -P check_contacts.py
blender -b rider.blend --python-exit-code 1 -P preview.py -- --ride --rider
```

骨盆跟随车架，手套和鞋分别跟随转向节点与踏板。在车架局部坐标中，以肩到腕、髋到踝的距离和固定肢段长度求解肘膝位置。弯曲方向由参考向量投影到垂直于目标方向的平面确定。姿态烘焙到各段父对象的位置和四元数关键帧，修改车把、曲柄或骑行轨迹后需重新生成。转头和上身倾斜为预设动作。

验收覆盖整数帧的关节闭合、预设握把中心、踏板上沿与鞍座定位点。定位误差不代表手指抓握或软组织接触精度。尚未做全身碰撞、蒙皮变形、既有角色重定向或骑手受力仿真。

### 骑手接触复查

双脚沿踏板各外移 17 mm，调整髋部与膝盖弯曲方向。手套在握把局部坐标中排列，手指以曲线绕握把弯曲。check_contacts.py 对 145 个整数帧的骑手与 KAZE 网格、曲线求值，先用包围盒筛选，再用 BVH 查三角面相交。仅允许鞋底与踏板橡胶条接触，另由 check_rider.py 验证四根橡胶条最高点与鞋底平面的偏差小于 0.01 mm。此版本实测最大偏差 0.00023 mm。

表面检测不能排除完全包含、帧间穿插或骑手自身碰撞。手套与鞍座的位置仍由造型和参考点控制，未验证接触压力或软组织形变。

## [秋日归途 · 住宅街跟拍](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/city-bike-street.mp4)

打开 [street.blend](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/city-bike-street.blend) 从相机视图播放。沿用 rider.blend 的骑手和车辆动作，街道沿 S 弯起终点连线铺设。镜头从前侧移向后侧。道路、住宅、庭院和公用设施分别在 01–04 集合内。住宅是外景布置，镜头一侧留空。复制物件共享基础网格，单独编辑形状前可先将网格设为单用户。

在本目录以 Blender 4.3.2 运行

```sh
blender -b rider.blend --python-exit-code 1 -P street.py
blender -b street.blend --python-exit-code 1 -P check_street.py -P check_rider.py
blender -b street.blend --python-exit-code 1 -P film.py
blender -b street.blend --python-exit-code 1 -P sunset.py
mogrify -selective-blur 2x1+16% sunset.png
```

视频是 Workbench 材质色与投影，960 × 540，24 fps，导出第 1–144 帧。[第 38 帧夕阳静帧](https://github.com/eghrhegpe/Blender-Ai-Motion-Studio/releases/download/workbench-generated-817cbd3/city-bike-sunset.png) 使用 Cycles 并用 ImageMagick 轻度降噪，光照和材质外观会有差异。没有音轨。

检查覆盖第 1–145 帧。两个轮心至路缘内沿最小横向距离 0.922 m。相机到头盔顶、鞍座定位点、两轮轴心与轴心下方 310 mm 处的六条射线均未碰到环境网格；这些点距最近画面边缘至少为对应宽或高的 11.2%。这项检查不覆盖全部轮廓或帧间运动。
