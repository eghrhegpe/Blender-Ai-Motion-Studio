"""Compatibility re-export: the shared schema-2 vessel contract now lives in
``engine.vessel_evidence_core`` so formal FILL and cavity use the same code."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from engine.vessel_evidence_core import validate_vessel  # noqa: F401,E402
