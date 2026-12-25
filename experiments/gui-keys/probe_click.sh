#!/bin/sh
D=:86
export DISPLAY=$D
rm -f /tmp/gui_probe/c_*.png
setsid Xvfb $D -screen 0 1440x900x24 >/tmp/gui_probe/x86b.log 2>&1 &
sleep 2
setsid openbox >/tmp/gui_probe/w86b.log 2>&1 &
sleep 1
setsid /home/user/blender-5.2.5-linux-x64/blender --factory-startup --python "$(dirname "$0")"/gui_add_dump.py >/tmp/gui_probe/probe_click.log 2>&1 &
sleep 7
xdotool mousemove 592 470
xdotool key Escape
sleep 1.0
xdotool key F3
sleep 1.0
xdotool type --delay 70 "Add Cylinder"
sleep 0.8
xdotool key Return
sleep 1.2
xdotool key F9
sleep 1.2
import -window root /tmp/gui_probe/c_before.png
xdotool mousemove 816 481
sleep 0.2
xdotool click 1
sleep 0.5
import -window root /tmp/gui_probe/c_after.png
sleep 1
xdotool mousemove 900 620
sleep 0.3
import -window root /tmp/gui_probe/c_away.png
