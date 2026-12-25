"""Documentation hub page rendering and document metadata helpers."""
from html import escape

from site_common import markdown_lead, rel_url, render_shell


def _doc_group_title(plan, out):
    """Nav group label for a doc page, or None for learner-facing pages."""
    primary_targets = set()
    for group in plan.manifest.get("nav", []):
        if not group.get("primary"):
            for item in group.get("items", []):
                try:
                    target, _ = plan.nav_target(item)
                except ValueError:
                    continue
                if target == out:
                    return group.get("title") or "文档"
        else:
            for item in group.get("items", []):
                try:
                    primary_targets.add(plan.nav_target(item)[0])
                except ValueError:
                    continue
    if out in primary_targets or out == plan.home_out or out == "learn/index.html":
        return None
    return "工程档案"


def _doc_description(plan, source, entry, title, text):
    """Per-document meta description so public docs do not all share the site tagline."""
    if entry.get("description"):
        return entry["description"].strip()
    lead = markdown_lead(text, limit=116)
    if lead:
        sep = "" if lead.startswith(title) else "："
        return f"{title}{sep}{lead}"
    fallback = plan.manifest.get("description") or plan.manifest.get("tagline") or ""
    return f"{title} — {fallback}" if fallback else title


def render_dev_index(plan):
    out = plan.dev_out
    conf = plan.dev_conf
    title = plan.page_titles["dev"]
    records = []
    by_out = {}
    for source, doc_out, entry in plan.docs:
        if doc_out == "learn/index.html" or doc_out == out:
            continue
        path = plan.root / source
        desc = entry.get("nav") or ""
        if not desc and path.is_file():
            desc = markdown_lead(path.read_text(encoding="utf-8"))
        if not desc:
            desc = entry.get("title") or "仓库中的工程文档。"
        rec = {"source": source, "out": doc_out,
               "title": plan.titles.get(doc_out) or entry.get("title") or doc_out,
               "desc": desc, "entry": entry}
        records.append(rec)
        by_out[doc_out] = rec

    used = set()
    groups = []
    for group in plan.manifest.get("nav", []):
        if group.get("primary"):
            continue
        items = []
        for item in group.get("items", []):
            try:
                target, _ = plan.nav_target(item)
            except ValueError:
                continue
            if target in by_out and target not in used:
                items.append(by_out[target])
                used.add(target)
        if items:
            groups.append((f'{group.get("title") or "文档"}文档', items))
    rest = [rec for rec in records if rec["out"] not in used]
    if rest:
        groups.append(("更多工程档案", rest))

    group_blocks = []
    for idx, (group_title, items) in enumerate(groups, 1):
        kind = {"更多工程档案": "档案"}.get(group_title, group_title[:-2] if group_title.endswith("文档") else group_title)
        cards = []
        for rec in items:
            cards.append(
                f'<article class="doc-card"><p class="doc-meta"><span class="doc-kind">{escape(kind)}</span>'
                f'<code>{escape(rec["source"])}</code></p>'
                f'<h3><a href="{escape(rel_url(out, rec["out"]), quote=True)}">{escape(rec["title"])}</a></h3>'
                f'<p class="doc-desc">{escape(rec["desc"])}</p></article>')
        lead = ""
        if idx == 1:
            lead = '<p class="small">先看架构与发布边界，再看参考速查；全部页面由仓库 Markdown 自动派生。</p>'
        group_blocks.append(
            f'<section class="doc-group"><h2>{escape(group_title)} <small>{len(items)} 篇</small></h2>{lead}'
            f'<div class="doc-grid">{"".join(cards)}</div></section>')

    repo = plan.manifest.get("repository")
    actions = [f'<a class="btn primary" href="{escape(rel_url(out, "index.html"), quote=True)}">← 返回首页</a>',
               f'<a class="btn" href="{escape(rel_url(out, plan.course_index_out), quote=True)}">浏览全部课程</a>']
    repo_html = ""
    if repo:
        repo_url = f"https://github.com/{repo}"
        actions.append(f'<a class="btn" href="{escape(repo_url, quote=True)}">GitHub 源码</a>')
        repo_html = (f'<p class="doc-foot">源代码与问题反馈：<a href="{escape(repo_url, quote=True)}">{escape(repo)}</a>'
                     f' · <a href="{escape(repo_url + "/issues", quote=True)}">Issues</a>'
                     f' · 所有工程文档均可在仓库中直接编辑。</p>')
        if (plan.root / "docs/INDEX.md").is_file():
            repo_html += (f'<p class="doc-foot">文档状态与职责表：'
                          f'<a href="{escape(repo_url + "/blob/master/docs/INDEX.md", quote=True)}">docs/INDEX.md</a>'
                          f'（仓库源；站点目录已统一到本页，旧入口跳转到这里）。</p>')
    stats = [f'<li><b>{len(records)}</b> 篇文档</li>', f'<li><b>{len(groups)}</b> 个分组</li>',
             '<li>仓库 Markdown 自动派生</li>']
    body = (f'<header class="hub-head"><p class="eyebrow">开发者 · 工程文档</p>'
            f'<h1>{escape(title)}</h1>'
            f'<p class="lede">{escape(conf.get("description") or "面向开发者和贡献者的工程文档：架构边界、站点派生、发布管线、命令参考与贡献指南。")}</p>'
            f'<div class="hub-actions">{"".join(actions)}</div>'
            f'<ul class="hub-stats">{"".join(stats)}</ul></header>'
            + "".join(group_blocks) + repo_html)
    return render_shell(plan, out, title, body, main_class="wide",
                        description=conf.get("description") or f"{title}：按开发者与参考分组浏览全部工程文档。")


def doc_pager(plan, index, out):
    """Previous / next links across the docs order declared in site.json."""
    cells = []
    if index > 0:
        prev_out = plan.docs[index - 1][1]
        cells.append(f'<a href="{escape(rel_url(out, prev_out), quote=True)}">← 上一篇：'
                     f'{escape(plan.titles.get(prev_out, prev_out))}</a>')
    else:
        cells.append("<span></span>")
    if index + 1 < len(plan.docs):
        next_out = plan.docs[index + 1][1]
        cells.append(f'<a href="{escape(rel_url(out, next_out), quote=True)}">下一篇：'
                     f'{escape(plan.titles.get(next_out, next_out))} →</a>')
    return f'<nav class="pager" aria-label="上一篇与下一篇">{"".join(cells)}</nav>'
