"""Script-free site preview of the shared theme and player preference registry."""
from html import escape
import json
import posixpath
from pathlib import Path
import re

import presentation
from site_common import register_asset, render_shell


def _pres_toggle_id(toggle):
    """Preview mirrors the viewer's stable checkbox id without reusing the live DOM id."""
    stem = toggle["id"][3:] if toggle["id"].startswith("opt") else toggle["key"]
    return "pres-" + stem.lower()


def _pres_rate_suffix(value):
    return f"{value:g}".replace(".", "")


def _pres_rate_id(value):
    return "pres-rate-" + _pres_rate_suffix(value)


PRESENTATION_CSS = r"""
.pres-callout{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem 1rem;margin:.8rem 0 1rem}
.pres-shot-fold{border:1px solid var(--line2);border-radius:.8rem;background:var(--surface2);padding:.55rem .85rem;margin:.9rem 0 1.1rem}
.pres-shot-fold>summary{cursor:pointer;font-size:.9rem;color:var(--soft)}
.pres-shot-fold>summary small,.pres-where>summary small{color:var(--muted);font-weight:400}
.pres-shot-fold .pres-shot{max-width:none;margin:.7rem 0 .2rem}
.pres-where{border:1px solid var(--line2);border-radius:.8rem;background:var(--surface2);padding:.55rem .85rem;margin:1.1rem 0 .4rem}
.pres-where>summary{cursor:pointer;font-weight:600}
.pres-where .cards{margin:.7rem 0 .2rem}
.pres-shot{max-width:58rem;margin:1rem 0 1.4rem}
.pres-shot img{width:100%;border:1px solid var(--line2)}
.pres-shot figcaption{font-size:.82rem;color:var(--muted);margin-top:.35rem}
.pres-demo{margin:1.2rem 0 1.8rem;padding:1rem;border:1px solid var(--line2);border-radius:1rem;background:var(--surface2);display:grid;gap:1rem}
.pres-demo-bar{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem 1rem}
.pres-demo-bar strong{font-size:.95rem}
.pres-theme-pills{display:flex;flex-wrap:wrap;gap:.4rem}
.pres-theme-pills label{display:flex;align-items:center;gap:.4rem;border:1px solid var(--line2);background:var(--surface);border-radius:999px;padding:.25rem .75rem;cursor:pointer;font-size:.86rem}
.pres-theme-pills input{accent-color:var(--accent);margin:0}
.pres-swatch{width:.7rem;height:.7rem;border-radius:50%;display:inline-block;border:2px solid transparent}
.pres-demo:has(#pres-theme-studio:checked) label[for="pres-theme-studio"],
.pres-demo:has(#pres-theme-classroom:checked) label[for="pres-theme-classroom"],
.pres-demo:has(#pres-theme-minimal:checked) label[for="pres-theme-minimal"]{border-color:var(--accent);background:var(--accent-soft);font-weight:600}
.pres-grid{display:grid;grid-template-columns:minmax(0,2.2fr) minmax(15rem,1fr);gap:1rem;align-items:start}
.pres-workspace{font-family:system-ui,-apple-system,"Segoe UI","Noto Sans CJK SC","PingFang SC","Microsoft YaHei",sans-serif;background:var(--p-bg);color:var(--p-text);border:1px solid var(--p-rule);border-radius:var(--p-radius);padding:1rem;display:grid;gap:.8rem;min-width:0;transition:background .18s,color .18s,border-color .18s}
.pres-head{display:flex;align-items:center;gap:.7em;flex-wrap:wrap}
.pres-brand{font:700 .7em Arial,sans-serif;letter-spacing:.12em;color:var(--p-primary)}
.pres-head h2{font-size:1.4em;line-height:1.2;margin:0;padding:0;border:0;font-family:inherit;color:var(--p-text)}
.pres-chip{font-size:.8em;background:var(--p-button);border:1px solid var(--p-rule);border-radius:7px;padding:.3em .65em;color:var(--p-text);white-space:nowrap}
.pres-chip.primary{background:var(--p-primary);color:var(--p-bg);border-color:var(--p-primary)}
.pres-progress{margin-left:auto;font-family:ui-monospace,"SFMono-Regular",Consolas,monospace;color:var(--p-primary);font-size:1.05em;white-space:nowrap}
.pres-pair{display:grid;grid-template-columns:1.12fr .88fr;gap:.75em}
.pres-card{background:var(--p-surface);border:1px solid var(--p-rule);border-radius:calc(var(--p-radius) + 1px);overflow:hidden;min-width:0;display:flex;flex-direction:column}
.pres-card-head{display:flex;align-items:center;gap:.5em;padding:.55em .9em;font-size:.84em;color:var(--p-secondary)}
.pres-card-head b{color:var(--p-text);margin-right:auto;font-size:1em}
.pres-card-head b:before{content:"";display:inline-block;width:.45em;height:.45em;border-radius:50%;background:var(--p-primary);margin-right:.5em;vertical-align:.08em}
.pres-stage{position:relative;flex:1;display:grid;grid-template-columns:1.05fr .95fr;overflow:hidden;background:radial-gradient(ellipse at 45% 40%,var(--p-surface),var(--p-panel) 78%);min-height:11em}
.pres-stage-left{padding:7% 6%;display:flex;flex-direction:column;justify-content:center;gap:.5em;min-width:0}
.pres-stage-kicker{font-size:.66em;letter-spacing:.1em;color:var(--p-primary);font-weight:700}
.pres-stage-title{font-size:1.75em;line-height:1.12;font-weight:700;color:var(--p-text)}
.pres-stage-sub{font-size:.74em;color:var(--p-secondary);line-height:1.45}
.pres-hints{border-left:2px solid var(--p-accent);padding-left:.55em;color:var(--p-secondary);font-size:.76em;line-height:1.45}
.pres-side{background:var(--p-panel);border-left:1px solid var(--p-rule);padding:7% 8%;display:flex;flex-direction:column;justify-content:center;gap:.5em;min-width:0}
.pres-side-kicker{font-size:.66em;color:var(--p-primary);letter-spacing:.03em}
.pres-side h3{font-size:1.2em;line-height:1.25;margin:0 0 .15em;color:var(--p-text);font-family:inherit;display:block;white-space:normal}
.pres-keyhud{display:grid;gap:.3em}
.pres-keyrow{display:flex;align-items:center;gap:.5em}
.pres-key{min-width:4em;text-align:center;border-radius:var(--p-key-radius);padding:.28em .5em;font-family:ui-monospace,monospace;font-size:.82em;font-weight:600;background:var(--p-cap-done);color:var(--p-primary);border:2px solid transparent;white-space:nowrap}
.pres-key.lit{background:var(--p-accent);color:var(--p-on-accent);border-color:var(--p-cap-press)}
.pres-keyrow span:last-child{font-size:.72em;color:var(--p-secondary);line-height:1.3}
.pres-view{flex:1;display:grid;place-items:center;padding:1em;min-height:11em;background:radial-gradient(ellipse at 55% 42%,var(--p-surface),var(--p-panel) 78%)}
.pres-svg{width:78%;max-width:15em;height:auto;display:block}
.pres-svg .top{fill:var(--p-accent);opacity:.9}
.pres-svg .left{fill:var(--p-primary);opacity:.72}
.pres-svg .right{fill:var(--p-primary);opacity:.4}
.pres-svg .edge{fill:none;stroke:var(--p-primary);stroke-width:2;stroke-linejoin:round}
.pres-progressline{height:.35em;border-radius:999px;background:var(--p-rule);overflow:hidden}
.pres-progressline i{display:block;width:38%;height:100%;background:var(--p-primary)}
.pres-bar{display:flex;flex-wrap:wrap;align-items:center;gap:.45em;font-size:.82em}
.pres-bar .grow{margin-left:auto}
.pres-steps{display:flex;flex-wrap:wrap;gap:.45em;font-size:.8em}
.pres-step{flex:1 1 9em;min-width:8em;background:var(--p-surface);border:1px solid var(--p-rule);border-radius:calc(var(--p-radius) * .6);padding:.45em .6em}
.pres-step b{display:block;color:var(--p-text);font-weight:600}
.pres-step span{color:var(--p-secondary);font-size:.9em}
.pres-step.active{border-color:var(--p-primary);background:var(--p-highlight);color:var(--p-highlight-text)}
.pres-step.active span{color:var(--p-highlight-text);opacity:.85}
.pres-foot{color:var(--p-secondary);font-size:.74em;line-height:1.5;margin:0}
.pres-loop-on{display:none}
.pres-rate-v{display:none}
.pres-settings{background:var(--panel);border:1px solid var(--line2);border-radius:.8rem;padding:.9rem 1rem;display:grid;gap:.75rem;font-size:.9rem}
.pres-settings h3{margin:0;font-size:1rem;display:flex;justify-content:space-between;align-items:center;gap:.5rem}
.pres-tag{font-size:.72rem;color:var(--muted);border:1px solid var(--line2);border-radius:999px;padding:.1rem .5rem;font-weight:400;white-space:nowrap}
.pres-settings fieldset{border:0;margin:0;padding:0;display:grid;gap:.35rem}
.pres-settings legend{color:var(--muted);font-size:.82rem;margin-bottom:.1rem;padding:0}
.pres-opts{display:flex;flex-wrap:wrap;gap:.35rem .9rem}
.pres-opts label{display:flex;align-items:center;gap:.4rem;cursor:pointer;font-size:.88rem}
.pres-settings input{accent-color:var(--link);width:1rem;height:1rem;margin:0}
.pres-settings .note{color:var(--muted);font-size:.8rem;line-height:1.55;margin:0}
.pres-theme-notes{display:grid;grid-template-columns:repeat(auto-fit,minmax(14rem,1fr));gap:.7rem;margin:.8rem 0 1.2rem}
.pres-theme-notes div{border:1px solid var(--line2);background:var(--surface);border-radius:.7rem;padding:.7rem .85rem}
.pres-theme-notes dt{font-weight:700;font-size:.95rem}
.pres-theme-notes dd{margin:.2rem 0 0;color:var(--muted);font-size:.86rem;line-height:1.55}
@media(max-width:900px){.pres-grid{grid-template-columns:1fr}}
@media(max-width:680px){.pres-pair{grid-template-columns:1fr}.pres-stage{grid-template-columns:1fr}.pres-side{border-left:0;border-top:1px solid var(--p-rule)}}
@media print{.pres-demo,.pres-shot{break-inside:avoid}}
""".strip()


def _load_presentation_themes(root):
    """Read declarative theme presets; field names come from engine/presentation.py."""
    themes = {}
    for theme_id in presentation.THEME_IDS:
        path = Path(root) / "engine" / "themes" / f"{theme_id}.json"
        if not path.is_file():
            raise ValueError(f"presentation preview: missing theme file {path}")
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as error:
            raise ValueError(f"presentation preview: unreadable theme {theme_id}: {error}") from error
        if not isinstance(doc, dict) or doc.get("schema") != presentation.SCHEMA or doc.get("id") != theme_id:
            raise ValueError(f"presentation preview: theme {theme_id} must declare schema {presentation.SCHEMA} and matching id")
        colors = doc.get("colors")
        if not isinstance(colors, dict):
            raise ValueError(f"presentation preview: theme {theme_id} colors must be an object")
        clean_colors = {}
        for key in presentation.COLOR_KEYS:
            value = colors.get(key)
            if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
                raise ValueError(f"presentation preview: theme {theme_id} color {key} must be #rrggbb")
            clean_colors[key] = value
        shape = doc.get("shape")
        if not isinstance(shape, dict):
            raise ValueError(f"presentation preview: theme {theme_id} shape must be an object")
        radius, key_radius = shape.get("radius"), shape.get("key_radius")
        if not isinstance(radius, int) or isinstance(radius, bool) or not 0 <= radius <= 64:
            raise ValueError(f"presentation preview: theme {theme_id} shape.radius must be 0..64")
        if not isinstance(key_radius, int) or isinstance(key_radius, bool) or not 0 <= key_radius <= 64:
            raise ValueError(f"presentation preview: theme {theme_id} shape.key_radius must be 0..64")
        themes[theme_id] = {
            "label": str(doc.get("label") or theme_id),
            "description": str(doc.get("description") or ""),
            "colors": clean_colors,
            "shape": {"radius": radius, "key_radius": key_radius},
        }
    return themes


def _presentation_theme_rule(theme):
    decls = [f"{name}:{value}" for name, value in presentation.color_css_vars(theme["colors"], "--p-").items()]
    decls.append(f"--p-radius:{theme['shape']['radius']}px")
    decls.append(f"--p-key-radius:{theme['shape']['key_radius']}px")
    return ";".join(decls)


def _presentation_preference_css():
    """Preview rules generated from the canonical viewer-preference registry."""
    default_px = next(item["px"] for item in presentation.UI_SIZES if item["id"] == presentation.DEFAULT_UI_SIZE)
    rules = [f".pres-workspace{{font-size:{default_px}}}"]
    for item in presentation.UI_SIZES:
        rules.append(f".pres-demo:has(#pres-size-{item['id']}:checked) .pres-workspace{{font-size:{item['px']}}}")
    for toggle in presentation.PREF_TOGGLES:
        input_id = _pres_toggle_id(toggle)
        if toggle["key"] == "hints":
            rules.append(f".pres-demo:has(#{input_id}:not(:checked)) .pres-hints{{display:none}}")
        elif toggle["key"] == "keyHud":
            rules.append(f".pres-demo:has(#{input_id}:not(:checked)) .pres-keyhud{{display:none}}")
        elif toggle["key"] == "contrast":
            decls = ";".join(f"{name}:{value}" for name, value in presentation.high_contrast_css_vars("--p-").items())
            rules.append(f".pres-demo:has(#{input_id}:checked) .pres-workspace{{{decls};border-width:2px}}")
        elif toggle["key"] == "loop":
            rules.append(f".pres-demo:has(#{input_id}:checked) .pres-loop-on{{display:inline}}")
            rules.append(f".pres-demo:has(#{input_id}:checked) .pres-loop-off{{display:none}}")
        else:
            raise ValueError(f"presentation preview: no CSS rule for viewer preference {toggle['key']!r}")
    for item in presentation.RATES:
        suffix = _pres_rate_suffix(item["value"])
        rules.append(f".pres-demo:has(#{_pres_rate_id(item['value'])}:checked) .pres-rate-v.r{suffix}{{display:inline}}")
    return "\n".join(rules)


PRESENTATION_CSS_FILE = "presentation.css"


def _token_rules(themes):
    default_theme = presentation.DEFAULT_THEME
    rules = [".pres-workspace{" + _presentation_theme_rule(themes[default_theme]) + "}"]
    for theme_id in presentation.THEME_IDS:
        if theme_id == default_theme:
            continue
        rules.append(f".pres-demo:has(#pres-theme-{theme_id}:checked) .pres-workspace{{"
                     + _presentation_theme_rule(themes[theme_id]) + "}")
    return rules


def presentation_css(plan):
    """Single external stylesheet for the script-free presentation preview page."""
    themes = _load_presentation_themes(plan.root)
    return "\n".join([*_token_rules(themes), _presentation_preference_css(), PRESENTATION_CSS]) + "\n"


def render_presentation_preview(plan):
    """Script-free online preview of the Presentation System themes and player preferences."""
    out = plan.presentation_out
    conf = plan.presentation_conf
    title = plan.page_titles["presentation"]
    themes = _load_presentation_themes(plan.root)
    default_theme = presentation.DEFAULT_THEME

    pills = []
    notes = []
    for theme_id in presentation.THEME_IDS:
        theme = themes[theme_id]
        colors = theme["colors"]
        checked = " checked" if theme_id == default_theme else ""
        role = presentation.THEME_ROLES[theme_id]
        label = f'{theme["label"]} · {role}'
        pills.append(
            f'<label for="pres-theme-{theme_id}"><input type="radio" id="pres-theme-{theme_id}" name="pres-theme"{checked}>'
            f'<span class="pres-swatch" style="background:{colors["background"]};border-color:{colors["accent"]}" aria-hidden="true"></span>'
            f'{escape(label)}</label>')
        notes.append(f'<div><dt>{escape(theme["label"])} · {escape(role)}</dt>'
                     f'<dd>{escape(theme["description"])}</dd></div>')

    size_controls = []
    for item in presentation.UI_SIZES:
        checked = " checked" if item["id"] == presentation.DEFAULT_UI_SIZE else ""
        size_controls.append(
            f'<label for="pres-size-{item["id"]}"><input type="radio" name="pres-size" '
            f'id="pres-size-{item["id"]}"{checked}> {escape(item["label"])}</label>')
    toggle_controls = []
    for toggle in presentation.PREF_TOGGLES:
        input_id = _pres_toggle_id(toggle)
        checked = " checked" if toggle["default"] else ""
        toggle_controls.append(
            f'<label for="{input_id}"><input type="checkbox" id="{input_id}"{checked}> {escape(toggle["label"])}</label>')
    rate_controls = []
    for item in presentation.RATES:
        input_id = _pres_rate_id(item["value"])
        checked = " checked" if item["value"] == presentation.DEFAULT_RATE else ""
        rate_controls.append(
            f'<label for="{input_id}"><input type="radio" name="pres-rate" id="{input_id}"{checked}> {escape(item["label"])}</label>')
    rate_spans = "".join(
        f'<span class="pres-rate-v r{_pres_rate_suffix(item["value"])}">{escape(item["label"])}</span>'
        for item in presentation.RATES)

    shot = ""
    if conf.get("image"):
        src = register_asset(plan, out, conf["image"])
        caption = conf.get("image_caption") or ""
        shot = (f'<details class="pres-shot-fold"><summary>真实跟练页实拍（Classroom 主题）</summary>'
                f'<figure class="pres-shot"><img src="{escape(src, quote=True)}" '
                f'alt="{escape(conf.get("image_alt") or "跟练页播放设置实拍", quote=True)}" loading="lazy">'
                f'<figcaption>{escape(caption)}</figcaption></figure></details>')

    body = f'''<p class="eyebrow">Motion Studio Presentation System · V1 在线预览</p>
<h1>{escape(title)}</h1>
<p class="lede">同一份课程内容，换一个导出主题就换一种视觉语言；在浏览器里还能按自己的习惯调整字号、提示、对比度、单步循环和速度。下面是无脚本的交互预览，点选即可查看效果。</p>
{shot}
<section class="pres-demo" aria-label="主题与播放设置交互预览">
  <div class="pres-demo-bar"><strong>导出主题（制作者偏好）</strong><div class="pres-theme-pills">{''.join(pills)}</div></div>
  <div class="pres-grid">
    <div class="pres-workspace">
      <div class="pres-head"><span class="pres-brand">MOTION STUDIO / BLENDER</span><h2>方块</h2><span class="pres-chip primary">播放设置</span><span class="pres-progress">02 / 03</span></div>
      <div class="pres-pair">
        <div class="pres-card">
          <div class="pres-card-head"><b>操作演示</b><span>0:00 / 0:14 · F 00042</span></div>
          <div class="pres-stage">
            <div class="pres-stage-left">
              <div class="pres-stage-kicker">BLENDER / 建模练习 01</div>
              <div class="pres-stage-title">方块</div>
              <div class="pres-stage-sub">从基础几何体开始</div>
              <div class="pres-hints">当前操作：拉长方块 — 沿 X 轴缩放 1.4 倍，回车确认。</div>
            </div>
            <div class="pres-side">
              <div class="pres-side-kicker">形状 / 拉长方块</div>
              <h3>拉长方块</h3>
              <div class="pres-keyhud">
                <div class="pres-keyrow"><span class="pres-key lit">S</span><span>缩放</span></div>
                <div class="pres-keyrow"><span class="pres-key">X</span><span>沿 X 轴</span></div>
                <div class="pres-keyrow"><span class="pres-key">回车</span><span>确认 1.4</span></div>
              </div>
            </div>
          </div>
        </div>
        <div class="pres-card">
          <div class="pres-card-head"><b>成品预览</b><span>整体 · 1 件</span></div>
          <div class="pres-view">
            <svg class="pres-svg" viewBox="0 0 240 140" role="img" aria-label="三维方块示意">
              <polygon class="top" points="70,32 168,18 204,44 106,60"/><polygon class="left" points="70,32 106,60 106,118 70,88"/><polygon class="right" points="106,60 204,44 204,102 106,118"/>
              <polygon class="edge" points="70,32 168,18 204,44 204,102 106,118 70,88"/>
            </svg>
          </div>
        </div>
      </div>
      <div class="pres-progressline" aria-hidden="true"><i></i></div>
      <div class="pres-bar"><span class="pres-chip">−1 帧</span><span class="pres-chip">+1 帧</span><span class="pres-chip">上一步</span><span class="pres-chip">重播本步</span><span class="pres-chip primary">下一步</span><span class="pres-chip">连续播放 ▾</span><span class="pres-chip">速度 {rate_spans}</span><span class="grow">拉长方块 · S → X → 1.4 → 回车</span><span class="pres-loop">单步循环：<span class="pres-loop-on">开</span><span class="pres-loop-off">关</span></span></div>
      <div class="pres-steps"><span class="pres-step"><b>01 添加方块</b><span>Shift+A → 网格 → 立方体</span></span><span class="pres-step"><b>02 压薄方块</b><span>S → Z → 0.3 → 回车</span></span><span class="pres-step active"><b>03 拉长方块</b><span>S → X → 1.4 → 回车</span></span></div>
      <p class="pres-foot">空格播放或暂停 · 左右方向键逐帧查看 · 黄色提示目标边，橙色为当前选区 · 此页为界面示意预览，不是视频截图</p>
    </div>
    <aside class="pres-settings" aria-label="播放设置预览">
      <h3>播放设置 <span class="pres-tag">观看者偏好</span></h3>
      <fieldset><legend>显示字号</legend><div class="pres-opts">
        {''.join(size_controls)}
      </div></fieldset>
      <fieldset><legend>显示选项</legend><div class="pres-opts">
        {''.join(toggle_controls)}
      </div></fieldset>
      <fieldset><legend>播放速度</legend><div class="pres-opts">
        {''.join(rate_controls)}
      </div></fieldset>
      <p class="note">此页不用脚本，点选即可看外观变化。真实跟练页在右上角「播放设置」中提供同样选项，并把偏好写入浏览器 localStorage（<code>{escape(presentation.PREF_STORAGE_KEY)}</code>），不会重新编码视频；导出主题由 <code>--theme</code> 决定。</p>
    </aside>
  </div>
</section>
<h2>三套导出主题</h2>
<dl class="pres-theme-notes">{''.join(notes)}</dl>
<details class="pres-where"><summary>在哪里打开真实跟练页 <small>4 种方式</small></summary>
<div class="cards">
  <article class="card"><h3>在线跟练（Pages 课程产物）</h3><p>由 Pages 直接消费的 <code>artifacts.index.json</code> 驱动：构建流水线校验资产 SHA-256 后自动镜像到跟练中心，发布后即可直接打开跟练。</p><p><a href="../practice/index.html">查看跟练中心 →</a></p></article>
  <article class="card"><h3>GitHub Release（可选归档）</h3><p>可选的正式归档与下载出口，登记在 <code>releases.index.json</code>；它不再是 Pages 在线跟练的前置条件。</p></article>
  <article class="card"><h3>本地构建（开发者预览）</h3><p>独立的开发者预览流程：在仓库根目录运行 <code>python studio.py build block --theme classroom</code>，打开 <code>build/block/output/block/index.html</code>，点右上角「播放设置」。</p></article>
  <article class="card"><h3>换主题重新导出</h3><p><code>--theme studio|classroom|minimal</code> 或自定义主题 JSON；主视频、GIF/WebP/竖屏和页面 CSS 共用同一份主题 Token。</p><p><a href="../dev/README.html">主题与字体说明 →</a></p></article>
</div>
</details>'''
    css_href = posixpath.relpath(posixpath.join(posixpath.dirname(out), PRESENTATION_CSS_FILE),
                                 posixpath.dirname(out) or ".")
    return render_shell(plan, out, title, body, description=conf.get("description"), main_class="wide",
                        head_extra=f'<link rel="stylesheet" href="{css_href}">')
