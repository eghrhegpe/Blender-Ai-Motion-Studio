"""Home page rendering for the static site."""
from html import escape
import re

from site_common import (
    _is_text,
    course_card,
    normalize,
    ordered_ready_courses,
    register_asset,
    rel_url,
    render_shell,
)


def _home_projects(plan, infos):
    """Validated project rows for the home 'independent creation' screen."""
    conf = plan.projects_conf
    if not conf or not plan.projects_out:
        return []
    data = plan.projects_data
    rows = data.get("projects")
    if not isinstance(rows, list):
        raise ValueError("projects: projects must be a list")
    out = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("projects: every project must be an object")
        pid = row.get("id")
        if not isinstance(pid, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", pid):
            raise ValueError(f"projects: invalid project id {pid!r}")
        for key in ("title", "goal", "start"):
            if not _is_text(row.get(key)):
                raise ValueError(f"projects: {pid} needs a non-empty {key}")
        cid = row.get("course")
        info = infos.get(cid) if isinstance(cid, str) else None
        if info is None or info["hidden"]:
            raise ValueError(f"projects: {pid} references unknown or hidden course {cid!r}")
        checklist = row.get("checklist")
        if not isinstance(checklist, list) or not checklist or not all(isinstance(x, str) for x in checklist):
            raise ValueError(f"projects: {pid} needs a non-empty checklist list")
        out.append({
            "id": pid,
            "title": row["title"].strip(),
            "goal": row["goal"].strip(),
            "level": row["level"].strip() if isinstance(row.get("level"), str) else "",
            "check": checklist[0].strip(),
            "info": info,
        })
    return out


def _home_kicker(number, text):
    return f'<p class="home-kicker"><span>{escape(number)}</span>{escape(text)}</p>'


def render_home(plan, infos, categories, assignments):
    out = plan.home_out
    home = plan.home

    def nav_href(target):
        target_out, _label = plan.nav_target(target)
        return rel_url(out, target_out)

    # Derived proof numbers: only what helps a new learner decide (course count + ready now)
    visible_courses = sum(1 for info in infos.values() if info.get("listed", not info["hidden"]))
    projects = _home_projects(plan, infos)
    ready_ids = ordered_ready_courses(plan, infos)
    ready_courses = [(cid, plan.mirror[cid]) for cid in ready_ids]

    hero_art = ""
    if home.get("hero_image"):
        src = register_asset(plan, out, normalize(home["hero_image"]))
        caption = home.get("hero_caption")
        cap = f"<figcaption>{escape(caption)}</figcaption>" if caption else ""
        hero_art = (f'<figure class="hero-art"><img src="{escape(src, quote=True)}" '
                    f'alt="{escape(home.get("hero_alt") or home["headline"], quote=True)}">{cap}</figure>')
    ctas = "".join(
        f'<a class="btn {"primary" if index == 0 else ""}" href="{escape(nav_href(cta["target"]), quote=True)}">'
        f'{escape(cta["label"])}</a>' for index, cta in enumerate(home.get("ctas", [])))
    stats = [f'<li><b>{visible_courses}</b> 门课程</li>']
    if ready_courses:
        stats.append(f'<li><b>{len(ready_courses)}</b> 门有跟练页</li>')
    parts = [f'<section class="hero"><div class="hero-copy"><p class="eyebrow">{escape(home.get("eyebrow") or plan.manifest["title"])}</p>'
             f'<h1>{escape(home["headline"])}</h1><p class="lede">{escape(home["subheadline"])}</p>'
             f'<div class="cta-row">{ctas}</div><ul class="hero-stats">{"".join(stats)}</ul></div>{hero_art}</section>']

    # 2) Featured works: a curated preview, not a second course catalogue
    featured_ids = home.get("featured") or []
    featured_cards = []
    for cid in featured_ids:
        info = infos.get(cid)
        if info is None or not info.get("listed", not info["hidden"]):
            raise ValueError(f"site.json: home.featured names unknown, hidden or archived course {cid!r}")
        featured_cards.append(course_card(plan, out, info, categories, assignments, outcome=True, eager=True))
    explore_head = (f'<div class="sec-head home-head"><div>{_home_kicker("02", "精选作品")}'
                    f'<h2>{escape(home.get("showcase_title") or "从真实作品出发选课")}</h2>'
                    f'<p class="sec-lead">{escape(home.get("showcase_lead") or "每张卡片都是一件真实渲染的成品；难度、步数与学习成果从课程源实时派生。")}</p></div>'
                    f'<a class="small" href="{escape(rel_url(out, plan.course_index_out), quote=True)}">浏览全部课程 →</a></div>')
    explore_html = [f'<section class="home-section" id="courses-showcase">{explore_head}']
    if featured_cards:
        explore_html.append(f'<div class="course-grid">{"".join(featured_cards)}</div>')
    explore_html.append('</section>')
    parts.append("".join(explore_html))

    # 3) Teaching difference: real step frames from one model, then the mechanism claims
    compare = home.get("compare") or {}
    why = home.get("why") or []
    if compare or why:
        cmp_parts = ['<section class="home-section" id="teaching-difference">']
        if compare:
            cmp_parts.append(
                f'<div class="sec-head home-head"><div>{_home_kicker("03", "教学差异")}'
                f'<h2>{escape(compare.get("title") or "不是背快捷键，是看懂几何怎么变")}</h2>'
                f'<p class="sec-lead">{escape(compare.get("lead") or "")}</p></div></div>')
        strip = compare.get("strip")
        sheet = compare.get("sheet")
        if strip or sheet:
            cmp_parts.append('<div class="compare-board">')
        if strip:
            frames = strip.get("frames") or []
            figs = []
            for frame in frames:
                src = register_asset(plan, out, normalize(frame["image"]))
                step = f'<span class="compare-step">{escape(frame["step"])}</span>' if frame.get("step") else ""
                figs.append(
                    f'<li><figure><img src="{escape(src, quote=True)}" alt="{escape(frame["label"], quote=True)}" loading="lazy">'
                    f'<figcaption>{step}<span class="compare-label">{escape(frame["label"])}</span></figcaption></figure></li>')
            note = f'<p class="compare-note">{escape(strip["note"])}</p>' if strip.get("note") else ""
            cmp_parts.append(
                f'<div class="compare-case"><div class="compare-case-head"><h3>{escape(strip.get("title") or "同一个模型，从初始形态到最终几何")}</h3>{note}</div>'
                f'<ol class="compare-strip">{"".join(figs)}</ol></div>')
        if sheet:
            src = register_asset(plan, out, normalize(sheet["image"]))
            note = f'<p>{escape(sheet["note"])}</p>' if sheet.get("note") else ""
            link = ""
            cid = sheet.get("course")
            if cid:
                info = infos.get(cid)
                if info is None or info["hidden"]:
                    raise ValueError(f"site.json: home.compare.sheet.course is unknown or hidden: {cid!r}")
                link = (f'<a class="small" href="{escape(rel_url(out, plan.course_out[cid]), quote=True)}">'
                        f'看完整课程 →</a>')
            cmp_parts.append(
                f'<div class="compare-case compare-split"><figure class="compare-sheet">'
                f'<img src="{escape(src, quote=True)}" alt="{escape(sheet.get("alt") or sheet.get("title") or "", quote=True)}" loading="lazy"></figure>'
                f'<div class="compare-sheet-copy"><span class="badge">{escape(sheet.get("badge") or "真实操作画面")}</span>'
                f'<h3>{escape(sheet.get("title") or "")}</h3>{note}{link}</div></div>')
        if strip or sheet:
            cmp_parts.append('</div>')
        if why:
            cards = "".join(f'<div><h3>{escape(item["title"])}</h3><p>{escape(item["text"])}</p></div>' for item in why)
            cmp_parts.append(f'<h3 class="home-subhead">为什么这里的课程不同</h3><div class="why">{cards}</div>')
        cmp_parts.append('</section>')
        parts.append("".join(cmp_parts))
    elif why:
        cards = "".join(f'<div><h3>{escape(item["title"])}</h3><p>{escape(item["text"])}</p></div>' for item in why)
        parts.append(f'<section class="home-section"><h2>为什么这里的课程不同</h2><div class="why">{cards}</div></section>')

    # 4) Online practice: one real screenshot + direct start links (no second catalogue)
    practice_parts = ['<section class="home-section" id="practice">']
    practice_parts.append(
        f'<div class="sec-head home-head"><div>{_home_kicker("04", "跟练页")}'
        f'<h2>{escape(home.get("practice_title") or "打开页面，直接跟练")}</h2>'
        f'<p class="sec-lead">{escape(home.get("practice_lead") or "左侧操作演示，右侧同步三维模型，下方时间线与逐步操作：看清这一步到底改了什么。")}</p></div></div>')
    if home.get("practice_image"):
        src = register_asset(plan, out, normalize(home["practice_image"]))
        caption = home.get("practice_caption")
        cap = f"<figcaption>{escape(caption)}</figcaption>" if caption else ""
        practice_parts.append(
            f'<figure class="practice-shot"><img src="{escape(src, quote=True)}" '
            f'alt="{escape(home.get("practice_alt") or "跟练页真实界面", quote=True)}" loading="lazy">{cap}</figure>')
    practice_ctas = []
    if ready_ids:
        first = ready_ids[0]
        practice_ctas.append(f'<a class="btn primary" href="{escape(rel_url(out, f"learn/{first}/index.html"), quote=True)}">'
                             f'打开《{escape(infos[first]["title"])}》跟练页 →</a>')
        for cid in ready_ids[1:3]:
            practice_ctas.append(f'<a class="btn small" href="{escape(rel_url(out, f"learn/{cid}/index.html"), quote=True)}">'
                                 f'《{escape(infos[cid]["title"])}》</a>')
    elif plan.practice_out:
        practice_ctas.append(f'<a class="btn primary" href="{escape(rel_url(out, plan.practice_out), quote=True)}">查看跟练页 →</a>')
    if plan.practice_out and ready_ids:
        practice_ctas.append(f'<a class="small" href="{escape(rel_url(out, plan.practice_out), quote=True)}">'
                             f'查看全部 {len(ready_ids)} 门有跟练页 →</a>')
    if practice_ctas:
        practice_parts.append(f'<div class="cta-row">{"".join(practice_ctas)}</div>')
    practice_parts.append('</section>')
    parts.append("".join(practice_parts))

    # 5) Independent creation: compact teaser list, details live on the projects page
    if projects and plan.projects_out:
        project_items = []
        for project in projects[:4]:
            info = project["info"]
            href = rel_url(out, plan.projects_out) + f"#project-{project['id']}"
            level = f' <span class="small">· {escape(project["level"])}</span>' if project["level"] else ""
            project_items.append(
                f'<li><a href="{escape(href, quote=True)}">{escape(project["title"])} →</a>{level}'
                f'<p>{escape(project["goal"])}</p></li>')
        lead = (plan.projects_conf.get("description") or "把课程里学会的结构迁移到变体任务，按检查清单独立完成一件作品。")
        parts.append(
            f'<section class="home-section" id="projects-showcase">'
            f'<div class="sec-head home-head"><div>{_home_kicker("05", "独立创作")}'
            f'<h2>{escape(home.get("projects_title") or "学完之后，独立完成一件作品")}</h2>'
            f'<p class="sec-lead">{escape(lead)}</p></div>'
            f'<a class="small" href="{escape(rel_url(out, plan.projects_out), quote=True)}">查看全部作品任务 →</a></div>'
            f'<ul class="home-teasers">{"".join(project_items)}</ul></section>')

    return render_shell(plan, out, plan.manifest["title"], "\n".join(parts),
                        main_class="wide home-page")
