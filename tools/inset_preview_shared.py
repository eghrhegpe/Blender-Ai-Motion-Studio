"""Shared provenance gate and report discovery for opt-in inset preview entry points.

Both ``inset_course_preview`` and ``inset_production_preview`` must apply the same
fail-closed gate before layout preflight, plan validation or ffmpeg.  Keeping the
gate and default report lookup here avoids two copies drifting and lets a preview
find the course-specific shadow report without hard-coding a course name.
"""
from pathlib import Path

import inset_provenance

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_DIR = ROOT / "docs" / "media" / "evidence"


def verify_preview_report(course_dir, report, repo_root=ROOT):
    """Recompute build provenance, require the report to match and runtime to be current."""
    provenance = inset_provenance.build_provenance(course_dir, repo_root=repo_root)
    inset_provenance.validate_provenance(report, provenance)
    inset_provenance.validate_runtime_identity(provenance, repo_root)
    return provenance


def default_shadow_report(course_dir, evidence_dir=None):
    """Resolve the course-specific shadow report from the evidence directory.

    Prefers a provenance-carrying report; falls back to the legacy report so the
    fail-closed provenance check reports a clear missing-provenance error instead of
    silently reusing another course's plan.
    """
    course = Path(course_dir).name
    folder = Path(evidence_dir) if evidence_dir is not None else EVIDENCE_DIR
    candidates = (
        folder / ("semantic-inset-%s-provenance.json" % course),
        folder / ("semantic-inset-%s.json" % course),
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "no inset shadow report for course %r in %s; pass --shadow-json explicitly" % (course, folder))
