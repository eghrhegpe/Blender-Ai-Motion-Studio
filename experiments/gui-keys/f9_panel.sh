#!/bin/sh
D=:83
export DISPLAY=$D
rm -f /tmp/gui_probe/f9b.json /tmp/gui_probe/f9p.png
setsid Xvfb $D -screen 0 1440x900x24 >/tmp/gui_probe/x83.log 2>&1 &
sleep 2
setsid openbox >/tmp/gui_probe/w83.log 2>&1 &
sleep 1
setsid /home/user/blender-5.2.5-linux-x64/blender --factory-startup --enable-event-simulate --python /tmp/gui_probe/f9b.py >/tmp/gui_probe/f9b.log 2>&1 &
sleep 6
import -window root /tmp/gui_probe/f9p.png
sleep 4
cat /tmp/gui_probe/f9b.json 2>/dev/null; grep -a "F9\|TAB\|SIX\|RET\|DUMP" /tmp/gui_probe/f9b.log
