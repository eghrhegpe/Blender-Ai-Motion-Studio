"""Source-backed practice on the existing course index."""
from html import escape
from urllib.parse import quote

from . import orbit, park_study, studio_study


def attach(course, source, root):
    builders = {'opus-atelier': {'lesson.html': orbit, 'interior.html': studio_study},
                'opus-park': {'park.html': park_study}}[source['adapter']]
    for page in course['pages']:
        study = builders[page['file']].build(root)
        path = study['file']
        if path not in source['files']:
            raise ValueError(f'Unreviewed exercise source: {path}')
        lines = (root / path).read_text(encoding='utf8').splitlines()
        refs = study['lines']
        if not refs or any(type(i) is not int or not 1 <= i <= len(lines) for i in refs):
            raise ValueError(f'Invalid practice references for {path}')
        label = {'lesson.html': '转动的环', 'park.html': '水轮'}.get(page['file'])
        step = next((i for i, row in enumerate(page['steps'], 1) if row['title'] == label), None)
        page['practice'] = dict(study, step=step, sha256=source['files'][path]['sha256'],
                                excerpts=[lines[i-1].strip() for i in refs])


def card(page, source):
    item = page['practice']
    path = item['file']
    url = (f"https://github.com/{source['repository']}/blob/{source['revision']}/"
           + quote(source['path'] + '/' + path))
    rows = ''.join(f'<div><a href="{escape(url)}#L{i}">L{i}</a> {escape(line)}</div>'
                   for i, line in zip(item['lines'], item['excerpts'], strict=True))
    anchor = (f"配合第 {item['step']} 步" if item['step'] else "同作品源码拓展 · 图册外")
    return f"""<article>
    <a href="{escape(page['file'])}">{escape(page['title'])} ↗</a>
    <small>{len(page['steps'])} 步 · {anchor}</small>
    <h2>{escape(item['title'])}</h2>
    <b>源码参数</b><p>{escape(item['parameter'])}</p>
    <details><summary>查看源码 · {escape(path)}</summary><pre>{rows}</pre></details>
    <b>教学推导</b><p>{escape(item['reason'])}</p>
    <section><b>换个参数试试</b><p>{escape(item['exercise'])}</p>
    <details><summary>展开参考答案</summary><p>{escape(item['answer'])}</p></details></section>
    </article>"""


STYLE = """
*{box-sizing:border-box}body{background:#101b25;color:#ebf2f6;margin:5vh auto;padding:0 5%;
max-width:970px;font:17px/1.7 system-ui;overflow-wrap:anywhere}
a,summary{color:#88e1c6;cursor:pointer;text-underline-offset:4px}
article{padding:clamp(16px,4vw,36px);background:#192936;border:1px solid #324955;
border-radius:18px;margin:24px 0}small{margin-left:12px;color:#aec4d1}
h2{font-size:1.4em}b{color:#eac785;font-size:.9em}
section,pre{background:#101b25;border-radius:10px;padding:16px}
pre{white-space:pre-wrap;word-break:break-word;font:14px/1.6 monospace}
p{margin:.4em 0 1em}article>details{margin-bottom:1.2em}
"""


def examples(matches, source):
    """Keep structural matches separate from worked answers."""
    if not matches:
        return ''
    groups = {}
    for match in matches:
        file = match['file']
        line = match['start']['line']
        column = match['start']['column'] + 1
        url = (f"https://github.com/{source['repository']}/blob/{source['revision']}/"
               + quote(source['path'] + '/' + file))
        code = escape(match['excerpt'])
        groups.setdefault(match['kind'], []).append(
            f'<details><summary>{escape(match["title"])} · {escape(file)} L{line} 第 {column} 列</summary>'
            f'<pre>{code}</pre><p>{escape(match["reason"])}</p>'
            f'<a href="{escape(url)}#L{line}">对照原文件 ↗</a></details>')
    return ('<article><h2>在源码里找同类写法</h2>'
            '<p>展开比较参数与公式。这里只识别语法结构，变量含义和实际效果需要结合上下文确认。</p>'
            + ''.join(''.join(group) for group in groups.values()) + '</article>')
