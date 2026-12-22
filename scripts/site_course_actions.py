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


def published_version_text(mirror):
    """Counts come only from the player that is actually served."""
    info = mirror.get("published") or {}
    version = mirror["version"]
    if info.get("steps") is not None and info.get("chapters") is not None:
        return f"{version} · {info['steps']} 步 · {info['chapters']} 章"
    return f"{version} · 步骤未核实"


def source_notice(mirror):
    if not mirror or mirror.get("state") != "ready":
        return ""
    state = mirror.get("source_state")
    if state == "stale":
        return f"源码已更新，在线跟练仍为 {mirror['version']}；以已发布版本为准。"
    if state == "unknown":
        return f"在线跟练 {mirror['version']} 的源码身份未核实；以实际播放器为准。"
    return ""
