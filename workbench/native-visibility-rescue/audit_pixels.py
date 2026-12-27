"""Audit the displayed pixel of each legacy vertex in a verified native probe."""
import argparse
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from arachne_anchor_probe import verify
from arachne_director_verify import _reveal_geometry, _reveal_ray_hit
from arachne_glb_bounds import verified_document
from arachne_v8_bundle import source


def audit(folder, probe):
    manifest = json.loads((probe / "frame-manifest.json").read_text(encoding="utf8"))
    frames = manifest["frames"]
    report = verify(folder, probe, ",".join(str(f["step"]) for f in frames))
    data, proof, *_ = source(folder)
    doc, binary = verified_document((folder / "model.glb").read_bytes(), proof)
    geo = _reveal_geometry(doc, binary, data["steps"], manifest["range"]["end"])
    w, h = manifest["width"], manifest["height"]
    misses = []
    for f in frames:
        if f["anchorMethod"] != "legacy-first-hit":
            continue
        pixel = [math.floor(v * size) + .5 for v, size in zip(f["screenAnchor"], (w, h))]
        hit = _reveal_ray_hit(geo, f["actualCamera"], pixel, f["step"], w, h)
        if hit != f["step"]:
            misses.append(dict(step=f["step"], pixel=pixel, firstHit=hit))
    return dict(publicReleaseEligible=False, legacyChecked=report["unchanged"],
                legacyPixelMisses=misses, missing=[r["step"] for r in report["results"] if not r["new"]],
                dimensionsVisible=report["dimensionVisible"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="derived inputs including camera-plan.json")
    parser.add_argument("probe", type=Path, help="unpacked anchor probe directory")
    args = parser.parse_args()
    print(json.dumps(audit(args.folder, args.probe), indent=2))
