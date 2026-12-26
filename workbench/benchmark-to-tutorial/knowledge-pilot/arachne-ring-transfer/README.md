# 独立 Arachne 圆环参数练习
借鉴 Opus 观星球中同一参数构造、轴向宽度和径向厚度分别控制、各环独立定向的知识，重新设计三环练习，不复制原作尺寸、刻度、纹饰或光影。不是原作品的重建，不是模型的独立盲学评估，也不是动画或机械装配验证。
 
使用 Arachne 0.4.0 官方 Linux CLI (source commit 33470d940a1320e71ec06b82cf1d9b911e504a4d) 的离线部件源稿模式：
 
    python make_rings.py /path/to/arachne fresh_output
    python verify.py fresh_output
 
依次添加环并单独设置旋转，每环保存一个独立可打开的 ARCD。这里保存的是参数部件源稿构建后的三份原生存档，不声称提供 GUI 历史或任意事务重放。
 
verify.py 从实际 ARCD 中提取 GLB typed array，逐个检查内外顶点半径、Y 向厚度、实际世界旋转、面积和材料；对旧环三角索引和顶点字节、旋转、材质状态对账。最小原点到三角面距离与最大顶点半径给出不同环壳之间的保守净隙（不是机械支轴或摩擦容差）。
 
可用与 cross-author 锁定相同的 Three.js r180 和 Chromium 复现实际 GLB 画面；先从最后一份存档抽出 GLB：
 
    unzip -p fresh_output/after-3.arcd registration/model.glb > fresh_output/rings.glb
    python render.py fresh_output /path/to/chrome-headless-shell /path/to/three
 
只做静态参考练习，不加到课程发布清单。
