p = 'workbench/mug-v2/make_steps.py'
s = open(p, encoding='utf-8').read()
reps = [
    ('row(ch1, "CUT 5", "沿高度环切五刀，分出七层控制环"', 'row(ch1, "CUT 5", "沿高度环切五刀"'),
    ('row(ch1, "S 0.86", "收杯底到 0.86：底部收、杯口放，杯身才有腰势")', 'row(ch1, "S 0.86", "收杯底到 0.86")'),
    ('row(ch1, "FACE", "回到默认视角，选中杯口顶面", normal="+Z", near=[0, 0, 1], view=[22, 20])\nrow(ch1, "S 1.01", "杯口外放到 1.01，做出轻微外倾")',
     'row(ch1, "FACE", "回到默认视角", normal="+Z", near=[0, 0, 1], view=[22, 20])\nrow(ch1, "S 1.01", "杯口外放到 1.01")'),
    ('''for z, s, title in [
    (0.333, 0.955, "下腹环收到 0.955"),
    (0.667, 0.985, "中下环收到 0.985"),
    (1.000, 0.995, "腰环收到 0.995"),
]:
    near = [round(0.995 / 1.01, 4), round(0.0975 / 1.01, 4), round(z - 1, 4)]
    row(ch1, "LOOP", "按 Alt 点选 z≈%.2f 的整圈环线" % z, near=near, expect={"edges": 32})''',
     '''for z, s, title, ring in [
    (0.333, 0.955, "下腹环收到 0.955", "下腹"),
    (0.667, 0.985, "中下环收到 0.985", "中下"),
    (1.000, 0.995, "腰环收到 0.995", "腰"),
]:
    near = [round(0.995 / 1.01, 4), round(0.0975 / 1.01, 4), round(z - 1, 4)]
    row(ch1, "LOOP", "Alt 选%s环线" % ring, near=near, expect={"edges": 32})'''),
    ('row(ch1, "BOUNDARY", "保留杯底面的整圈边界边")', 'row(ch1, "BOUNDARY", "保留杯底整圈边界边")'),
    ('row(ch1, "FACE", "回到默认视角，选中杯口顶面", normal="+Z", near=[0, 0, 1], view=[22, 20])',
     'row(ch1, "FACE", "回到默认视角", normal="+Z", near=[0, 0, 1], view=[22, 20])'),
    ('row(ch2, "I 0.085", "内插 0.085：先定杯口壁厚")', 'row(ch2, "I 0.085", "内插 0.085 定壁厚")'),
    ('row(ch2, "E Z -1.74", "沿 -Z 挤出杯腔，保留 0.26 m 底厚")', 'row(ch2, "E Z -1.74", "沿 -Z 挤出杯腔")'),
    ('row(ch2, "BOUNDARY", "保留杯腔内底的整圈边界边")', 'row(ch2, "BOUNDARY", "保留内底整圈边界边")'),
    ('row(ch3, "DELETE_FACE", "删掉下层两片，留出六边洞口",)', 'row(ch3, "DELETE_FACE", "删两片，留六边洞口",)'),
    ('row(ch3, "E X 0.29", "沿 +X 挤出杯把根部 0.29 m",)', 'row(ch3, "E X 0.29", "沿 +X 挤出杯把根部",)'),
    ('"端面向下转 %g°（第 %d/8 段）" % (THETA, k)', '"端面下转 %g°（%d/8）" % (THETA, k)'),
    ('"沿新的法线向下挤出 %.2f m" % L', '"沿新法线挤出 %.2f m" % L'),
    ('"沿新的法线折回挤出 %.2f m" % L', '"沿新法线折回 %.2f m" % L'),
    ('"沿新法线挤出：先走 X 分量"', '"沿新法线挤出 X 分量"'),
    ('"再移动 Z 分量，拼出整段 %.2f m 位移" % L', '"再移 Z 补足 %.2f m" % L'),
    ('row(ch4, "DELETE_FACE", "删掉杯把末端封口，留下六边边界环",)', 'row(ch4, "DELETE_FACE", "删掉杯把末端封口",)'),
    ('row(ch4, "EDGE", "Shift 加选杯把末端与杯壁洞口两条六边环"', 'row(ch4, "EDGE", "Shift 加选两条六边环"'),
    ('row(ch4, "BRIDGE", "桥接循环边，把杯把接回杯壁",', 'row(ch4, "BRIDGE", "桥接循环边",'),
    ('row(ch4, "EXIT", "回到物体模式检查控制笼")', 'row(ch4, "EXIT", "回到物体模式")'),
    ('"title": "起形：三十二边杯身与七层圆润轮廓"', '"title": "起形：圆润杯身"'),
    ('"title": "挖出杯腔：壁厚与圆润内底"', '"title": "挖腔：壁厚与内底"'),
    ('"title": "杯把：八段圆弧从杯壁长出来"', '"title": "杯把：八段圆弧"'),
    ('"title": "桥接：把杯把接回杯壁"', '"title": "桥接：接回杯壁"'),
    ('"title": "细分与造型验收：不只是拓扑合格"', '"title": "验收：细分与造型"'),
]
for a, b in reps:
    assert a in s, a
    s = s.replace(a, b)
open(p, 'w', encoding='utf-8').write(s)
print('patched', len(reps))
