#!/bin/sh
D=:113
export DISPLAY=$D
rm -f /tmp/gk/phaseB.json /tmp/gk/phaseB.blend /tmp/gk/pb_*.png
setsid Xvfb $D -screen 0 1440x900x24 >/tmp/gk/x113.log 2>&1 &
sleep 2
setsid openbox >/tmp/gk/w113.log 2>&1 &
sleep 1
setsid /home/user/blender-5.2.5-linux-x64/blender --factory-startup --enable-event-simulate --python /tmp/gk/phaseB.py >/tmp/gk/phaseB.log 2>&1 &
sleep 30
python3 -c "import json;d=json.load(open('/tmp/gk/phaseB.json'));[print(r['tag'],r['verts'],r['faces'],r['sel_f'],r['dims'],r['loc'],r['scale'],r['mode']) for r in d]" 2>/dev/null
grep -a "FACE_PIXEL\|SAVED" /tmp/gk/phaseB.log
