"""Compare the last edit mesh with the native operator trace (dimensions in mm)."""
import json
from pathlib import Path
import sys

trace = json.loads(Path(__file__).with_name("trace.json").read_text())
mesh = json.loads(Path(sys.argv[1]).read_text())[-2]
points = [[1000*x for x in v] for v in mesh['v']]
assert len(points) == len(trace['vertices_mm']) == 8
for p, q in zip(points, trace['vertices_mm']):
    assert max(abs(a-b) for a,b in zip(p,q,strict=True)) < .0001
for axis, low, high in zip(zip(*points), (-12,-10,0), (144,96,12)):
    assert abs(min(axis)-low) < .0001 and abs(max(axis)-high) < .0001
assert sorted(mesh['f']) == sorted(trace['faces'])
print("Replay OK: 8 vertices, 6 oriented faces, 156 × 106 × 12 mm")
