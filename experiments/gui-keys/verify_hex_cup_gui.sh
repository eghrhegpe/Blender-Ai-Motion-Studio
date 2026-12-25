#!/bin/sh
# 真输入校验 hex-cup 前两步：GUI 添加圆柱 → F9 顶点数 6 → S 0.045
# 用法：bash experiments/gui-keys/verify_hex_cup_gui.sh
# 判定：顶点数 12（6 边）、dims 与 0.078 / 0.09 / 0.09 差在 0.002 内
set -e
D=:${DISPLAY_NUM:-97}
export DISPLAY=$D
OUT=/tmp/gui_probe/verify_hex_cup.json
HERE=$(cd "$(dirname "$0")" && pwd)
BLENDER=${MOTION_STUDIO_BLENDER:-blender}

mkdir -p /tmp/gui_probe
rm -f "$OUT"
setsid Xvfb $D -screen 0 1440x900x24 >/tmp/gui_probe/xvfb_verify.log 2>&1 &
sleep 2
setsid openbox >/tmp/gui_probe/openbox_verify.log 2>&1 &
sleep 1
GUI_DUMP_OUT="$OUT" GUI_DUMP_AT=30 setsid "$BLENDER" --factory-startup --python "$HERE/gui_add_dump.py" >/tmp/gui_probe/verify_hex_cup.log 2>&1 &
sleep 7

xdotool mousemove 592 470
xdotool key Escape                       # 关启动画面
sleep 1.0
xdotool key F3                           # 操作搜索：添加圆柱体
sleep 1.0
xdotool type --delay 70 "Add Cylinder"
sleep 0.8
xdotool key Return
sleep 1.2
xdotool key F9                           # 调整上一步操作
sleep 1.2
xdotool mousemove 812 526                # 面板里「Vertices」输入框（相对光标 +220,+56）
xdotool click 1
sleep 0.8
xdotool type --delay 80 "6"
sleep 0.6
xdotool key Return
sleep 1.0
xdotool key Escape                       # 保险：万一面板没关
sleep 0.6
xdotool mousemove 592 470
xdotool click 1                          # 点一下视口，保证键盘进 3D 视图
sleep 0.8
xdotool key s                            # 缩放到成稿尺寸
sleep 0.9
xdotool type --delay 80 "0.045"
sleep 0.6
xdotool key Return
sleep 1.0

i=0
while [ $i -lt 10 ]; do
  if [ -f "$OUT" ]; then break; fi
  i=$((i + 1))
  sleep 2
done

/opt/python3.12/bin/python3 - "$OUT" <<'PY'
import json, sys, pathlib
p = pathlib.Path(sys.argv[1])
if not p.exists():
    print("FAIL 没拿到结果（Blender 未跑完或事件没打到视口）")
    raise SystemExit(1)
d = json.loads(p.read_text())
verts = d["verts"][0]
dims = d["dims"][0]
want = [0.078, 0.09, 0.09]
ok_v = verts == 12
ok_d = all(abs(a - b) <= 0.002 for a, b in zip(dims, want))
print(f"verts={verts}（要 12）dims={dims}（要 {want}，tol 0.002）")
print("PASS 首步按键可复现，几何与课程 expect 一致" if ok_v and ok_d else "FAIL 按键或几何对不上")
raise SystemExit(0 if ok_v and ok_d else 1)
PY