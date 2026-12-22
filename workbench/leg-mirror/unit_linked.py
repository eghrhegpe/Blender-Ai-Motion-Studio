"""Unit-check the linked flag in scene.compile_step without importing the conflicted modules."""
import io, json, sys
from pathlib import Path
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.argv = ["scene.py", str(Path("courses/chair/chair.json").resolve())]
sys.path.insert(0, str(Path("engine").resolve()))
import scene
linked = [s for s in scene.S if s.get("linked")]
plain_dup = [s for s in scene.S if s["op"] == "D" and not s.get("linked")]
print("total steps", len(scene.S))
for s in linked:
    print("linked:", s["op"], "| keys:", s["keys"], "| hints:", len(s["hints"]))
for s in plain_dup:
    print("plain :", s["op"], "| keys:", s["keys"])
assert len(linked) == 2, len(linked)
assert all(s["keys"].startswith("Alt+D") for s in linked)
assert all(s["hints"] and len(s["hints"]) == len(s["keys"].split(" → ")) for s in linked)
print("OK: linked steps use Alt+D and pass the hint-length gate")
