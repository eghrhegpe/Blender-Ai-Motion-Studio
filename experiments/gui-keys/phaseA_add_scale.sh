#!/bin/sh
D=:111
export DISPLAY=$D
rm -f /tmp/gk/phaseA.json /tmp/gk/phaseA.blend /tmp/gk/endA /tmp/gk/pa_*.png
setsid Xvfb $D -screen 0 1440x900x24 >/tmp/gk/x111.log 2>&1 &
sleep 2
setsid openbox >/tmp/gk/w111.log 2>&1 &
sleep 1
setsid /home/user/blender-5.2.5-linux-x64/blender --factory-startup --python /tmp/gk/phaseA.py >/tmp/gk/phaseA.log 2>&1 &
sleep 8
xdotool mousemove 592 470
xdotool key Escape
sleep 1.0
xdotool key F3
sleep 1.0
xdotool type --delay 60 "Add Cylinder"
sleep 0.8
xdotool key Return
sleep 1.6
xdotool key F9
sleep 1.4
xdotool mousemove 812 526
xdotool click 1
sleep 0.7
xdotool type --delay 70 "6"
sleep 0.5
xdotool key Return
sleep 1.4
xdotool key Escape
sleep 0.6
xdotool mousemove 592 470
xdotool click 1
sleep 0.6
xdotool key s
sleep 0.6
xdotool type --delay 70 "0.045"
sleep 0.5
xdotool key Return
sleep 1.2
import -window root /tmp/gk/pa_done.png
touch /tmp/gk/endA
sleep 4
cat /tmp/gk/phaseA.json 2>/dev/null; echo
