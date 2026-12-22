"""Course detail page rendering (method selection, judgment cards, course overview)."""
from html import escape

import course_library as library  # noqa: E402

from site_common import (
    cover_src,
    difficulty_text,
    path_neighbors,
    rel_url,
    render_shell,
)


def _course_rail_actions_html(plan, out, cid, info):
    """One primary action in the overview rail; secondary downloads live only in #releases."""
    mirror = plan.mirror.get(cid)
    if mirror and mirror["state"] == "ready" and mirror.get("roles", {}).get("html", {}).get("status") == "ok":
        player_href = rel_url(out, f"learn/{cid}/index.html" if plan.practice_out else f"practice/{cid}/index.html")
        return (f'<p class="course-rail-actions"><a class="btn small primary" '
                f'href="{escape(player_href, quote=True)}">打开在线跟练 →</a></p>')
    if mirror and plan.practice_out:
        # degraded mirror: the practice page is the single explanation + fallback entry
        href = rel_url(out, f"practice/{cid}/index.html")
        return (f'<p class="course-rail-actions"><a class="btn small" '
                f'href="{escape(href, quote=True)}">查看镜像说明 →</a></p>')
    return ('<p class="course-rail-actions"><a class="btn small" '
            'href="#releases">查看课程文件 ↓</a></p>')


def resolve_selection(plan, root, cid, displays, metas):
    """Attach the shared derived payload (course_library.resolved_selection) plus page links.

    Every number shown to the learner is recomputed from the referenced course JSON
    (``course_library.selection_stats``); the selection source itself never carries
    counts, so it cannot drift from the lesson files.
    """
    resolved = library.resolved_selection(root / "courses", cid, displays, metas)
    if resolved is None:
        return None
    out = plan.course_out[cid]
    for method in resolved["methods"]:
        target = method.get("course")
        if target:
            visible = method["visible"] and target in plan.course_out and target != cid
            method["href"] = rel_url(out, plan.course_out[target]) if visible else None
    contrast = library.selection_contrast(resolved)
    if contrast is not None:
        resolved["contrast"] = contrast
    return resolved


def render_selection_callout(info):
    """Prominent link near the top of the course page, pointing at #method-selection."""
    selection = info["selection"]
    sentence = library.contrast_sentence(info.get("contrast"))
    note = f'<br><span class="small">{escape(sentence)}</span>' if sentence else ""
    return (f'<p class="method-callout"><a href="#method-selection">{escape(selection["entry"])} →</a>'
            f'{note}</p>')


def render_selection(plan, info, selection):
    rows = []
    for method in selection["methods"]:
        mid = escape(method["id"])
        cells = [f'<th scope="row" id="method-{mid}">{escape(method["name"])}'
                 f'<br><span class="small">{escape(method["verdict"])}</span>'
                 f'<br><span class="small">验收：{escape(method["check"])}</span></th>']
        target = method.get("course")
        if target:
            label = escape(method["display"])
            if method.get("href"):
                label = f'<a href="{escape(method["href"], quote=True)}">{label}</a>'
            stats = method["stats"]
            cells.append(f'<td data-label="仓库对照">{label}<br><span class="small"><code>{escape(target)}</code></span></td>')
            cells.append(f'<td data-label="实测操作量（课程源实时统计）">{stats["steps"]} 步<br>数值输入 {stats["numeric_chars"]} 字符'
                         f'<br>手动选点 {stats["vert_steps"]} 步 / {stats["vert_targets"]} 点</td>')
        else:
            cells.append('<td data-label="仓库对照">仓库内无对照课程</td>'
                         '<td data-label="实测操作量（课程源实时统计）">不列实测数字</td>')
        cells.append('<td data-label="何时选它">' + "；".join(escape(item) for item in method["when"]) + "</td>")
        cells.append('<td data-label="何时不选（失效信号）">' + "；".join(escape(item) for item in method["avoid"]) + "</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    decisions = "".join(f'<li>{escape(row["question"])} <strong>→ {escape(row["then"])}</strong></li>'
                        for row in selection["decisions"])
    return (f'<section id="method-selection" class="method-selection" aria-labelledby="method-selection-title">'
            f'<h2 id="method-selection-title">方法选型 <small>{escape(selection["title"])}</small>'
            f'<a class="anchor" href="#method-selection" aria-label="链接到方法选型">#</a></h2>'
            f'<p class="lede">{escape(selection["lead"])}</p>'
            f'<ol class="decisions">{decisions}</ol>'
            f'<p class="method-combine">{escape(selection["combine"])}</p>'
            f'<table><thead><tr><th>方法</th><th>仓库对照</th><th>实测操作量（课程源实时统计）</th>'
            f'<th>何时选它</th><th>何时不选（失效信号）</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>'
            f'<p class="small">口径：步数、数值输入字符（命令里的数字字符数）与手动选点'
            f'（VERT 步数 / 顶点目标数）由对应课程 JSON 实时统计；曲线建模与布料模拟在仓库内'
            f'没有对照课程，因此不列实测数字。</p></section>')


def describe_probe(probe):
    """One readable paragraph per probe, built only from the probe's own thresholds."""
    parts = [f'第 {probe["after_chapter"]} 章结束后测量 <code>{escape(probe["object"])}</code>：']
    if "components" in probe:
        parts.append(f'连通分量须为 {probe["components"]}；')
    if "seam" in probe:
        seam = probe["seam"]
        spread = ""
        if "min" in seam and "max" in seam:
            spread = f' {seam["min"]}–{seam["max"]} 个'
        elif "min" in seam:
            spread = f' ≥ {seam["min"]} 个'
        elif "max" in seam:
            spread = f' ≤ {seam["max"]} 个'
        parts.append(f'中线 |{escape(seam["axis"])}| ≤ {seam["band"]} 米带内顶点{spread}；')
    if "loops" in probe:
        rows = []
        for sig in probe["loops"]:
            span = " × ".join(str(sig["span"][a]) for a in ("X", "Y", "Z"))
            extra = ""
            if "normal" in sig:
                n = sig["normal"]
                vec = "(" + ", ".join(str(n[a]) for a in ("X", "Y", "Z") if a in n) + ")"
                extra += f'，有向法线 {vec} ± {n["tol"]}'
            if "twist" in sig:
                tw = sig["twist"]
                extra += f'，面内主轴相对 {tw["ref"]} 轴 {tw["deg"]}° ± {tw["tol"]}°'
            rows.append(f'{escape(sig["name"])} {sig["edges"]} 边环 × {sig.get("count", 1)}'
                        f'（跨度 {span} 米 ± {sig["tol"]}{extra}）')
        parts.append("边界环须为 " + "、".join(rows) + "，且不得有未认领的环；")
    if "waist" in probe:
        waist = probe["waist"]
        parts.append(f'{escape(waist["across"])} ∈ [{waist["band"][0]}, {waist["band"][1]}] 区间最窄'
                     f'{escape(waist["along"])}向截面宽 ÷ 下摆宽 = {waist["ratio"]} ± {waist["tol"]}；')
    if "thickness" in probe:
        th = probe["thickness"]
        parts.append(f'第 {th["reference_after_chapter"]} 章求值面到最终壳的最近距离 × 2，'
                     f'中位数 = {th["median"]} ± {th["tol"]} 米。')
    return "".join(parts).rstrip("；") + "。"


def render_judgment(info, judgment):
    """Render the expert-layer judgment cards (gate -> signal -> decision -> failure)."""
    probes = judgment.get("probes", {})
    cards = []
    for card in judgment["cards"]:
        cid = escape(card["id"])
        gate = "".join(f"<li>{escape(x)}</li>" for x in card["gate"])
        signal = "".join(f"<li>{escape(x)}</li>" for x in card["signal"])
        decisions = "".join(
            f'<tr><td>{escape(row["if"])}</td><td>{escape(row["then"])}</td><td>{escape(row["why"])}</td></tr>'
            for row in card["decisions"])
        alternatives = "".join(
            f'<li>{escape(row["alternative"])} — 否决：{escape(row["rejected"])}</li>'
            for row in card["alternatives"])
        failures = "".join(
            f'<tr><td><code>{escape(row["mutant"])}</code><br>{escape(row["symptom"])}</td>'
            f'<td>{escape(row["diagnose"])}</td><td>{escape(row["repair"])}</td></tr>'
            for row in card["failures"])
        probe = ""
        pid = card.get("probe")
        if pid and pid in probes:
            probe = (f'<p class="small">探头 <code>{escape(pid)}</code>：{describe_probe(probes[pid])}'
                     f'由 <code>scripts/judgment_gate.py</code> 在真实 Blender 导出上实测'
                     f'（定义见 <code>scripts/loop_probe.py</code>）。</p>')
        transfer = "".join(f"<li>{escape(x)}</li>" for x in card["transfer"])
        cards.append(
            f'<article id="judgment-{cid}">'
            f'<h3>第 {card["chapter"]} 章 · {escape(card["chapter_title"])}</h3>'
            f'<h4>动手前先判断</h4><ul>{gate}</ul>'
            f'<h4>看什么信号</h4><ul>{signal}</ul>'
            f'<table><thead><tr><th>如果</th><th>就</th><th>为什么</th></tr></thead>'
            f'<tbody>{decisions}</tbody></table>'
            f'<p class="small">被否决的替代做法：</p><ul>{alternatives}</ul>'
            f'<table><thead><tr><th>失效信号（负样本）</th><th>诊断</th><th>修复</th></tr></thead>'
            f'<tbody>{failures}</tbody></table>'
            f'{probe}'
            f'<p class="small">可迁移：</p><ul>{transfer}</ul>'
            f'</article>')
    return (f'<details class="judgment-archive" id="expert-judgment-archive">'
            f'<summary>工程验证记录 · 专家判断卡 <small>{escape(judgment["title"])}</small></summary>'
            f'<section aria-labelledby="expert-judgment">'
            f'<h2 id="expert-judgment">专家判断卡 <small>{escape(judgment["title"])}</small></h2>'
            f'<p class="lede">{escape(judgment["lead"])}</p>'
            f'{"".join(cards)}'
            f'<p class="small">口径：判断卡来源为同目录 <code>judgment.json</code>（<code>course_library.load_judgment</code> 校验，'
            f'坏文件直接报错）；每条失效信号对应的负样本变异由 <code>scripts/judgment_gate.py</code> 逐个导出并验收，'
            f'现有几何契约与通用探头（<code>scripts/loop_probe.py</code>）都拦不住的才算逃逸，'
            f'<code>tests/test_judgment_cards.py</code> 在单元门禁里对账。</p></section></details>')


def render_course_page(plan, info, categories, assignments, infos=None):
    cid, out = info["id"], plan.course_out[info["id"]]
    title = info["title"]
    names = {cid_: title_ for cid_, title_, _ in categories}
    category = names.get(assignments.get(cid, ""), library.UNCATEGORIZED[1])
    steps = info["steps"]
    back = rel_url(out, plan.course_index_out)
    tier, tier_meaning = difficulty_text(info["load"])
    cover = cover_src(plan, out, cid)
    cover_html_ = (f'<img src="{escape(cover, quote=True)}" '
                   f'alt="{escape(title)} 成品渲染" loading="eager">' if cover else "")
    header = [f'<p class="small"><a href="{escape(rel_url(out, "index.html"), quote=True)}">首页</a> / '
              f'<a href="{escape(back, quote=True)}">{escape(plan.page_titles["courses"])}</a> / {escape(category)}</p>',
              f"<h1>{escape(title)}</h1>"]
    if info["subtitle"]:
        header.append(f'<p class="lede">{escape(info["subtitle"])}</p>')
    chips = [category, f'{tier} · {tier_meaning}', f'{steps} 步', f'{len(info["chapters"])} 章',
             f'操作量 {info["load"]}']
    note = library.status_label(info)
    if note:
        chips.append(note)
    if info["number"]:
        chips.append(f'No. {info["number"]}')
    header.append('<ul class="chips">' + "".join(f"<li>{escape(c)}</li>" for c in chips) + "</ul>")
    if info.get("selection"):
        header.append(render_selection_callout(info))
    if info["summary"]:
        header.append(f"<p>{escape(info['summary'])}</p>")
    online = plan.online.get(cid, [])
    releases = plan.releases.get(cid, [])

    path_html = ""
    if infos:
        neighbors = path_neighbors(plan, infos, cid)
        if neighbors and (neighbors["prev"] or neighbors["next"]):
            links = []
            if neighbors["prev"]:
                prev_id = neighbors["prev"]
                links.append(f'<a href="{escape(rel_url(out, plan.course_out[prev_id]), quote=True)}">'
                             f'← 上一门：{escape(infos[prev_id]["title"])}</a>')
            if neighbors["next"]:
                next_id = neighbors["next"]
                links.append(f'<a href="{escape(rel_url(out, plan.course_out[next_id]), quote=True)}">'
                             f'下一门：{escape(infos[next_id]["title"])} →</a>')
            path_html = (f'<p class="small path-next">学习路线《{escape(neighbors["path"]["title"])}》：'
                         + " · ".join(links) + '</p>')
    side = "".join(header) + _course_rail_actions_html(plan, out, cid, info)
    if cover:
        side += f'<figure class="course-cover">{cover_html_}</figure>'
    side += path_html
    parts = [f'<div class="course-layout"><aside class="course-side">{side}</aside><div class="course-main">']
    if info["broken"]:
        parts.append('<p class="small">课程源无法解析，只列出占位页面。</p>')
    if info.get("selection"):
        parts.append(render_selection(plan, info, info["selection"]))

    # The chapter list is the single section map: no second milestone list repeating
    # the same titles, step counts and anchors above it.

    # Chapters come before the start links: a learner can judge what the course teaches
    # without opening the player. Chapter 1 is open; other chapters start as one-line rows
    # and each result/prep is rendered once inside its own body.
    if info["chapters"]:
        chapter_html = []
        for index, chapter in enumerate(info["chapters"], 1):
            inner = []
            if chapter["prep"]:
                inner.append(f'<p class="small">{escape(chapter["prep"])}</p>')
            rows = []
            for number, step in enumerate(chapter["steps"], 1):
                sid = f"step-{index}-{number}"
                cmd = f' <code>{escape(str(step["cmd"]))}</code>' if step["cmd"] != "" else ""
                obj = f' <span class="small">{escape(str(step["object"]))}</span>' if step["object"] else ""
                rows.append(f'<li id="{sid}">{escape(str(step["title"]))}{cmd}{obj}'
                            f'<a class="anchor" href="#{sid}" aria-label="链接到第 {index} 章第 {number} 步">#</a></li>')
            inner.append(f'<ol class="steps">{"".join(rows)}</ol>')
            if chapter["result"]:
                inner.append(f'<p class="small">结果：{escape(chapter["result"])}</p>')
            open_attr = " open" if index == 1 else ""
            chapter_name = chapter["title"] or "未命名章节"
            # Collapsed summaries stay one line: result/prep live once inside the chapter
            # body instead of being duplicated as a hidden preview in the DOM.
            chapter_html.append(f'<details id="chapter-{index}"{open_attr}><summary>{index:02d}　{escape(chapter_name)}'
                                f' <small>{len(chapter["steps"])} 步</small></summary>{"".join(inner)}</details>')
        parts.append(f'<section id="course-chapters"><h2>课程章节 <small>{len(info["chapters"])} 章 · {steps} 步</small></h2>'
                     f'<p class="chapters-lead">按顺序完成全部章节，独立复现「{escape(title)}」；展开章节查看步骤，章末给出验收结果。</p>'
                     f'<div class="chapters">{"".join(chapter_html)}</div></section>')

    related = info.get("projects") or []
    if related:
        project_index = rel_url(out, plan.projects_out)
        cards = []
        for project in related:
            level = f'<span class="badge warn">{escape(project["level"])}</span> ' if project["level"] else ""
            checks = "；".join(escape(item) for item in project["checklist"])
            cards.append(
                f'<article class="release" id="practice-task-{escape(project["id"], quote=True)}">'
                f'<strong><a href="{escape(project_index, quote=True)}#project-{escape(project["id"], quote=True)}">'
                f'{escape(project["title"])} →</a></strong> {level}'
                f'<div><p class="small">{escape(project["goal"])}</p>'
                f'<p class="small">检查条件：{checks}</p></div></article>')
        parts.append('<section id="practice-task"><h2>学完之后的独立实践</h2>'
                     '<p class="small">离开逐步提示，把课程里的方法迁移到自己的变体任务；'
                     '完成后按检查条件逐项自查。</p>' + "".join(cards) + '</section>')
    parts.append('<details class="course-fold" id="practice-checklist">'
                 '<summary>练习检查清单 <small>4 条自查 · 跟练时对照</small></summary>'
                 '<p class="small">浏览器回放的是 Blender 生成的课程证据，不读取你本机 Blender 的操作，也不做实时评分；'
                 '下面是跟练时自查用的静态清单。</p><ul>'
                 '<li>每一章的“结果”是否与课程描述一致；</li>'
                 '<li>最终模型的比例、对称与开口方向是否正确；</li>'
                 '<li>是否删除了临时参考物体，并保存了 .blend 文件；</li>'
                 '<li>能否不看提示，独立重复关键章节的操作。</li></ul></details>')

    release_html = []
    if online:
        release_html.append('<p class="small">线上发布：离线 ZIP、成片、模型、校验清单等文件只在这里列一次；'
                            '下载离线 ZIP 解压后打开 index.html 即可离线跟练。清单见 releases.index.json。</p>')
        for row in online:
            links = " ".join(f'<a href="{escape(url, quote=True)}">{escape(label)}</a>' for label, url in row["links"])
            release_html.append(f'<div class="release"><strong>{escape(row["version"])}</strong> '
                                f'<small>{escape(row["status"])}</small><div>{links}</div></div>')
    if releases:
        ups = "../" * (out.count("/") + 1)
        release_html.append('<p class="small">本机发布包：来自本机 releases/ 目录，仅在本机打开 _site 时有效；'
                            '对外分发请用离线 ZIP 或上方线上发布。</p>')
        for _, version, folder in releases:
            entry = library.release_entry(folder, version)
            links = " ".join(
                f'<a href="{escape(ups + "releases/" + entry["folder"] + "/" + rel, quote=True)}">{escape(label)}</a>'
                for rel, label in entry["files"].items())
            release_html.append(f'<div class="release"><strong>V{escape(version)}</strong> '
                                f'<small>{escape(entry["status"])}</small><div>{links}</div></div>')
    if not release_html:
        release_html.append(f'<p class="small">尚无发布包。本地构建：<code>python studio.py build {escape(cid)}</code>，'
                            f'再 <code>python studio.py pack {escape(cid)} --version V1</code>。</p>')
    release_versions = []
    if online:
        release_versions.append("线上 " + "/".join(row["version"] for row in online))
    if releases:
        release_versions.append("本机 " + "/".join("V" + version for _, version, _folder in releases))
    release_note = f' <small>{escape("；".join(release_versions))}</small>' if release_versions else ""
    parts.append(f'<details class="course-fold" id="releases"><summary>课程文件与发布包{release_note}</summary>'
                 + "".join(release_html) + '</details>')

    # Engineering evidence stays complete, but folds after the learning path by default.
    if info.get("judgment"):
        parts.append(render_judgment(info, info["judgment"]))

    parts.append('</div></div>')
    description = info["summary"] or info["subtitle"] or None
    return render_shell(plan, out, title, "\n".join(parts), source=f"courses/{cid}/{cid}.json",
                        description=description, main_class="course-detail")
