"""Read bow topology.json and emit the evidence for the swallowtail notch."""
import argparse
from collections import Counter
from itertools import pairwise
import json
from math import dist
from pathlib import Path


def notch_evidence(topology, tol=1e-5):
    if len(topology) < 66:
        raise ValueError("bow topology is missing steps 63–66")
    previous, cut, selected, raised = topology[62:66]
    a, b = selected["v"], raised["v"]
    if (cut["v"] != a or len(a) != len(b) or
            any(cut[k] != selected[k] or selected[k] != raised[k] for k in ("e", "f"))):
        raise ValueError("mesh changed between selection and move")
    ids = selected["sel"][0]
    if len(ids) != 1 or raised["sel"][0] != ids:
        raise ValueError("expected one persistent selected vertex")
    (j,) = ids
    edges = Counter(tuple(sorted(pair)) for face in selected["f"]
                    for pair in pairwise(face + face[:1]))
    tips = sorted(v if u == j else u for (u, v), count in edges.items()
                  if count == 1 and j in (u, v))
    bottom_z = min(p[2] for p in a)
    if len(tips) != 2 or any(abs(a[k][2] - bottom_z) > tol for k in [j, *tips]):
        raise ValueError("selection is not on the terminal bottom boundary")
    mid = [(u + v) / 2 for u, v in zip(a[tips[0]], a[tips[1]])]
    if dist(a[j], mid) > tol or any(dist(a[j], p) <= tol for p in previous["v"]):
        raise ValueError("selection is not the newly cut bottom midpoint")
    changed = [k for k, (p, q) in enumerate(zip(a, b)) if dist(p, q) > tol]
    delta = [q - p for p, q in zip(a[j], b[j])]
    if changed != [j] or dist(delta, (0, 0, .15)) > tol:
        raise ValueError("only the notch should rise by 0.15 m")
    return {"steps": [64, 65, 66], "part": "ribbon", "space": "world; editable mesh",
            "before": a[j], "after": b[j], "boundary_tips": [a[k] for k in tips],
            "moved_vertices": len(changed), "delta": delta}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("topology", type=Path)
    args = cli.parse_args()
    try:
        evidence = notch_evidence(json.loads(args.topology.read_text(encoding="utf-8")))
    except ValueError as exc:
        cli.error(str(exc))
    print(json.dumps(evidence, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
