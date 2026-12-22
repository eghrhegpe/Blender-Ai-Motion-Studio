"""Export the Anny neutral body (CC0 MakeHuman-derived assets) as a quad PLY reference mesh.

  python tools/body_sdf/export_anny.py <out.ply>
First run parses MakeHuman assets and can take ~1 minute; cache honours ANNY_CACHE_DIR.
"""
import os
import sys
import time

os.environ.setdefault("ANNY_CACHE_DIR", "/tmp/anny_cache")
import torch  # noqa: E402
import trimesh  # noqa: E402
import anny  # noqa: E402


def main(out):
    t0 = time.time()
    m = anny.Anny(topology="anny-quads").to(dtype=torch.float32)
    pose = torch.eye(4)[None, None].repeat(1, m.bone_count, 1, 1)
    kw = {k: 0.5 for k in m.phenotype_labels}
    res = m(pose_parameters=pose, phenotype_kwargs=kw)
    v = res["vertices"].squeeze(0).numpy()
    f = m.faces
    print(f"bones={m.bone_count} verts={v.shape[0]} faces={tuple(f.shape)} bbox={v.min(0).round(3)}..{v.max(0).round(3)} ({time.time()-t0:.1f}s)")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    trimesh.Trimesh(vertices=v, faces=f, process=False).export(out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "anny_neutral_quads.ply")
