"""Generate a third Anny phenotype with the frozen canonical transform.

The existing probe_anny_reference.py exports neutral and weight_med.  This
script deliberately writes a separate NPZ and does not modify that interface.
Only rest geometry/skin data needed by the foot-last experiment is exported.

Usage:
  /opt/python3.12/bin/python3 workbench/body-gt/foot_last/generate_extra_phenotype.py \
    --reference /home/user/sockboots-data/anny-reference/anny_reference.npz \
    --out build/foot-last/anny_weight080.npz
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
BODY_GT = HERE.parents[0]
ROOT = HERE.parents[2]
sys.path.insert(0, str(BODY_GT))
sys.path.insert(0, str(ROOT))

from probe_anny_reference import _tree  # noqa: E402

PHENOTYPE = {"gender": 0.5, "age": 0.5, "muscle": 0.5, "weight": 0.80,
             "height": 0.5, "proportions": 0.5}
KEY = "weight080"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    import torch
    import anny

    ref = np.load(args.reference.resolve(), allow_pickle=False)
    faces = ref["faces"]
    names = ref["bone_labels"].tolist()
    parents = ref["bone_parents"]
    _tree(names, parents)
    canonical = ref["source_to_canonical"]

    torch.set_num_threads(1)
    model = anny.Anny(local_changes="default", facial_actions="all",
                      topology="anny-quads", rig="anny",
                      skinning_method="lbs").to(dtype=torch.float32)
    identity = torch.eye(4).expand(1, len(names), 4, 4).clone()
    with torch.inference_mode():
        out = model(pose_parameters=identity, phenotype_kwargs=PHENOTYPE)
        vertices = out["vertices"][0].detach().cpu().numpy().astype(np.float32)
        heads = out["rest_bone_heads"][0].detach().cpu().numpy().astype(np.float32)
        poses = out["rest_bone_poses"][0].detach().cpu().numpy().astype(np.float32)

    if vertices.shape != (13718, 3) or faces.shape != (13710, 4):
        raise RuntimeError(f"unexpected Anny topology {vertices.shape=} {faces.shape=}")
    if not np.allclose(model.faces.detach().cpu().numpy(), faces):
        raise RuntimeError("Anny face order/topology changed")

    rot = canonical[:3, :3]
    vertices = (vertices @ rot.T).astype(np.float32)
    heads = (heads @ rot.T).astype(np.float32)
    poses = (canonical @ poses).astype(np.float32)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    arrays = {
        "faces": faces,
        "bone_labels": ref["bone_labels"],
        "bone_parents": parents,
        "vertex_bone_weights": ref["vertex_bone_weights"],
        "vertex_bone_indices": ref["vertex_bone_indices"],
        "face_component_ids": ref["face_component_ids"],
        "source_to_canonical": canonical,
        f"{KEY}_rest_vertices": vertices,
        f"{KEY}_rest_bone_heads": heads,
        f"{KEY}_rest_bone_poses": poses,
    }
    np.savez_compressed(args.out, **arrays)
    receipt = {
        "phenotype_key": KEY,
        "phenotype": PHENOTYPE,
        "source_reference": str(args.reference.resolve()),
        "source_reference_sha256": hashlib.sha256(args.reference.read_bytes()).hexdigest(),
        "output_sha256": hashlib.sha256(args.out.read_bytes()).hexdigest(),
        "vertices": int(len(vertices)),
        "faces": int(len(faces)),
        "ground_z_m": float(vertices[:, 2].min()),
        "axis": "+Y anterior, +Z up, left limb -X; canonical 180deg Z rotation",
    }
    args.out.with_suffix(".json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == "__main__":
    main()
