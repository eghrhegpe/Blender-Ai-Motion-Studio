椅腿镜像与关联复制 spike（2026-12-22）

记录 courses/chair/chair.json 从「四次 Shift+D 复制四条腿」改为
「一条腿 + 镜像修改器 + Alt+D 关联复制」时的实测几何事实。
全部数字来自 Blender 5.2.3 LTS 的求值网格，不是推算。

脚本
  probe_blend.py      打开 model.blend，导出每个物体的包围盒/位置/修改器
  probe_legs.py        只看椅腿：位置、尺寸、物体空间 X 对称性
  probe_options.py    两种做法对照：不焊接镜像 vs 焊接后 Alt+D
  probe_shared.py     三条腿是否共用同一份 mesh、是否各带 MIRROR
  probe_sync.py        改一条腿网格，验证其余腿是否同步变宽
  unit_linked.py     Alt+D 按键与 hints 行数门禁（不依赖冲突中的模块）
  unit_guard.py     linked 只允许出现在 D 上且必须是布尔的反例

结论
  镜像后一个物体里是 2 条腿（components=2，两条壳不相接）
  三条腿物体共用 1 份 mesh（Cube.001，users=3）
  改一条腿网格后宽度 2.0 -> 3.0，三条同时变
  Shift+D 对照 data is ob.data 为 False，各存一份
  修改器随副本继承：linked 与 full 都带 MIRROR

三个坑
  symmetric 默认按世界 X=0 检查，腿搬到 x=0.8 后必须写 about: [0.8,0,0]，
  否则报 max mirror error 1.6 m
  镜像面是物体自己的 X=0：先把腿摆到角上再镜像会连镜像一起搬错，
  课程因此先在原点镜像、再整体搬运
  MIRROR 0.001 对不相接的立方体不会真焊成 1 个壳，章节契约要写 components: 2

复跑前需要先有一份可用的引擎副本：仓库当前存在未解决的 merge，
engine/scene.py 仍带冲突标记，engine/native_replay.py 会把冲突一起打进回放脚本。
