"""Merge E8 sock sweep chunks/cfg outputs into canonical npz + report JSON."""
import glob, json
from pathlib import Path
import numpy as np
OUT = Path(__file__).resolve().parent / "out" / "e8"
saved = {}; configs = {}
for f in sorted(glob.glob(str(OUT / "e8_sock_cfg_*.npz"))):
    z = np.load(f); tag = Path(f).stem.replace("e8_sock_cfg_", "")
    saved["body_v0"] = z["body_v0"]; saved["body_quads"] = z["body_quads"]
    saved[f"{tag}_V"] = z["V"]; saved[f"{tag}_F"] = z["F"]
    jf = OUT / f"e8_sock_cfg_{tag}.json"
    if jf.exists(): configs[tag] = json.loads(jf.read_text())
for f in sorted(glob.glob(str(OUT / "e8_sock_builds_c*.npz"))):
    z = np.load(f)
    for tag in sorted(set(k[:-2] for k in z.files if k.endswith("_V"))):
        saved["body_v0"] = z["body_v0"]; saved["body_quads"] = z["body_quads"]
        saved[f"{tag}_V"] = z[f"{tag}_V"]; saved[f"{tag}_F"] = z[f"{tag}_F"]
for f in sorted(glob.glob(str(OUT / "e8_sock_sweep_report*.json"))):
    rep = json.loads(open(f).read())
    for tag, entry in rep.get("configs", {}).items():
        configs.setdefault(tag, entry)
out = {"schema": "e8-sock-sweep/v1", "flex_world_x_deg_sign": 1.0, "anterior_sign_y": -1.0,
       "body": "E6 stylized body; sock E5-D builder; skin=LBS with surface_interp + Laplacian k=4", "configs": dict(sorted(configs.items()))}
np.savez_compressed(OUT / "e8_sock_builds.npz", **saved)
(OUT / "e8_sock_sweep_report.json").write_text(json.dumps(out, indent=2))
print("tags", sorted(k[:-2] for k in saved if k.endswith("_V")), "configs", sorted(configs))
