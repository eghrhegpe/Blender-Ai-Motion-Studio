"""Blender probe: measure the evaluated final model of the goblet FILL lesson.

Open the built model.blend and run with Blender:

    blender -b courses/goblet/output/goblet/model.blend --python-exit-code 1 \
        --python courses/goblet/vessel_probe.py -- /tmp/goblet-probe.json

The formal 35-step FILL lesson is a thin shell produced by SUBSURF + SOLIDIFY.
Its geometry is measured by the shared ``engine.vessel_probe`` harness over
``engine.vessel_geometry`` (top-ray seed + connected flood partition, face-
centre / normal-ray / exact triangle-triangle wall distances, single-loop mouth
cap and mesh volume, plus multi-resolution independent vertical-ray
integration), the same ruler as the cavity baseline.  This file only declares
the lesson profile: the legacy z-level control rings kept for its contract and
no radial scan block.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.vessel_probe import (  # noqa: E402,F401
    build_evidence,
    control_loops,
    evaluated_object,
    main,
)

PROFILE = {
    "object": "高脚花器",
    "control_rings": "z_levels",
    "radial_scan": False,
}

if __name__ == "__main__":
    main(PROFILE)