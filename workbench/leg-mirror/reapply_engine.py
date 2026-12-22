"""Reapply the Alt+D (linked duplicate) engine support after the external merge.

The in-progress `Merge origin/master into master` was committed from outside this
session and resolved engine/scene.py to the side without `linked`, so the chair
lesson's `"linked": true` steps were silently ignored. These three edits restore
the feature with byte-exact replacements; anything not found is an error.
"""
from pathlib import Path

EDITS = (
    ("engine/scene.py",
     "  keys=['Shift+D' if op=='D' else op,('Shift+'+exclude if exclude else axis),args[-1],'Enter'] if axis else ['Shift+D' if op=='D' else op,*args,'Enter']\n"
     "  action={'D':'复制并移动','G':'移动','S':'缩放' if axis else '等比缩放','R':'旋转','I':'内插面','E':'挤出'}[op]\n",
     "  linked=bool(row.get('linked',False))\n"
     "  if linked and (op!='D' or not isinstance(row.get('linked'),bool)):raise ValueError('linked is only valid on D')\n"
     "  dup_key=('Alt+D' if linked else 'Shift+D') if op=='D' else op\n"
     "  keys=[dup_key,('Shift+'+exclude if exclude else axis),args[-1],'Enter'] if axis else [dup_key,*args,'Enter']\n"
     "  action={'D':'关联复制并移动' if linked else '复制并移动','G':'移动','S':'缩放' if axis else '等比缩放','R':'旋转','I':'内插面','E':'挤出'}[op]\n"),
    ("engine/scene.py",
     "args=args,hints=hints,narration=narration,name=row.get('object','')",
     "args=args,hints=hints,narration=narration,linked=bool(row.get('linked',False)),name=row.get('object','')"),
    ("engine/export.py",
     "  if op=='D':ops.object.duplicate()\n",
     "  if op=='D':ops.object.duplicate(linked=bool(st.get('linked')))\n"),
)

for name, old, new in EDITS:
    path = Path(name)
    data = path.read_bytes()
    if data.count(old.encode("utf-8")) != 1:
        raise SystemExit(f"{name}: expected 1 match, found {data.count(old.encode('utf-8'))}")
    path.write_bytes(data.replace(old.encode("utf-8"), new.encode("utf-8")))
    print("patched", name)
