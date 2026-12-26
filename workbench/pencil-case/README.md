# NAGI · 夕凪

Blender 4.3.2。打开 Nagi.blend，时间轴 1 闭合、25 开 65°、41–51 开 105°、91 合上。移动 NAGI 根对象可以整体摆放。调整 Lid 空对象的局部 X 旋转可改开度，已有动画时需更新关键帧。场景 1 BU = 1 mm，转入米制场景时按单位换算。以题给金属文具盒的分体壳、接缝及后铰链为参照，尺寸自行设计。

在本目录运行 `blender -b --factory-startup --python-exit-code 1 -P build.py` 重建。record.json 按实际创建顺序记录轮廓点数、环数、面数、非流形边数、对象类型、父级、局部位置和倒角，以及逐帧相交列表。具体坐标和材质见脚本。没有录制鼠标输入。

- 194 × 74 × 23 mm 外壳（不计附件），R10，壁厚和底厚 1.2 mm。四环放样，内外底独立封面，口沿连接，壳口留 0.4 mm 缝。内铺 1 mm 衬垫，五支独立配色六角铅笔。
- 后沿 X 轴穿过 (0,40,16) mm，两组三节套筒，节间距 0.4 mm，孔半径 1.1 mm，轴半径 0.95 mm。中节及其连接片随盖旋转。静态装配展示，未模拟摩擦、卡扣和重力。
- 对 91 个整数帧逐一取修改器求值后的几何，用 BVH 检查盖组与固定网格的三角面交叉。未覆盖帧间、完全包容、同组接触。首轮另查尾箍下缘 1.7 mm，衬面 2.2 mm，尾箍半径由 4.5 改为 4 mm，橡皮改为 3.95 mm。

## 可复现的能力边界

Arachne 98fadbc 的 workbench/console/primitive-model.mjs 中调用 primitiveGlb('cylinder')，Node 24.22.3 在 paint-tools.mjs 报缺少 Rust 工作台工具。本机无 cargo，采用 Blender 原生锥体和环形放样。

在仓库根目录做过以下独立编译观察。参数沿用课程米制，未做按键回放，也没有自动将放样转换成内插和挤出。

```sh
python - courses/hex-cup-v2/hex-cup-v2.json <<'PY'
import engine.scene as scene
for cmd in ['FACE','EDGE','LOOP','I 0.0012','E Z -0.0146','BEVEL 0.00038 4','SEP','R X -65']:
    print(cmd, scene.compile_step(dict(cmd=cmd,title='probe'),0)['keys'])
PY
```

八项均有键帽。R X -65 只提示 R → X → -65 → Enter。复现时从第 1 帧选中 Lid 以自身原点旋转，比较直接选中 Canopy 绕自身原点旋转。检查后沿轴心应保持静止，前沿应抬起。两种选择会造成不同结果。教学时需说明活动对象、轴心和变换方向；这条观察仅涉及独立键帽输出。41.png、25.png、1.png 为资产渲染。
