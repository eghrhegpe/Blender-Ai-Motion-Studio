#!/bin/sh
D=:120
export DISPLAY=$D
H=/tmp/gk/pho
rm -rf $H; mkdir -p $H
rm -f /tmp/gk/observer.json
setsid Xvfb $D -screen 0 1440x900x24 >/tmp/gk/x120.log 2>&1 &
sleep 2
setsid openbox >/tmp/gk/w120.log 2>&1 &
sleep 1
setsid /home/user/blender-5.2.5-linux-x64/blender --factory-startup --python /tmp/gk/observer.py >/tmp/gk/observer.log 2>&1 &
sleep 8
xdotool mousemove 592 470
xdotool key Escape
sleep 0.8
touch $H/00-起点
xdotool key Tab
sleep 1.0
touch $H/01-tab
xdotool key 3
sleep 0.5
touch $H/02-facemode
xdotool key alt+a
sleep 0.6
touch $H/03-deselect
xdotool mousemove 592 470
sleep 0.3
xdotool click 1
sleep 1.0
touch $H/04-click
xdotool key i
sleep 0.6
xdotool type --delay 70 "0.2"
sleep 0.4
xdotool key Return
sleep 1.2
touch $H/05-inset
xdotool key e
sleep 0.4
xdotool key z
sleep 0.4
xdotool type --delay 70 -- "-0.5"
sleep 0.4
xdotool key Return
sleep 1.2
touch $H/06-extrude
import -window root /tmp/gk/obs_final.png
touch $H/END
sleep 3
grep -a "GEOM" /tmp/gk/observer.log
python3 -c "
import json;d=json.load(open('/tmp/gk/observer.json'))
for r in d: print(r['tag'], r['mesh'], r['edit'])" 2>/dev/null