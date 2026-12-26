#!/bin/sh
# 单一真实键鼠会话跑完 hex-cup 十二步，逐步回执，脚本只读观察
D=:125
export DISPLAY=$D
H=/tmp/gk/ph4; A=/tmp/gk/ack4
rm -rf $H $A; mkdir -p $H $A
rm -f /tmp/gk/course_real2.json /tmp/gk/course_real2.blend
setsid Xvfb $D -screen 0 1440x900x24 >/tmp/gk/x125.log 2>&1 &
sleep 2
setsid openbox >/tmp/gk/w125.log 2>&1 &
sleep 1
setsid /home/user/blender-5.2.5-linux-x64/blender --factory-startup --python /tmp/gk/course_real2.py >/tmp/gk/course_real2.log 2>&1 &
sleep 8
step() { touch $H/$1; i=0; while [ ! -f $A/$1 ]; do sleep 0.1; i=$((i+1)); [ $i -gt 100 ] && break; done; }

xdotool mousemove 592 470
xdotool key Escape
sleep 0.9
step 00-start

# 1 添加六棱柱
xdotool key F3
sleep 0.9
xdotool type --delay 60 "Add Cylinder"
sleep 0.8
xdotool key Return
sleep 1.4
xdotool key F9
sleep 1.3
xdotool mousemove 812 526
xdotool click 1
sleep 0.6
xdotool type --delay 70 "6"
sleep 0.5
xdotool key Return
sleep 0.8
xdotool key Escape
sleep 0.5
step 01-六棱柱

# 2 缩到 0.045
xdotool mousemove 592 470
xdotool key s
sleep 0.5
xdotool type --delay 70 "0.045"
sleep 0.4
xdotool key Return
sleep 1.0
step 02-缩小

# 3 应用缩放
xdotool key ctrl+a
sleep 0.7
xdotool key Down
xdotool key Down
xdotool key Down
xdotool key Return
sleep 1.0
step 03-应用缩放

# 4 落地
xdotool key g
sleep 0.35
xdotool key z
sleep 0.35
xdotool type --delay 70 "0.045"
sleep 0.35
xdotool key Return
sleep 0.9
step 04-落地

# 5 进编辑模式
xdotool key Tab
sleep 0.9
step 05-编辑模式

# 6 选顶面（先全选聚焦再清空，顶视图点中心）
xdotool key 3
sleep 0.4
xdotool key a
sleep 0.4
xdotool key KP_Decimal
sleep 1.0
xdotool key KP_7
sleep 0.8
xdotool key alt+a
sleep 0.5
xdotool keyup alt control shift 2>/dev/null
sleep 0.3
xdotool mousemove 592 470
sleep 0.3
xdotool click 1
sleep 0.9
step 06-选中顶面
import -window root /tmp/gk/cr4_face.png

# 7 内插 4 mm
xdotool key i
sleep 0.5
xdotool type --delay 70 "0.004"
sleep 0.4
xdotool key Return
sleep 0.9
step 07-内插

# 8 抬 6°
xdotool key r
sleep 0.8
xdotool key x
sleep 0.8
xdotool type --delay 70 "6"
sleep 0.35
xdotool key Return
sleep 0.9
step 08-抬面

# 9 向下挤出
xdotool key e
sleep 0.8
xdotool key z
sleep 0.8
xdotool type --delay 70 -- "-0.075"
sleep 0.4
xdotool key Return
sleep 1.0
step 09-挤出

# 10-11 全选倒角
xdotool key a
sleep 0.4
xdotool key ctrl+b
sleep 1.1
xdotool type --delay 70 "0.0012"
sleep 0.5
xdotool key s
sleep 0.5
xdotool type --delay 70 "2"
sleep 0.4
xdotool key Return
sleep 1.4
step 10-倒角

# 12 回物体模式
xdotool key Tab
sleep 1.0
import -window root /tmp/gk/cr4_final.png
step 11-物体模式
touch $H/END
sleep 3
python3 -c "
import json;d=json.load(open('/tmp/gk/course_real2.json'))
for r in d: print(r['tag'], r.get('mode'), 'v',r.get('verts'), 'f',r.get('faces'), 'sel_f',r.get('sel_f'), r.get('dims'), r.get('loc'), r.get('scale'))" 2>/dev/null