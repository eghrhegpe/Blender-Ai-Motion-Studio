"""Static, byte-preserving source-lesson mirror from the canonical release registry.

Source viewers teach reviewed code and geometric observations, not Blender input
sequences. Their complete package is independently verified before any route is
emitted. No local import output is discovered as a public course.
"""
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re

import course_artifacts
from site_common import rel_url

GROUP_ID = "source-lessons"
GROUP_TITLE = "源码研习"
SOURCE_ROOT = "scripts/course_sources"
LICENSE_PATH = "workbench/benchmark-to-tutorial/LICENSE.upstream"


def _approved_source(root, cid):
    path = Path(root) / SOURCE_ROOT / f"{cid}.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{cid}: 源码研习缺少已审阅的来源清单")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(doc, dict) or doc.get("adapter") != cid or doc.get("license") != "MIT"
            or any(not isinstance(doc.get(k), str) or not doc[k].strip()
                   for k in ("title", "repository", "revision"))
            or not re.fullmatch(r"[0-9a-f]{40}", doc["revision"])):
        raise ValueError(f"{cid}: 源码研习来源清单无效")
    return doc


def classify(root, manifest, reserved_ids):
    """Keep source packages out of the film/DSL metadata and playback code."""
    if not manifest:
        return {}, {}
    kind = course_artifacts.SOURCE_VIEWER_KIND
    source_ids = {row["course"] for row in manifest["artifacts"] if row.get("kind") == kind}
    if source_ids & set(reserved_ids):
        raise ValueError("源码研习与已有课程或原生场景 ID 冲突")
    if any(row["course"] in source_ids and row.get("kind") != kind
           for row in manifest["artifacts"]):
        raise ValueError("源码研习与影视课程发布类型冲突")
    normalized = course_artifacts.artifact_entries(manifest)
    sources = {cid: normalized[cid] for cid in sorted(source_ids)}
    for cid in sources:
        _approved_source(root, cid)
    films = {cid: row for cid, row in normalized.items() if cid not in source_ids}
    return sources, films


def stage(root, entries, assets_dir, *, strict=False):
    """Return source cards and complete byte-exact packages only after verification."""
    if not entries:
        return {}, {}
    inspected = course_artifacts.inspect_entries(entries, assets_dir, root=root)
    infos, files = {}, {}
    for cid, info in sorted(inspected.items()):
        entry = entries[cid]
        source = _approved_source(root, cid)
        record = {"version": info["version"], "state": info["state"],
                  "reason": info["reason"], "release_url": info["release_url"],
                  "title": source["title"], "repository": source["repository"],
                  "revision": source["revision"], "license": source["license"]}
        if info["state"] == "ready":
            folder = Path(assets_dir) / entry["tag"]
            # Independently validate package structure and source pin before copying.
            course = course_artifacts.verify_source_package(root, entry, folder)
            package = {}
            for name in sorted(course_artifacts.mirrored_names(entry)):
                path = folder / name
                data = path.read_bytes()
                meta = entry["assets"][name]
                if path.is_symlink() or len(data) != meta["size"] or sha256(data).hexdigest() != meta["sha256"]:
                    raise ValueError(f"{cid}: 源码研习资产在核验后发生变化：{name}")
                package[f"{GROUP_ID}/{cid}/{name}"] = data
            files.update(package)
            record["out"] = f"{GROUP_ID}/{cid}/index.html"
            record["pages"] = len(course["pages"])
            if "preview" in entry["viewer"]:
                record["preview"] = {**course["preview"], "out": f"{GROUP_ID}/{cid}/{entry['viewer']['preview']}"}
        elif strict:
            raise ValueError(f"{cid}: 源码研习完整包未通过核验：{record['reason']}")
        infos[cid] = record
    return infos, files


def render_group(infos, out):
    if not infos:
        return ""
    cards = []
    for cid, info in sorted(infos.items()):
        ready = info["state"] == "ready"
        title = escape(info["title"])
        release = escape(info["release_url"], quote=True)
        cover, preview_label = "", ""
        if ready:
            href = escape(rel_url(out, info["out"]), quote=True)
            heading = f'<h3><a href="{href}">{title}</a></h3>'
            action = f'<a href="{href}">开始源码研习 →</a>'
            count = f'{info["pages"]} 个研习页面 · '
            if "preview" in info:
                proof = info["preview"]
                src = escape(rel_url(out, proof["out"]), quote=True)
                alt = escape(proof["alt"], quote=True)
                cover = (f'<a class="card-cover source-render-preview" href="{href}" tabindex="-1">'
                         f'<img src="{src}" alt="{alt}" loading="lazy"></a>')
                preview_label = f'<p class="small">预览：{escape(proof["label"])}（简化教学渲染）</p>'
        else:
            heading = f'<h3><a href="{release}">{title}</a></h3>'
            action = '<span class="small">完整包未核验，暂不能打开</span>'
            count = ""
        cards.append(
            f'<article class="course-card" data-level="source">{cover}<div class="card-body">'
            f'{heading}<p class="card-lede">固定源码、构造图册与参数练习；不是原始 GUI 操作记录。</p>'
            f'{preview_label}'
            '<ul class="chips"><li>Three.js</li><li>构造图册</li><li>参数练习</li></ul>'
            f'<p class="small">来源：{escape(info["repository"])} · {escape(info["revision"][:12])}'
            f' · {escape(info["license"])}</p>'
            f'<div class="card-foot"><p class="card-meta">{escape(info["version"])} · {count}'
            f'<a href="{release}">版本资产</a></p><p class="card-actions">{action}</p></div>'
            '</div></article>')
    return (f'<section class="group" id="{GROUP_ID}"><h2>{GROUP_TITLE} <small>{len(cards)} 门</small></h2>'
            '<p class="small">沿源码了解构造规律、核对几何并完成参数实验；不提供 Blender 快捷键教学或成片。</p>'
            f'<div class="course-grid">{"".join(cards)}</div></section>')


def reviewed_inputs(infos):
    return sorted([f"{SOURCE_ROOT}/{cid}.json" for cid in infos] +
                  ([LICENSE_PATH] if any(row["state"] == "ready" for row in infos.values()) else []))


def receipt(infos):
    return {cid: {k: info[k] for k in ("version", "state", "reason", "out", "pages", "preview") if k in info}
            for cid, info in sorted(infos.items())}
