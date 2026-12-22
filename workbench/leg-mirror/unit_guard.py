"""Negative checks: linked must be a bool and only valid on D."""
import io, json, sys, tempfile
from pathlib import Path
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
base = json.loads(Path("courses/chair/chair.json").read_text(encoding="utf-8"))
cases = {"linked on G": lambda d: d["chapters"][4]["steps"][0].__setitem__("linked", True),
         "linked not bool": lambda d: d["chapters"][5]["steps"][0].__setitem__("linked", "yes")}
for label, mutate in cases.items():
    lesson = json.loads(json.dumps(base))
    mutate(lesson)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fp:
        json.dump(lesson, fp, ensure_ascii=False)
        path = Path(fp.name)
    sys.argv = ["scene.py", str(path.resolve())]
    for name in [m for m in list(sys.modules) if m in ("scene", "mesh_ops", "snapshot_rows", "lesson_ir", "perf", "film", "timeline", "pointer", "overlay")]:
        del sys.modules[name]
    sys.path.insert(0, str(Path("engine").resolve()))
    try:
        import scene  # noqa: F401
        print(label, "-> ACCEPTED (unexpected)")
    except ValueError as exc:
        print(label, "-> rejected:", exc)
    finally:
        path.unlink(missing_ok=True)
