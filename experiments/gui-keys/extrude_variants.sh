#!/bin/sh
# 从同一个第 8 步 .blend 出发，比较四种挤出按键路径的实际位移
D=:126; export DISPLAY=$D
pkill -f "Xvfb $D" 2>/dev/null; sleep 0.5
setsid Xvfb $D -screen 0 1440x900x24 >/tmp/gk2/x2.log 2>&1 &
sleep 2
setsid openbox >/tmp/gk2/w2.log 2>&1 &
sleep 1
run() {
  V=$1; R=/tmp/gk2/p-$V; A=/tmp/gk2/a-$V; rm -rf $R $A; mkdir -p $R $A
  MARK=$R ACK=$A OUT=/tmp/gk2/extrude_$V.json LOAD=/tmp/gk2/stage8.blend \
    setsid /home/user/blender-5.2.5-linux-x64/blender --python /tmp/gk2/probe.py \
    >/tmp/gk2/$V.log 2>&1 &
  sleep 6
  step() { touch $R/$1; i=0; while [ ! -f $A/ack-$1 ]; do sleep 0.1; i=$((i+1)); [ $i -gt 120 ] && break; done; }
  xdotool mousemove 592 470; sleep 0.8
  step before
  case $V in
    A) xdotool key e; sleep 0.8; xdotool key z; sleep 0.8
       xdotool type --delay 70 -- "-0.075"; sleep 0.4; xdotool key Return ;;
    B) xdotool key e; sleep 0.8
       xdotool type --delay 70 -- "-0.075"; sleep 0.4; xdotool key Return ;;
    C) xdotool key e; sleep 0.8; xdotool key Escape; sleep 0.7
       xdotool key g; sleep 0.4; xdotool key z; sleep 0.4
       xdotool type --delay 70 -- "-0.075"; sleep 0.35; xdotool key Return ;;
    D) xdotool key e; sleep 0.8; xdotool key z; sleep 0.7; xdotool key z; sleep 0.7
       xdotool type --delay 70 -- "-0.075"; sleep 0.4; xdotool key Return ;;
    E) xdotool key e; sleep 1.8; xdotool key z; sleep 0.9
       xdotool type --delay 70 -- "-0.075"; sleep 0.4; xdotool key Return ;;
    MID) xdotool key e; sleep 1.0; import -window root /tmp/gk2/mid_e.png
       xdotool key z; sleep 1.0; import -window root /tmp/gk2/mid_z.png
       xdotool key Escape; sleep 0.3; xdotool key Escape ;;
    G) xdotool mousemove 760 400; sleep 0.4; xdotool key e; sleep 0.8; xdotool key z; sleep 0.8
       xdotool type --delay 70 -- "-0.075"; sleep 0.4; xdotool key Return ;;
    H) xdotool key e; sleep 0.8; xdotool key y; sleep 0.8
       xdotool type --delay 70 -- "-0.075"; sleep 0.4; xdotool key Return ;;
    I) xdotool key e; sleep 0.8; xdotool key x; sleep 0.8
       xdotool type --delay 70 -- "-0.075"; sleep 0.4; xdotool key Return ;;
    F) xdotool key e; sleep 0.8; xdotool key z; sleep 0.8; xdotool key Return; sleep 0.6
       xdotool type --delay 70 -- "-0.075"; sleep 0.4; xdotool key Return ;;
  esac
  sleep 1.2
  import -window root /tmp/gk2/probe_$V.png 2>/dev/null
  step after
  sleep 0.5
  touch $R/END
  i=0; while pgrep -f "OUT=/tmp/gk2/extrude_$V.json" >/dev/null 2>&1; do sleep 0.4; i=$((i+1)); [ $i -gt 40 ] && break; done
  sleep 1
}
S=$(date +%s)
for v in "$@"; do run $v; done
echo "elapsed $(( $(date +%s) - S ))s"
pkill -f "Xvfb $D" 2>/dev/null
