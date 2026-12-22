BRIDGE / orientation_conflicts 可行性 spike（2026-12-22）

- spike.py            主场景 + bmesh/operator 对照 + 静默失败矩阵（S1–S13），输出见 spike.log
- handle.py           决定性验证：U 形杯把（手臂末端转回面对杯壁）默认参数桥接
- pairing.py          16 种配对枚举：证明不可定向取决于几何配对而非「同向必错」
- orient.py / verdict.py / clean*.py / addendum.py / normals_debug.py  定位过程留档

结论：BRIDGE 可行；bmesh.ops.bridge_loops 不校验可定向性，引擎需自行校验
（已落到 engine/mesh_ops.py 的 BRIDGE 与 engine/topology_math.py 的 orientation_conflicts）。
