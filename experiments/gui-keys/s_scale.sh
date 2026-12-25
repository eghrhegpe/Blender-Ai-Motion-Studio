#!/bin/sh
D=:85
export DISPLAY=$D
rm -f /tmp/gui_probe/s3.json /tmp/gui_probe/s3.png
setsid Xvfb $D -screen 0 1440x900x24 >/tmp/gui_probe/x85.log 2>&1 &
sleep 2
setsid openbox >/tmp/gui_probe/w85.log 2>&1 &
sleep 1
setsid /home/user/blender-5.2.5-linux-x64/blender --factory-startup --enable-event-simulate --python /tmp/gui_probe/s3.py >/tmp/gui_probe/s3.log 2>&1 &
sleep 8
import -window root /tmp/gui_probe/s3.png
sleep 3
grep -a "WIN\|AREA\|ESC\|S$\|NUM\|RET\|DUMP\|Error" /tmp/gui_probe/s3.log | head
