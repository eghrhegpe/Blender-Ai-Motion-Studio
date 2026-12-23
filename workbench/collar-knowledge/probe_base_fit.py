# -*- coding: utf-8 -*-
"""Diagnose the *base* avatar's clothing fit before judging any worn accessory.

Why this exists: every accessory fitted on `Tops` reported "Body" intersections no
matter how it was built (rigid, skinned, offset shell, shrinkwrap).  The cause is not
the accessory: the base vest itself clips the body, so an accessory that sits 2 mm
outside the vest still gets hit by the body poking through it.

Run:
  /home/user/bin/blender -b -P workbench/collar-knowledge/probe_base_fit.py -- \
      --out /home/user/motion-studio-sockboots/build/collar-knowledge/base_fit.json
"""
from __future__ import annotations
import argparse, json, os, sys
from datetime import datetime, timezone
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
for p in (HERE, HERE.parent / "modeling-knowledge", HERE.parent / "curve-knowledge"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import mk_lib as mk
import curve_lib as cl

CHAR = "/home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend"
OUT_DEFAULT = "/home/user/motion-studio-sockboots/build/collar-knowledge/base_fit.json"


def pair(host, target, limit=5000):
    r = mk.exact_intersections(host, target, limit=limit)
    d = mk.surface_min_distance(host, target)
    return {"pairs_exact": r["pairs_exact"], "truncated": r["truncated"],
            "min_mm": round(d["min_mm"], 4), "p05_mm": round(d["p05_mm"], 3),
            "p95_mm": round(d["p95_mm"], 3)}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT_DEFAULT)
    a = ap.parse_args(argv)

    bpy.ops.wm.open_mainfile(filepath=CHAR)
    rig = bpy.data.objects["Armature"]
    rig.data.pose_position = "REST"
    if rig.animation_data and rig.animation_data.action:
        rig.animation_data.action = None
    bpy.context.view_layer.update()

    doc = {"schema": "jk-base-fit/v1",
           "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "character": os.path.basename(CHAR), "pose": "REST",
           "q": "does the base clothing already clip the body?",
           "pairs": {}, "topology": {}, "verdict": None}

    for host_name in ("Tops", "Skirt"):
        host = bpy.data.objects.get(host_name)
        if host is None:
            continue
        doc["pairs"][f"{host_name}_vs_Body"] = pair(host, bpy.data.objects["Body"])
        doc["pairs"][f"{host_name}_vs_Hair"] = pair(host, bpy.data.objects["Hair"])
        doc["pairs"][f"{host_name}_self"] = cl.mesh_self_intersections(
            cl.welded_eval_mesh(host), limit=5000)
        topo = mk.topology_metrics(host)
        doc["topology"][host_name] = {k: (round(v, 3) if isinstance(v, float) else v)
                                      for k, v in topo.items() if v is not None}

    worst = doc["pairs"]["Tops_vs_Body"]["pairs_exact"]
    doc["verdict"] = (
        f"base vest clips the body in {worst} triangle pairs at REST (min "
        f"{doc['pairs']['Tops_vs_Body']['min_mm']} mm): any accessory fitted on the vest "
        "inherits this, so accessory-vs-Body gates are meaningless until the base garment "
        "is fixed (push the vest out / shrinkwrap it onto the body)."
        if worst else "base vest is clean against the body at REST")

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print("MK_BASE_FIT_OK", a.out, json.dumps(doc["pairs"]["Tops_vs_Body"]), flush=True)


if __name__ == "__main__":
    main()