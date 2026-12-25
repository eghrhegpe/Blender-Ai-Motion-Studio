#!/bin/sh
D=:107
export DISPLAY=$D
setsid Xvfb $D -screen 0 1440x900x24 >/tmp/gk/x107.log 2>&1 &
sleep 2
setsid openbox >/tmp/gk/w107.log 2>&1 &
sleep 1
cat > /tmp/gk/empty.py <<'PY'
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
PY
setsid /home/user/blender-5.2.5-linux-x64/blender --factory-startup --enable-event-simulate --python /tmp/gk/empty.py >/tmp/gk/flagtest.log 2>&1 &
sleep 8
xdotool mousemove 592 470
xdotool key Escape
sleep 1.0
import -window root /tmp/gk/esc_withflag.png
xdotool key F3
sleep 1.2
import -window root /tmp/gk/f3_withflag.png
xdotool type --delay 60 "cube"
sleep 1
import -window root /tmp/gk/f3_withflag2.png
