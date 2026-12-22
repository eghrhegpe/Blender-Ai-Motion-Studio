"""Blender probe: measure the evaluated final model of the goblet lesson.

Open the built model.blend and run with Blender:

    blender -b courses/goblet_cavity/output/goblet_cavity/model.blend --python-exit-code 1 \
        --python courses/goblet_cavity/vessel_probe.py -- /tmp/goblet-probe.json

The shared ``engine.vessel_probe`` harness owns extraction, classification,
wall measurements, capped/grid cavity volume and evidence assembly, so the
formal FILL goblet and this cavity baseline are measured with the same code.
This file only declares the lesson profile: control rings grouped from the
shared topological loops plus the 48-band radial scan kept for this course.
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
    "control_rings": "loops_compat",
    "radial_scan": True,
}

if __name__ == "__main__":
    main(PROFILE)