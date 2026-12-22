"""Compatibility entry point for the shared T-shirt evidence renderer.

The implementation lives in tools/render_evidence.py.  This launcher keeps the
documented `blender -b --factory-startup --python courses/tshirt-b2/tools/render_evidence.py -- blend outdir plan`
invocation working without maintaining another copy.
"""
import runpy
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[3] / "tools" / "render_evidence.py"
runpy.run_path(str(_TOOL), run_name="__main__")