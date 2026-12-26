#!/bin/sh
# 从 stage8.blend 续跑第 9-12 步，第 9 步改用课程新教法 E → Esc → G → Z → 值
D=:126; export DISPLAY=$D
pkill -f "Xvfb $D" 2>/dev/null; sleep 0.5
setsid Xvfb $D -screen 0 1440x900x24 >/tmp/gk2/x3.log 2>&1 &
sleep 2
setsid openbox >/tmp/gk2/w3.log 2>&1 &
sleep 1
R=/tmp/gk2/p3; A=/tmp/gk2/a3; rm -rf $R $A; mkdir -p $R $A
rm -f /tmp/gk2/final.blend
MARK=$R ACK=$A OUT=/tmp/gk2/course2.json SAVE_TO=/tmp/gk2/final.blend LOAD=/tmp/gk2/stage8.blend \
  setsid /home/user/blender-5.2.5-linux-x64/blender --python /tmp/gk2/probe.py >/tmp/gk2/p3.log 2>&1 &
BP=$!
sleep 6
step() { touch $R/$1; i=0; while [ ! -f $A/ack-$1 ]; do sleep 0.1; i=$((i+1)); [ $i -gt 120 ] && break; done; }
xdotool mousemove 592 470; sleep 0.8
step 08b-载入
# 9 挤出：E → Esc → G → Z → -0.075 → Enter
xdotool key e; sleep 0.8
xdotool key Escape; sleep 0.7
xdotool key g; sleep 0.4
xdotool key z; sleep 0.4
xdotool type --delay 70 -- "-0.075"; sleep 0.4
xdotool key Return; sleep 1.1
step 09-挤出
# 10-11 全选倒角
xdotool key a; sleep 0.4
xdotool key ctrl+b; sleep 1.1
xdotool type --delay 70 "0.0012"; sleep 0.5
xdotool key s; sleep 0.5
xdotool type --delay 70 "2"; sleep 0.4
xdotool key Return; sleep 1.5
step 10-倒角
# 12 回物体模式
xdotool key Tab; sleep 1.0
import -window root /tmp/gk2/final_cup.png 2>/dev/null
step 11-物体模式
touch $R/END
i=0; while kill -0 $BP 2>/dev/null; do sleep 0.5; i=$((i+1)); [ $i -gt 80 ] && break; done
pkill -f "Xvfb $D" 2>/dev/null
