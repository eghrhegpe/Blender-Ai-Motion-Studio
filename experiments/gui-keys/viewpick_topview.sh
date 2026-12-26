#!/bin/sh
D=:122
export DISPLAY=$D
H=/tmp/gk/ph3; A=/tmp/gk/ack3
rm -rf $H $A; mkdir -p $H $A
rm -f /tmp/gk/viewpick.json
setsid Xvfb $D -screen 0 1440x900x24 >/tmp/gk/x122.log 2>&1 &
sleep 2
setsid openbox >/tmp/gk/w122.log 2>&1 &
sleep 1
setsid /home/user/blender-5.2.5-linux-x64/blender --factory-startup --python /tmp/gk/viewpick.py >/tmp/gk/viewpick.log 2>&1 &
sleep 7
step() { touch $H/$1; while [ ! -f $A/$1 ]; do sleep 0.1; done; }
xdotool mousemove 592 470
xdotool key Escape
sleep 0.8
step 00-start
xdotool key Tab
sleep 0.9
step 01-tab
xdotool key 3
sleep 0.4
step 02-mode3
xdotool key alt+a
sleep 0.5
step 03-desel
xdotool mousemove 592 470
sleep 0.3
xdotool click 1
sleep 0.9
step 04-click-透视
import -window root /tmp/gk/vp_persp.png
xdotool key a
sleep 0.4
xdotool key KP_Decimal
sleep 1.0
xdotool key KP_7
sleep 0.9
step 05-顶视图全选
xdotool key alt+a
sleep 0.5
step 06-顶视图清空
xdotool click 1
sleep 0.9
step 07-顶视图点击
import -window root /tmp/gk/vp_top.png
touch $H/END
sleep 3
python3 -c "
import json;d=json.load(open('/tmp/gk/viewpick.json'))
for r in d: print(r)" 2>/dev/null
