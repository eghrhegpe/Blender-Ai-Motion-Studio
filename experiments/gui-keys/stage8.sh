#!/bin/sh
# 跑到第 8 步（内插 + 抬 6°），保存 stage8.blend（编辑模式、顶面选中）
D=:126; export DISPLAY=$D
R=/tmp/gk2/p1; A=/tmp/gk2/a1; rm -rf $R $A; mkdir -p $R $A
setsid Xvfb $D -screen 0 1440x900x24 >/tmp/gk2/x1.log 2>&1 & XP=$!
sleep 2
setsid openbox >/tmp/gk2/w1.log 2>&1 &
sleep 1
MARK=$R ACK=$A OUT=/tmp/gk2/stage8.json SAVE_TO=/tmp/gk2/stage8.blend \
  setsid /home/user/blender-5.2.5-linux-x64/blender --factory-startup --python /tmp/gk2/probe.py \
  >/tmp/gk2/p1.log 2>&1 & BP=$!
sleep 8
step() { touch $R/$1; i=0; while [ ! -f $A/ack-$1 ]; do sleep 0.1; i=$((i+1)); [ $i -gt 120 ] && break; done; }

xdotool mousemove 592 470; xdotool key Escape; sleep 0.9; step 00
xdotool key F3; sleep 0.9
xdotool type --delay 60 "Add Cylinder"; sleep 0.8
xdotool key Return; sleep 1.4
xdotool key F9; sleep 1.3
xdotool mousemove 812 526; xdotool click 1; sleep 0.6
xdotool type --delay 70 "6"; sleep 0.5
xdotool key Return; sleep 0.8; xdotool key Escape; sleep 0.5; step 01
xdotool mousemove 592 470; xdotool key s; sleep 0.5
xdotool type --delay 70 "0.045"; sleep 0.4; xdotool key Return; sleep 1.0; step 02
xdotool key ctrl+a; sleep 0.7
xdotool key Down; xdotool key Down; xdotool key Down; xdotool key Return; sleep 1.0; step 03
xdotool key g; sleep 0.35; xdotool key z; sleep 0.35
xdotool type --delay 70 "0.045"; sleep 0.35; xdotool key Return; sleep 0.9; step 04
xdotool key Tab; sleep 0.9; step 05
xdotool key 3; sleep 0.4; xdotool key a; sleep 0.4
xdotool key KP_Decimal; sleep 1.0; xdotool key KP_7; sleep 0.8
xdotool key alt+a; sleep 0.5; xdotool keyup alt control shift 2>/dev/null; sleep 0.3
xdotool mousemove 592 470; sleep 0.3; xdotool click 1; sleep 0.9; step 06
xdotool key i; sleep 0.5; xdotool type --delay 70 "0.004"; sleep 0.4
xdotool key Return; sleep 0.9; step 07
xdotool key r; sleep 0.8; xdotool key x; sleep 0.8
xdotool type --delay 70 "6"; sleep 0.35; xdotool key Return; sleep 0.9; step 08
touch $R/END
i=0; while kill -0 $BP 2>/dev/null; do sleep 0.5; i=$((i+1)); [ $i -gt 60 ] && break; done
kill $XP 2>/dev/null; pkill -f "Xvfb :126" 2>/dev/null; pkill -f "openbox" 2>/dev/null
