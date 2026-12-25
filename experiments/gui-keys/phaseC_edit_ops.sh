#!/bin/sh
D=:116
export DISPLAY=$D
H=/tmp/gk/phc
rm -rf $H; mkdir -p $H
rm -f /tmp/gk/phaseC.json /tmp/gk/phaseC.blend /tmp/gk/pc_*.png
setsid Xvfb $D -screen 0 1440x900x24 >/tmp/gk/x116.log 2>&1 &
sleep 2
setsid openbox >/tmp/gk/w116.log 2>&1 &
sleep 1
setsid /home/user/blender-5.2.5-linux-x64/blender --factory-startup --python /tmp/gk/phaseC.py >/tmp/gk/phaseC.log 2>&1 &
sleep 8
xdotool mousemove 592 470
xdotool key Escape
sleep 0.8
xdotool key 3
sleep 0.4
xdotool key a
sleep 0.4
xdotool key KP_Decimal
sleep 1.0
xdotool key KP_7
sleep 0.8
xdotool key alt+a
sleep 0.6
xdotool keyup alt control shift 2>/dev/null
sleep 0.4
xdotool mousemove 592 470
sleep 0.4
xdotool mousedown 1
sleep 0.12
xdotool mouseup 1
sleep 1.0
touch $H/06-topface
import -window root /tmp/gk/pc_topface.png
xdotool key i
sleep 0.6
xdotool type --delay 70 "0.004"
sleep 0.5
xdotool key Return
sleep 1.0
touch $H/07-inset
xdotool key r
sleep 0.4
xdotool key x
sleep 0.4
xdotool type --delay 70 "6"
sleep 0.4
xdotool key Return
sleep 1.0
touch $H/08-rotated
xdotool key e
sleep 0.4
xdotool key z
sleep 0.5
xdotool type --delay 70 -- "-0.075"
sleep 0.5
xdotool key Return
sleep 1.2
touch $H/09-extruded
import -window root /tmp/gk/pc_extruded.png
xdotool key a
sleep 0.5
xdotool key ctrl+b
sleep 1.2
xdotool type --delay 70 "0.0012"
sleep 0.6
xdotool key s
sleep 0.6
xdotool type --delay 70 "2"
sleep 0.5
xdotool key Return
sleep 1.5
touch $H/10-beveled
import -window root /tmp/gk/pc_bevel.png
xdotool key Tab
sleep 1.0
import -window root /tmp/gk/pc_final.png
touch $H/END
sleep 4
python3 -c "import json;d=json.load(open('/tmp/gk/phaseC.json'));[print(r['tag'],r['verts'],r['faces'],r['sel_f'],r['dims'],r['mode']) for r in d]" 2>/dev/null
