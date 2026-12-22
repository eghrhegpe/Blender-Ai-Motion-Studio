"""Compatibility entry point for the shared Blender audit tool.

The implementation lives in tools/audit_blend.py.  This launcher keeps the
documented `--python courses/tshirt-b2/tools/audit_blend.py -- model out tag`
invocation working without maintaining another copy of the algorithm.
"""
import runpy
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[3] / "tools" / "audit_blend.py"
runpy.run_path(str(_TOOL), run_name="__main__")