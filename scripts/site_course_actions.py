"""Shared course-detail action resolution and ready-course auto-discovery.

Pure standard-library helpers consumed by ``site_build.py`` and site contract
tests/verifiers. Keeping the action state machine here means the four learner
states (ready mirror / degraded mirror / no mirror / no practice section) and
manifest discovery live in one place instead of being re-encoded in templates
and browser assertions.
"""
from html import escape
import posixpath


def rel_url(from_out, to_out):
    """Relative URL from one site output path to another (POSIX paths)."""
    here = posixpath.dirname(from_out) or "."
    return posixpath.relpath(to_out, here)


def primary_action(out, cid, mirror, has_practice):
    """Return the single primary action for a course overview rail.

    ``kind`` is ``learn`` (open player shell), ``degraded`` (explain limited
    mirror) or ``releases`` (jump to the one course-files inventory).
    """
    if (mirror and mirror.get("state") == "ready"
            and (mirror.get("roles") or {}).get("html", {}).get("status") == "ok"):
        target = f"learn/{cid}/index.html" if has_practice else f"practice/{cid}/index.html"
        return {"kind": "learn", "label": "打开在线跟练 →", "href": rel_url(out, target)}
    if mirror and has_practice:
        # Degraded mirror: the practice page is the single explanation + fallback entry.
        return {"kind": "degraded", "label": "查看镜像说明 →",
                "href": rel_url(out, f"practice/{cid}/index.html")}
    return {"kind": "releases", "label": "查看课程文件 ↓", "href": "#releases"}


def rail_actions_html(out, cid, mirror, has_practice):
    """Render the overview rail's one-button action block."""
    action = primary_action(out, cid, mirror, has_practice)
    css = "btn small primary" if action["kind"] == "learn" else "btn small"
    return (f'<p class="course-rail-actions"><a class="{css}" '
            f'href="{escape(action["href"], quote=True)}">{escape(action["label"])}</a></p>')


def discover_ready_courses(manifest):
    """Course ids whose online mirror is ready and whose player shell was emitted."""
    mirror = manifest.get("mirror") or {}
    outputs = manifest.get("outputs") or {}
    ready = []
    for cid, row in mirror.items():
        if not isinstance(row, dict) or row.get("state") != "ready":
            continue
        if f"learn/{cid}/index.html" not in outputs:
            continue
        ready.append(cid)
    return sorted(ready)