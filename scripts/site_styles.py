"""Static-site CSS resource (extracted from site_build.py).

Served once as ``site.css`` and linked from every generated page instead of being
inlined into each HTML document. Edit styles here; page rendering lives in
site_home/site_course/site_docs.
"""

SITE_CSS = "site.css"

# Online-only legacy player policy; the registered Release remains immutable.
# The intrinsic video ratio wins once metadata is available. A viewport-height
# ceiling keeps a vertical film from taking over a narrow window, and contain
# preserves every source pixel even when the available box differs from its ratio.
ORIGINAL_MEDIA_CSS = """
html[data-view-layout] video#v,video#v{
  width:100%;height:auto;max-width:100%;aspect-ratio:auto 16/9;
  max-height:62vh;max-height:62dvh;object-fit:contain;object-position:center;
  background:#0b1116
}
html[data-view-layout="demo"] video#v{max-height:72vh;max-height:72dvh}
@media(max-width:950px){
  html:not([data-study-mode="practice"]) .settings fieldset.settings-layout{display:block}
  html[data-view-layout="demo"]:not([data-study-mode="practice"]) .pair>section:nth-child(2),
  html[data-view-layout="model"]:not([data-study-mode="practice"]) .pair>section:nth-child(1){display:none}
}
""".strip() + "\n"
FAVICON_FILE = "favicon.svg"
FAVICON_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
               '<rect width="32" height="32" rx="7" fill="#0f766e"/>'
               '<path d="M9 22 16 8 23 22Z" fill="#f8fafc"/></svg>')

STYLE = """
:root{color-scheme:dark;--bg:#10171e;--panel:#0d1319;--surface:#141f27;--surface2:#121c23;--code:#1b2a33;--pre:#0d151b;--th:#16222b;--line:#24343e;--line2:#2a3a44;--fg:#e9f2f4;--soft:#c3d2d8;--muted:#8fa3ad;--faint:#7f949f;--link:#8ce4db;--accent:#f2a65a;--accent-soft:#3a2a1d;--lead:#37515b;--ok:#7fe0b0;--warn:#f2a65a;--bad:#f08a8a;background:var(--bg);color:var(--fg);font:16px/1.65 system-ui,-apple-system,"Segoe UI","Noto Sans CJK SC","PingFang SC","Microsoft YaHei",sans-serif}
@media (prefers-color-scheme:light){:root{color-scheme:light;--bg:#f6f8fa;--panel:#eaeff3;--surface:#ffffff;--surface2:#fbfdfe;--code:#eceff2;--pre:#f1f4f6;--th:#eaeff3;--line:#d5dde3;--line2:#cfd8df;--fg:#16232b;--soft:#33444e;--muted:#5b6b75;--faint:#66757f;--link:#0b6e66;--accent:#b4611a;--accent-soft:#f7ead9;--lead:#9db3bd;--ok:#137a52;--warn:#a45a12;--bad:#a13a3a}}
*{box-sizing:border-box}body{margin:0}
a{color:var(--link);text-decoration:none}a:hover{text-decoration:underline}a:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
/* 顶栏只有三段：品牌 / 主链接 / 文档菜单。三者都在同一行内换行，不绝对定位、
   不做横向滚动条，所以任何宽度下最后一项（Arachne 作品）都不会被裁掉。 */
header.top{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem 1.2rem;padding:.8rem clamp(1rem,4vw,2.5rem);border-bottom:1px solid var(--line);background:var(--panel)}
.brand{font-weight:700;letter-spacing:.08em;color:var(--fg);font-size:.94rem;white-space:nowrap}
/* min-width:max-content 让"主链接 + 文档菜单"作为一个整体换行：放不下时整条导航下移，
   而不是导航内部先断一行，把品牌夹在两组文字中间。 */
header.top nav{display:flex;flex-wrap:wrap;gap:.35rem 1rem;align-items:center;flex:1 1 auto;min-width:max-content}
.nav-primary{display:flex;flex-wrap:wrap;gap:.1rem;align-items:center;min-width:0}
.nav-primary a{display:inline-block;padding:.3rem .55rem;border-radius:.45rem;font-size:.92rem;line-height:1.5;color:var(--soft);white-space:nowrap}
.nav-primary a:hover{background:var(--surface);text-decoration:none;color:var(--fg)}
.nav-primary a[aria-current]{color:var(--fg);background:var(--surface);font-weight:600}
.nav-docs{display:flex;align-items:center;gap:.15rem;margin-left:auto;flex:none}
/* 通用 details 是卡片样式（边框/底色/内边距），导航里的菜单必须把这层壳清掉，
   否则"开发者 / 参考"会渲染成两个独立按钮，和旁边的纯文字链接对不齐。 */
details.nav-more{position:relative;margin:0;padding:0;border:0;border-radius:0;background:none}
details.nav-more>summary{display:inline-flex;align-items:center;gap:.2rem;cursor:pointer;color:var(--soft);font-size:.92rem;line-height:1.5;list-style:none;padding:.3rem .55rem;border:1px solid transparent;border-radius:.45rem;white-space:nowrap}
details.nav-more>summary::-webkit-details-marker{display:none}
details.nav-more>summary:hover{background:var(--surface);color:var(--fg)}
details.nav-more[open]>summary{color:var(--fg);border-color:var(--line);background:var(--surface)}
details.nav-more>summary[aria-current="true"]{color:var(--fg);border-color:var(--link);background:var(--surface);font-weight:600}
.nav-more-body{position:absolute;right:0;top:calc(100% + .3rem);z-index:20;background:var(--panel);border:1px solid var(--line2);border-radius:.6rem;padding:.6rem .8rem;min-width:16rem;max-width:min(92vw,26rem);display:grid;gap:.5rem;box-shadow:0 12px 30px rgba(0,0,0,.35)}
.nav-group{display:flex;flex-wrap:wrap;gap:.25rem .75rem;align-items:baseline}
.nav-group span{color:var(--faint);font-size:.76rem;letter-spacing:.08em}
.nav-group a{font-size:.88rem}
main{max-width:58rem;margin:0 auto;padding:1.6rem clamp(1rem,4vw,2.5rem) 3rem}
main.wide{max-width:68rem}
h1{font-size:1.9rem;line-height:1.3;margin:.4rem 0 .8rem}
h2{font-size:1.4rem;margin:2.2rem 0 .6rem;padding-bottom:.3rem;border-bottom:1px solid var(--line)}
h3{font-size:1.12rem;margin:1.6rem 0 .4rem}h4{font-size:1rem;margin:1.2rem 0 .3rem}
p{margin:.55rem 0}ul,ol{padding-left:1.4rem}li{margin:.25rem 0}
code{font:.88em/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--code);border-radius:.3rem;padding:.08em .35em}
pre{background:var(--pre);border:1px solid var(--line);border-radius:.6rem;padding:.8rem 1rem;overflow:auto}
pre code{background:none;padding:0;font-size:.85rem}
blockquote{margin:.8rem 0;padding:.3rem .9rem;border-left:3px solid var(--lead);color:var(--soft);background:var(--surface);border-radius:0 .4rem .4rem 0}
table{border-collapse:collapse;width:100%;margin:.9rem 0;font-size:.93rem;display:block;overflow-x:auto}
th,td{border:1px solid var(--line2);padding:.4rem .6rem;text-align:left;vertical-align:top}th{background:var(--th)}
img{max-width:100%;height:auto;border-radius:.5rem}hr{border:0;border-top:1px solid var(--line);margin:1.8rem 0}
footer{border-top:1px solid var(--line);color:var(--faint);font-size:.82rem;padding:1rem clamp(1rem,4vw,2.5rem) 2rem;text-align:center}
footer .foot-links{margin:.3rem 0 0;display:flex;flex-wrap:wrap;gap:.4rem 1rem;justify-content:center}
.chips{display:flex;flex-wrap:wrap;gap:.4rem;margin:.6rem 0 1rem;padding:0;list-style:none}
.chips li{border:1px solid var(--line2);background:var(--th);border-radius:999px;padding:.12rem .7rem;font-size:.82rem;color:var(--soft)}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(16.5rem,1fr));gap:.9rem;margin:1rem 0}
.card{border:1px solid var(--line2);background:var(--surface);border-radius:.8rem;padding:1rem;display:flex;flex-direction:column;gap:.35rem}
.card h3{margin:0;font-size:1.08rem}.card p{margin:0;color:var(--muted);font-size:.9rem}
.group>h2{margin-top:1.25rem}
.group{scroll-margin-top:1rem}
details{border:1px solid var(--line);border-radius:.6rem;background:var(--surface2);margin:.5rem 0;padding:.5rem .9rem}
details summary{cursor:pointer;font-weight:600}details ol{margin:.5rem 0 .2rem}
.small{color:var(--muted);font-size:.85rem}.release{padding:.5rem 0;border-top:1px solid var(--line)}
.lede{font-size:1.05rem;color:var(--soft)}
.toc{border:1px solid var(--line);border-radius:.6rem;background:var(--surface2);padding:.6rem .9rem;margin:.6rem 0 1rem}
.toc ol{margin:.3rem 0 0}.toc li{margin:.15rem 0}.toc a{font-weight:600}.toc small{color:var(--muted)}
.pager{display:flex;flex-wrap:wrap;justify-content:space-between;gap:.6rem 1.5rem;margin:2.4rem 0 0;padding-top:1rem;border-top:1px solid var(--line)}
.pager a{font-weight:600}
a.anchor{color:var(--faint);margin-left:.4rem;font-weight:400}a.anchor:hover,a.anchor:focus-visible{color:var(--link);text-decoration:underline}
:target{scroll-margin-top:1rem}
.method-callout{border:1px solid var(--link);border-radius:.6rem;background:var(--th);padding:.55rem .85rem;margin:.8rem 0}
.method-callout a{font-weight:700}
.method-combine{border-left:3px solid var(--lead);background:var(--surface2);color:var(--soft);padding:.3rem .8rem;border-radius:0 .4rem .4rem 0}
.method-selection table th[scope=row]{min-width:8.5rem}
@media(max-width:640px){.method-selection table,.method-selection thead,.method-selection tbody,.method-selection tr,.method-selection th,.method-selection td{display:block;width:auto}.method-selection table{overflow:visible;font-size:.95rem}.method-selection thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}.method-selection tbody tr{border:1px solid var(--line2);border-radius:.7rem;background:var(--surface);margin:.8rem 0;padding:.5rem .8rem}.method-selection tbody th{background:none;border:0;border-bottom:1px solid var(--line);padding:.15rem 0 .45rem;font-size:1.05rem}.method-selection tbody td{border:0;padding:.3rem 0}.method-selection tbody td::before{content:attr(data-label);display:block;font-size:.78rem;color:var(--muted);font-weight:600;letter-spacing:.03em}.method-selection tbody td:empty{display:none}}
.eyebrow{font-size:.78rem;letter-spacing:.16em;text-transform:uppercase;color:var(--link);margin:0 0 .4rem;word-break:keep-all}
.hero{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,.95fr);gap:1.6rem;align-items:center;padding:1.4rem 0 1.8rem}
.hero h1{font-size:clamp(1.8rem,4vw,2.7rem);margin:.2rem 0 .7rem}
.hero .lede{font-size:1.06rem}
.hero-art{margin:0}
.hero-art img{width:100%;border:1px solid var(--line2);box-shadow:0 18px 45px rgba(0,0,0,.35)}
.hero-art figcaption{font-size:.8rem;color:var(--faint);margin-top:.45rem}
.cta-row{display:flex;flex-wrap:wrap;gap:.6rem;margin:1.1rem 0 .4rem}
.btn{display:inline-block;padding:.55rem 1.1rem;border-radius:.55rem;border:1px solid var(--line2);color:var(--fg);font-weight:600;font-size:.95rem;background:var(--surface)}
.btn:hover{text-decoration:none;border-color:var(--link)}
.btn.primary{background:var(--link);color:#062024;border-color:var(--link)}
.btn.small{padding:.35rem .8rem;font-size:.86rem}
.sec-head{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:.4rem 1rem}
.sec-head h2{margin-bottom:.4rem}
.why{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.9rem;margin:1rem 0}
.why div{border:1px solid var(--line);border-radius:.8rem;padding:.9rem 1rem;background:var(--surface2)}
.why h3{margin:.1rem 0 .3rem;font-size:1rem;color:var(--link)}
.why p{margin:0;color:var(--soft);font-size:.9rem}
.course-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(17.5rem,1fr));gap:1rem;margin:1rem 0}
.course-card{border:1px solid var(--line2);border-radius:.85rem;background:var(--surface);overflow:hidden;display:flex;flex-direction:column}
.card-cover{display:block;aspect-ratio:16/9;background:linear-gradient(135deg,#17303a,#0f1a21);overflow:hidden;color:var(--fg)}
.card-cover img{width:100%;height:100%;object-fit:cover;border-radius:0;display:block}
.card-cover.title-frame-cover img{object-fit:contain}
.card-cover.source-render-preview{background:#101b2b}
.card-cover.source-render-preview img{object-fit:contain}
.card-cover.fallback{display:flex;flex-direction:column;justify-content:flex-end;gap:.15rem;padding:.8rem .95rem;border-bottom:1px solid var(--line);background:radial-gradient(120% 120% at 15% 10%,#1c3a44 0%,#101a21 60%)}
.card-cover.fallback span{font-size:.72rem;letter-spacing:.14em;color:#8ce4db}
.card-cover.fallback strong{font-size:1.25rem;line-height:1.25;color:#eef4f5}
.card-body{padding:.9rem 1rem 1rem;display:flex;flex-direction:column;gap:.35rem;flex:1}
.card-body h3{margin:0;font-size:1.1rem}
.course-attribution,.attribution-details{overflow-wrap:anywhere}
.attribution-details ul{margin:.25rem 0 .7rem;padding-inline-start:1.4rem}
.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap;border:0}
.card-lede{margin:0;color:var(--soft);font-size:.9rem}
.card-body .chips{margin:.35rem 0 .1rem}
.card-body .chips{gap:.3rem}
.card-body .chips li{font-size:.76rem;padding:.08rem .5rem}
.card-foot{margin:auto 0 0;display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:.2rem .6rem;padding-top:.4rem;border-top:1px solid var(--line)}
.card-meta{margin:0;color:var(--faint);font-size:.78rem}
.card-actions{margin:0;font-size:.88rem;font-weight:600}
.cat-nav{display:flex;flex-wrap:wrap;gap:.45rem;margin:.8rem 0 1.2rem;padding:0;list-style:none}
.cat-nav a{border:1px solid var(--line2);border-radius:999px;padding:.2rem .8rem;font-size:.86rem;color:var(--soft);background:var(--surface2)}
.cat-nav a:hover{border-color:var(--link);text-decoration:none;color:var(--fg)}
main.course-detail{max-width:88rem}
.course-layout{display:grid;grid-template-columns:minmax(0,1fr);gap:1rem}
.course-side,.course-main{min-width:0}
.course-side .lede{margin:.2rem 0 .55rem}
.course-side .chips{margin:.5rem 0 .7rem}
.course-cover{margin:1rem 0 0;max-width:34rem}
.course-cover img{display:block;width:100%;border:1px solid var(--line2);border-radius:.75rem}
.course-rail-actions{display:flex;flex-wrap:wrap;gap:.45rem;margin:.75rem 0 0}
.chapters-lead{margin:0 0 .7rem;color:var(--muted);font-size:.88rem}
.course-detail .course-main>section:first-child>h2{margin-top:0}
.course-detail h2{font-size:1.3rem;margin-top:1.65rem}
.course-detail .path-next{margin:.65rem 0 0}
@media (min-width:1000px){
 main.course-detail{padding-top:1.2rem}
 .course-layout{grid-template-columns:clamp(16rem,24vw,20rem) minmax(0,1fr);gap:clamp(1.2rem,2vw,2rem);align-items:start}
 .course-side{position:sticky;top:1rem}
 .course-cover{max-width:none}
 .course-detail .chapters details{margin:.4rem 0}
}
.course-fold>summary{font-size:1.08rem}.course-fold>summary small{color:var(--muted);font-weight:400}
.chapters details>summary{display:flex;flex-wrap:wrap;align-items:baseline;gap:.1rem .55rem}
.chapters details>summary small{color:var(--muted);font-weight:400}
.judgment-archive>summary{font-size:1.02rem}.judgment-archive>summary small{color:var(--muted);font-weight:400}
.judgment-archive>section{margin-top:.8rem}
.badge{display:inline-block;font-size:.76rem;border-radius:999px;padding:.08rem .55rem;border:1px solid var(--line2);color:var(--soft);background:var(--th);width:fit-content}
.badge.ok{color:var(--ok);border-color:var(--ok)}
.badge.warn{color:var(--warn);border-color:var(--warn)}
.badge.bad{color:var(--bad);border-color:var(--bad)}
.notice{border:1px solid var(--line2);border-left:3px solid var(--warn);border-radius:.55rem;background:var(--surface2);padding:.75rem 1rem;margin:1rem 0}
.notice strong{color:var(--fg)}
.task{border:1px solid var(--line2);border-radius:.85rem;background:var(--surface);padding:1rem 1.1rem;margin:1rem 0}
.task h2{border:0;margin:.1rem 0 .3rem;padding:0;font-size:1.2rem}
.task dl{display:grid;grid-template-columns:6.5rem minmax(0,1fr);gap:.35rem .8rem;margin:.7rem 0 0}
.task dt{color:var(--muted);font-size:.86rem}.task dd{margin:0}
.task ul{margin:.2rem 0}
.play-list{display:grid;gap:.9rem;margin:1rem 0}
.play-card{border:1px solid var(--line2);border-radius:.85rem;background:var(--surface);overflow:hidden;display:grid;grid-template-columns:15rem minmax(0,1fr)}
.play-card .card-cover{aspect-ratio:auto;min-height:100%}
.play-card .card-cover.fallback{min-height:8.5rem}
.play-body{padding:.9rem 1rem;display:flex;flex-direction:column;gap:.35rem}
.play-body h3{margin:0;font-size:1.12rem}
.play-body p{margin:0;color:var(--soft);font-size:.9rem}
.play-body .links{display:flex;flex-wrap:wrap;gap:.35rem 1rem;margin-top:.2rem;font-size:.9rem}
.play-body .links a{font-weight:600}
/* Course library: difficulty filter (no scripts), embedded paths */
.courses-page .filter-row{display:flex;flex-wrap:wrap;align-items:center;gap:.45rem .8rem;margin:0}
.level-filter{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;margin:0}
.level-filter input{position:absolute;opacity:0;pointer-events:none;width:1px;height:1px}
.level-filter label{cursor:pointer;border:1px solid var(--line2);border-radius:999px;padding:.22rem .75rem;font-size:.86rem;color:var(--soft);background:var(--surface)}
.level-filter label:hover{border-color:var(--link);color:var(--fg)}
.level-filter input:focus-visible+label{outline:2px solid var(--accent);outline-offset:2px}
.level-filter input:checked+label{background:var(--link);border-color:var(--link);color:#062024;font-weight:600}
.courses-page:has(#level-beginner:checked) .course-card:not([data-level="beginner"]){display:none}
.courses-page:has(#level-intermediate:checked) .course-card:not([data-level="intermediate"]){display:none}
.courses-page:has(#level-advanced:checked) .course-card:not([data-level="advanced"]){display:none}
.courses-page:has(#level-beginner:checked) .group:not(:has(.course-card[data-level="beginner"])){display:none}
.courses-page:has(#level-intermediate:checked) .group:not(:has(.course-card[data-level="intermediate"])){display:none}
.courses-page:has(#level-advanced:checked) .group:not(:has(.course-card[data-level="advanced"])){display:none}
.courses-page:has(#level-unrated:checked) .course-card:not([data-level="procedural"],[data-level="native"],[data-level="source"]){display:none}
.courses-page:has(#level-unrated:checked) .group:not(:has(.course-card:is([data-level="procedural"],[data-level="native"],[data-level="source"]))){display:none}
.courses-head{padding-bottom:0}
.courses-title-row{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:.55rem 1rem}
.courses-head h1{margin:.05rem 0 .25rem}
.courses-summary{margin:0;color:var(--soft);font-size:.95rem}
.courses-summary b{color:var(--fg)}
.courses-head-actions{display:flex;flex-wrap:wrap;gap:.45rem}
.catalog-bar{display:flex;flex-wrap:wrap;align-items:center;gap:.45rem .85rem;margin:.55rem 0 .15rem}
.catalog-bar .cat-nav{margin:0}
.legend-fold{margin:0;padding:.16rem .6rem;border-radius:999px;background:var(--surface2);font-size:.82rem}
.legend-fold summary{font-size:.82rem;font-weight:500;color:var(--soft)}
.legend-fold summary:hover{color:var(--fg)}
.legend-fold[open]{flex-basis:100%;border-radius:.6rem;padding:.35rem .75rem}
.legend-fold p{margin:.35rem 0 .1rem;max-width:52rem;color:var(--muted);font-size:.82rem}
.paths-embed{margin:.65rem 0 .2rem;padding:.55rem .75rem;border:1px solid var(--line2);border-radius:.75rem;background:var(--surface2)}
.paths-head{display:flex;flex-wrap:wrap;align-items:baseline;gap:.15rem .7rem}
.paths-embed h2{border:0;margin:0;padding:0;font-size:1.02rem;display:flex;flex-wrap:wrap;align-items:baseline;gap:.45rem}
.paths-embed h2 small{font-size:.76rem;color:var(--muted);font-weight:400}
.path-mini-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.55rem;margin-top:.45rem}
.path-mini{border:1px solid var(--line);border-radius:.55rem;background:var(--surface);padding:.45rem .65rem}
.path-mini h3{margin:0 0 .2rem;font-size:.94rem;display:flex;flex-wrap:wrap;align-items:center;gap:.3rem}
.path-chain{list-style:none;padding:0;margin:0;display:flex;flex-wrap:wrap;align-items:center;gap:.15rem .3rem;font-size:.82rem}
.path-chain li{margin:0}
.path-chain li+li::before{content:"→";color:var(--faint);margin-right:.3rem}
.paths-more{margin:0;padding:.05rem 0;border:0;border-radius:0;background:none;font-size:.8rem;color:var(--muted)}
.paths-more[open]{flex-basis:100%}
.paths-more summary{cursor:pointer;width:max-content;font-size:.8rem;color:var(--muted)}
.paths-more summary:hover{color:var(--fg)}
.path-notes{margin:.3rem 0 0;padding-left:1.2rem;font-size:.8rem;color:var(--muted)}
.path-notes li{margin:.15rem 0}
/* Independent creation: compact project page */
.task-head{display:flex;flex-wrap:wrap;align-items:baseline;gap:.25rem .65rem}
.task-goal{margin:.25rem 0 .65rem}
.task-cols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.8rem}
.task-cols h3{margin:.1rem 0 .2rem;font-size:.92rem;color:var(--soft)}
.task-cols ul{margin:.15rem 0 .1rem}
.task-foot{margin:.65rem 0 0;padding-top:.5rem;border-top:1px solid var(--line)}
.home-teasers{list-style:none;padding:0;margin:1rem 0 0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.7rem}
.home-teasers li{margin:0;border:1px solid var(--line);border-radius:.7rem;background:var(--surface);padding:.7rem .85rem}
.home-teasers a{font-weight:600}
.home-teasers p{margin:.2rem 0 0;font-size:.84rem;color:var(--muted)}
/* Online player shell: cross-course navigation above the verified viewer */
main.learn-page{max-width:88rem;padding-top:1rem}
.learn-title{font-size:1.25rem;margin:0 0 .45rem}
.learn-bar{display:flex;flex-wrap:wrap;align-items:center;gap:.45rem .7rem;margin:0 0 .6rem}
.learn-current{display:flex;flex-wrap:wrap;align-items:baseline;gap:.15rem .5rem;flex:1 1 16rem;min-width:0}
.learn-current strong{font-size:1rem}
.learn-prevnext{display:flex;flex-wrap:wrap;gap:.35rem}
.learn-prevnext a,.learn-prevnext span{border:1px solid var(--line2);border-radius:.5rem;padding:.28rem .6rem;font-size:.85rem;background:var(--surface);color:var(--fg)}
.learn-prevnext span{color:var(--faint)}
.learn-picker{margin:0;padding:.24rem .6rem;border-radius:.5rem}
.learn-picker>summary{font-size:.85rem;white-space:nowrap}
.learn-picker>summary small{color:var(--muted);font-weight:400}
.learn-picker-list{list-style:none;margin:.45rem 0 .1rem;padding:0;display:grid;gap:.25rem;min-width:15rem}
.learn-picker-list li{margin:0;display:flex;flex-wrap:wrap;align-items:baseline;gap:.2rem .5rem}
.learn-picker-list a,.learn-picker-list span{font-size:.88rem}
.learn-frame{display:block;width:100%;height:clamp(560px,calc(100vh - 140px),900px);border:0;background:#0b1116}
.learn-hint{margin:.45rem 0 0}
@media (max-width:900px){.path-mini-grid{grid-template-columns:minmax(0,1fr)}.task-cols{grid-template-columns:minmax(0,1fr)}.home-teasers{grid-template-columns:minmax(0,1fr)}}
@media (max-width:640px){.learn-frame{height:72vh;min-height:420px}.learn-bar{gap:.4rem}.learn-prevnext{width:100%}.learn-picker{width:100%}.learn-picker-list{min-width:0}}
@media (min-width:900px){main.learn-page{height:100vh;height:100dvh;padding-top:.65rem;padding-bottom:.45rem;display:flex;flex-direction:column;overflow:hidden}.learn-title{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}.learn-bar{flex:none;margin:0 0 .55rem}.learn-frame{flex:1 1 auto;height:auto;min-height:340px}.learn-hint{flex:none;margin:.35rem 0 0}}
.dev-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(17rem,1fr));gap:.8rem;margin:1rem 0}
.dev-card{border:1px solid var(--line);border-radius:.7rem;background:var(--surface2);padding:.75rem .9rem}
.dev-card h3{margin:0 0 .2rem;font-size:1rem}
.dev-card p{margin:0;color:var(--muted);font-size:.8rem}
@media (max-width:900px){.hero,.play-card{grid-template-columns:minmax(0,1fr)}.why{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:640px){.why{grid-template-columns:minmax(0,1fr)}main{padding-top:1.1rem}.hero{padding-top:.6rem}h1{font-size:1.55rem}}
@media (prefers-reduced-motion:reduce){*{scroll-behavior:auto!important;transition:none!important;animation:none!important}}
@media print{:root{color-scheme:light;--bg:#ffffff;--panel:#ffffff;--surface:#ffffff;--surface2:#ffffff;--code:#f2f2f2;--pre:#f7f7f7;--th:#f2f2f2;--line:#bbbbbb;--line2:#bbbbbb;--fg:#000000;--soft:#222222;--muted:#444444;--faint:#444444;--link:#000000;--accent:#000000;--lead:#999999}
header.top,footer,.pager,.toc,a.anchor{display:none!important}
main{max-width:none;padding:0}a{text-decoration:underline}
details{border:0;padding:0;margin:.5rem 0;break-inside:avoid}
h2,h3{break-after:avoid}pre{white-space:pre-wrap}}
/* ---- Home page: five visual screens (real assets, no scripts) ---- */
@media (prefers-color-scheme:light){.btn.primary{color:#ffffff}}
.home-page{padding-top:0}
.home-page .hero{grid-template-columns:minmax(0,.98fr) minmax(0,1.02fr);gap:clamp(1.4rem,4vw,3rem);padding:clamp(1.4rem,3.4vw,2.8rem) 0 clamp(1.4rem,3vw,2.4rem);align-items:center}
.home-page .hero h1{font-size:clamp(2rem,4.5vw,3.05rem);line-height:1.14;letter-spacing:-.015em;margin:.25rem 0 .85rem}
.home-page .hero .lede{font-size:clamp(1rem,1.5vw,1.1rem);max-width:36em}
.home-page .hero-art img{width:100%;display:block;border-radius:1.1rem;border:1px solid var(--line2);box-shadow:0 26px 64px rgba(0,0,0,.42)}
.home-page .hero-art figcaption{font-size:.8rem;color:var(--muted);margin-top:.5rem}
.hero-stats{list-style:none;display:flex;flex-wrap:wrap;gap:.45rem;margin:1.05rem 0 0;padding:0}
.hero-stats li{font-size:.8rem;color:var(--muted);border:1px solid var(--line);background:var(--surface2);border-radius:999px;padding:.2rem .7rem}
.hero-stats b{color:var(--fg);font-weight:700;margin-right:.18rem}
.home-section{margin-top:clamp(2.6rem,6vw,4.2rem)}
.home-kicker{display:inline-flex;align-items:center;gap:.5rem;font-size:.74rem;letter-spacing:.15em;text-transform:uppercase;color:var(--link);margin:0 0 .4rem;font-weight:600}
.home-kicker span{display:inline-grid;place-items:center;width:1.65rem;height:1.65rem;border-radius:.5rem;background:var(--th);border:1px solid var(--line2);font-size:.72rem;letter-spacing:0;color:var(--accent);font-weight:700}
.home-page .sec-head{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:.4rem 1.2rem}
.home-page .sec-head h2{border:0;padding:0;margin:0 0 .25rem;font-size:clamp(1.35rem,2.6vw,1.85rem);line-height:1.25}
.home-page .sec-lead{color:var(--soft);max-width:48rem;margin:.15rem 0 .2rem;font-size:.98rem}
.home-page .home-subhead{margin:1.7rem 0 .6rem;font-size:1.02rem;color:var(--soft);letter-spacing:.01em}
.home-page .course-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:1.15rem;margin-top:1.1rem}
.home-page .course-card{border-radius:1rem;transition:transform .16s ease,border-color .16s ease,box-shadow .16s ease}
.home-page .course-card:hover{transform:translateY(-2px);border-color:var(--link);box-shadow:0 18px 44px rgba(0,0,0,.3)}
.home-page .course-card .card-cover{aspect-ratio:16/9}
.home-page .course-card .card-body{padding:1rem 1.1rem 1.15rem;gap:.4rem}
.home-page .course-card .card-body h3{font-size:1.22rem}
.home-page .course-card .card-lede{font-size:.92rem}
.card-outcome{display:block;margin:.05rem 0 0;padding:0;background:none;border:0;color:var(--fg);font-size:.86rem;font-weight:600;line-height:1.45}
.card-outcome span{display:inline-block;margin-right:.45rem;font-size:.72rem;letter-spacing:.08em;color:var(--link);font-weight:600}
.home-page .card-body .chips{margin:.2rem 0 .1rem}
.home-page .dir{transition:transform .16s ease,border-color .16s ease}
.home-page .dir:hover{transform:translateY(-2px)}
.home-page .dir img{aspect-ratio:16/9}
.home-page .dir-body{padding:.8rem .95rem .95rem}
.compare-case{border:1px solid var(--line);border-radius:1rem;background:var(--surface2);padding:1rem 1.05rem 1.05rem;margin:1rem 0;display:grid;gap:.9rem}
.compare-case-head{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:.25rem 1rem}
.compare-case h3{margin:0;font-size:1.08rem}
.compare-note{margin:0;color:var(--muted);font-size:.84rem}
.compare-strip{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.8rem;list-style:none;margin:0;padding:0}
.compare-strip li{margin:0}
.compare-strip figure{margin:0;background:var(--panel);border:1px solid var(--line);border-radius:.75rem;overflow:hidden;display:flex;flex-direction:column;height:100%}
.compare-strip img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:0;display:block}
.compare-strip figcaption{padding:.55rem .7rem .65rem;display:flex;flex-direction:column;gap:.12rem;font-size:.86rem}
.compare-step{font-size:.72rem;letter-spacing:.08em;color:var(--accent);font-weight:600}
.compare-label{color:var(--fg);font-weight:600;line-height:1.4}
.compare-split{grid-template-columns:minmax(0,1.15fr) minmax(0,.85fr);align-items:center;gap:1.1rem}
.compare-sheet{margin:0}
.compare-sheet img{width:100%;display:block;border-radius:.75rem;border:1px solid var(--line)}
.compare-sheet-copy{display:flex;flex-direction:column;align-items:flex-start;gap:.35rem}
.compare-sheet-copy h3{margin:0;font-size:1.08rem;line-height:1.4}
.compare-sheet-copy p{margin:0;color:var(--muted);font-size:.86rem;line-height:1.6}
.practice-shot{margin:1.1rem 0 0;border:1px solid var(--line2);border-radius:1rem;overflow:hidden;background:var(--panel);box-shadow:0 24px 60px rgba(0,0,0,.35)}
.practice-shot img{width:100%;display:block;border-radius:0}
.practice-shot figcaption{padding:.6rem .9rem;border-top:1px solid var(--line);font-size:.82rem;color:var(--muted)}
@media (max-width:900px){
  .home-page .hero{grid-template-columns:minmax(0,1fr)}
  .home-page .course-grid{grid-template-columns:minmax(0,1fr)}
  .compare-split{grid-template-columns:minmax(0,1fr)}
  .home-page .why{grid-template-columns:repeat(2,minmax(0,1fr))}
}
@media (max-width:640px){
  .home-page .hero{padding-top:.5rem;gap:1.1rem}
  .home-page .hero h1{font-size:clamp(1.72rem,8vw,2.1rem)}
  .home-page .hero .cta-row .btn{flex:1 1 auto;text-align:center}
  .home-page .course-grid{display:flex;align-items:flex-start;gap:.85rem;overflow-x:auto;scroll-snap-type:x mandatory;padding:0 .1rem .45rem;scrollbar-width:none}
  .home-page .course-grid::-webkit-scrollbar{display:none}
  .home-page .course-card{flex:0 0 82%;scroll-snap-align:start}
  .path-mini-grid{display:flex;align-items:flex-start;gap:.6rem;overflow-x:auto;scroll-snap-type:x proximity;padding-bottom:.35rem;scrollbar-width:none}
  .path-mini-grid::-webkit-scrollbar{display:none}
  .path-mini{flex:0 0 84%;scroll-snap-align:start}
  .home-page .why{grid-template-columns:minmax(0,1fr)}
  .compare-strip{grid-template-columns:minmax(0,1fr)}
  .compare-strip figure{flex-direction:row;align-items:stretch}
  .compare-strip img{width:7.4rem;flex:none;aspect-ratio:16/10;height:auto}
  .compare-strip figcaption{justify-content:center;padding:.45rem .6rem}
  .practice-shot{border-radius:.8rem}
  .home-page .cta-row .btn{flex:1 1 auto;text-align:center}
}
/* ---- Developer / reference hubs, docs pages, responsive tables ---- */
details.nav-more>summary::after{content:"▾";display:inline-block;margin-left:.3rem;font-size:.72em;opacity:.75;line-height:1}
details.nav-more[open]>summary::after{transform:rotate(180deg)}
.hub-head{padding:.35rem 0 .15rem}
.hub-head h1{font-size:clamp(1.85rem,4vw,2.55rem);line-height:1.18;letter-spacing:-.015em;margin:.1rem 0 .55rem}
.hub-head .lede{max-width:46rem;color:var(--soft);font-size:1.02rem}
.hub-stats{display:flex;flex-wrap:wrap;gap:.4rem;list-style:none;padding:0;margin:.8rem 0 .1rem}
.hub-stats li{font-size:.8rem;color:var(--muted);border:1px solid var(--line);background:var(--surface2);border-radius:999px;padding:.18rem .68rem}
.hub-stats b{color:var(--fg);margin-right:.15rem}
.hub-actions{display:flex;flex-wrap:wrap;gap:.45rem;margin:.85rem 0 .2rem}
.hub-note{border-left:3px solid var(--line2);padding:.12rem 0 .12rem .7rem;margin:.7rem 0 1rem;max-width:54rem}
.doc-group{margin-top:1.55rem}
.doc-group>h2{font-size:1.12rem;margin:0 0 .2rem;padding:0;border:0}
.doc-group>p.small{margin:.1rem 0 .55rem}
.doc-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,19rem),1fr));gap:.75rem;margin:.7rem 0 0}
.doc-card{border:1px solid var(--line2);border-radius:.8rem;background:var(--surface);padding:.85rem .95rem;display:flex;flex-direction:column;gap:.28rem;min-width:0;transition:border-color .15s ease,transform .15s ease}
.doc-card:hover{border-color:var(--link);transform:translateY(-1px)}
.doc-card .doc-meta{display:flex;flex-wrap:wrap;align-items:center;gap:.35rem .5rem;margin:0;font-size:.74rem;color:var(--faint)}
.doc-card .doc-kind{font-size:.68rem;letter-spacing:.08em;color:var(--link);border:1px solid var(--line);border-radius:999px;padding:.04rem .48rem;background:var(--surface2)}
.doc-card h3{margin:0;font-size:1rem;line-height:1.4}
.doc-card h3 a{color:var(--fg)}
.doc-card h3 a:hover{color:var(--link)}
.doc-card p.doc-desc{margin:0;color:var(--muted);font-size:.85rem;line-height:1.55}
.doc-card code{font-size:.72rem;color:var(--faint);background:transparent;padding:0;overflow-wrap:anywhere}
.doc-foot{margin-top:1.6rem;padding-top:.9rem;border-top:1px solid var(--line);font-size:.9rem;color:var(--muted)}
.doc-crumb{display:flex;flex-wrap:wrap;align-items:center;gap:.4rem .55rem;font-size:.82rem;color:var(--muted);margin:0 0 .65rem}
.doc-crumb a{font-weight:600}
.doc-crumb .sep{color:var(--faint)}
.doc-crumb .doc-source{margin-left:auto;font-size:.78rem;color:var(--muted);background:var(--surface2);border:1px solid var(--line);padding:.05rem .4rem}
.doc-page{overflow-wrap:anywhere}
.doc-page pre{max-width:100%}
.doc-page pre code{display:block;min-width:0}
.doc-page code{overflow-wrap:anywhere}
.doc-page td,.doc-page th{overflow-wrap:anywhere}
.doc-page>h1:first-of-type{font-size:clamp(1.75rem,3.4vw,2.3rem);line-height:1.22;letter-spacing:-.01em;margin:.15rem 0 .7rem}
.doc-toc{margin:.55rem 0 1rem;padding:.45rem .8rem}
.doc-toc>summary{font-size:.86rem;font-weight:500;color:var(--soft)}
.doc-toc>summary small{color:var(--muted);font-weight:400}
.doc-toc-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.1rem 1.2rem;margin:.45rem 0 .2rem;padding:0;list-style:none}
.doc-toc li{margin:.1rem 0;font-size:.87rem;list-style:none}
.doc-toc li.toc-h2{font-weight:600}
.doc-toc li.toc-h3{padding-left:1rem;font-size:.83rem}
.doc-toc a{font-weight:inherit}
.table-scroll{max-width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch}
.table-scroll table{display:table;width:100%;margin:0;overflow:visible}
.table-scroll:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.card-cover.fallback{position:relative;overflow:hidden;background:radial-gradient(90% 95% at 88% 8%,rgba(140,228,219,.2),transparent 55%),linear-gradient(135deg,#193842,#101c24 66%)}
.card-cover.fallback::before{content:"";position:absolute;inset:0;background-image:linear-gradient(rgba(140,228,219,.08) 1px,transparent 1px),linear-gradient(90deg,rgba(140,228,219,.08) 1px,transparent 1px);background-size:22px 22px;-webkit-mask-image:linear-gradient(135deg,#000 12%,transparent 76%);mask-image:linear-gradient(135deg,#000 12%,transparent 76%)}
.card-cover.fallback::after{content:"";position:absolute;right:-1.2rem;top:-1.6rem;width:9rem;height:9rem;border-radius:50%;border:1px solid rgba(140,228,219,.3);box-shadow:0 0 0 1.2rem rgba(140,228,219,.05),0 0 0 2.4rem rgba(140,228,219,.035)}
.card-cover.fallback span,.card-cover.fallback strong{position:relative;z-index:1}
@media (max-width:640px){
  .hub-head{padding-top:.2rem}
  .hub-actions .btn{flex:1 1 auto;text-align:center}
  .courses-head-actions{width:100%}
  .courses-head-actions .btn{flex:1 1 auto;text-align:center}
  .doc-grid{grid-template-columns:minmax(0,1fr)}
  .doc-crumb .doc-source{margin-left:0}
  .table-scroll{overflow:visible}
  .table-scroll table{display:block;border-collapse:separate;border-spacing:0}
  .table-scroll thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
  .table-scroll tbody{display:grid;gap:.6rem}
  .table-scroll tr{display:block;border:1px solid var(--line2);border-radius:.7rem;background:var(--surface);padding:.45rem .75rem .55rem}
  .table-scroll td{display:block;border:0;padding:.24rem 0;text-align:left!important;min-width:0;overflow-wrap:anywhere}
  .table-scroll td::before{content:attr(data-label);display:block;font-size:.72rem;letter-spacing:.05em;color:var(--muted);font-weight:600;margin-bottom:.05rem}
  .table-scroll td:empty{display:none}
  .table-scroll td[data-label=""]::before{display:none}
  .doc-page pre{white-space:pre-wrap;overflow-wrap:anywhere}
  .doc-page pre code{white-space:pre-wrap}
  .doc-toc-list{grid-template-columns:minmax(0,1fr)}
  .doc-page .table-scroll[data-wide]{overflow-x:auto;border:1px solid var(--line2);border-radius:.6rem;background:var(--surface);-webkit-overflow-scrolling:touch}
  .doc-page .table-scroll[data-wide] table{display:table;width:100%;min-width:calc(var(--cols,3) * 12rem);border-collapse:collapse;border-spacing:0}
  .doc-page .table-scroll[data-wide] thead{position:static;width:auto;height:auto;overflow:visible;clip:auto;white-space:normal;display:table-header-group}
  .doc-page .table-scroll[data-wide] tbody{display:table-row-group}
  .doc-page .table-scroll[data-wide] tr{display:table-row;border:0;border-radius:0;background:none;padding:0}
  .doc-page .table-scroll[data-wide] th,.doc-page .table-scroll[data-wide] td{display:table-cell;border:1px solid var(--line);padding:.4rem .55rem;text-align:left!important;min-width:6.5rem;max-width:17rem;vertical-align:top;overflow-wrap:anywhere}
  .doc-page .table-scroll[data-wide] td::before{display:none}
  .course-card .card-cover.fallback{aspect-ratio:auto;min-height:6.2rem}
}
/* ---- 顶栏窄屏：只保留一个断点。导航整体换到第二行，下拉面板贴着这一行铺开 ---- */
@media (max-width:720px){
  header.top{gap:.45rem .6rem;padding:.6rem clamp(1rem,4vw,2.5rem)}
  .brand{font-size:.86rem;letter-spacing:.05em}
  header.top nav{flex:1 1 100%;min-width:0;gap:.3rem .5rem}
  .nav-primary{flex:1 1 100%;gap:.05rem}
  .nav-primary a{padding:.3rem .5rem;font-size:.88rem}
  .nav-docs{flex:1 1 100%;justify-content:flex-start;margin-left:0;gap:.25rem;position:relative}
  header.top details.nav-more{position:static}
  header.top details.nav-more>summary{padding:.28rem .5rem;font-size:.86rem}
  .nav-more-body{left:0;right:auto;width:min(100%,22rem);min-width:0;max-height:60vh;overflow:auto}
}

/* ---- Desktop density: use wide screens instead of a column-width layout ---- */
.home-page{padding-top:0}
.compare-board{display:grid;grid-template-columns:minmax(0,1fr);gap:.9rem;margin:1rem 0 0}
.compare-board .compare-case{margin:0}
.compare-board .compare-strip img{height:auto}
.compare-board .compare-sheet{display:flex;align-items:center;justify-content:center}
.compare-board .compare-sheet img{width:auto;max-width:100%;max-height:15rem;object-fit:contain;border:0;border-radius:.6rem}
@media (min-width:1100px){
  .compare-board{grid-template-columns:minmax(0,1.08fr) minmax(0,.92fr);align-items:stretch}
  .compare-board .compare-case{padding:.8rem .9rem .9rem;gap:.6rem}
  .compare-board .compare-case-head{display:block}
  .compare-board .compare-note{margin-top:.15rem}
  .compare-board .compare-strip{gap:.55rem}
  .compare-board .compare-strip img{height:8.6rem;aspect-ratio:auto;object-fit:cover}
  .compare-board .compare-strip figcaption{padding:.45rem .55rem .5rem;gap:.05rem;font-size:.8rem}
  .compare-board .compare-split{grid-template-columns:minmax(0,.82fr) minmax(0,1.18fr);gap:.9rem}
  .compare-board .compare-sheet img{max-height:11.5rem}
  .compare-board .compare-sheet-copy{gap:.25rem}
  .compare-board .compare-sheet-copy h3{font-size:1rem}
  .compare-board .compare-sheet-copy p{font-size:.82rem;line-height:1.5}
  .home-page #teaching-difference .home-subhead{margin:1.1rem 0 .45rem}
  .home-page #teaching-difference .why{margin:.55rem 0 0}
  .home-page #teaching-difference .why div{padding:.65rem .85rem}
  .home-page #practice{display:grid;grid-template-columns:minmax(0,50rem) minmax(0,1fr);grid-template-rows:1fr auto auto 1fr;column-gap:2.2rem;align-items:start}
  .home-page #practice .practice-shot{grid-column:1;grid-row:1 / -1;margin:0}
  .home-page #practice .practice-shot img{width:100%;height:auto}
  .home-page #practice .sec-head{grid-column:2;grid-row:2;margin:0}
  .home-page #practice .sec-head .sec-lead{max-width:none}
  .home-page #practice .cta-row{grid-column:2;grid-row:3;margin:.9rem 0 0;padding-left:0}
}
@media (min-width:1200px){
  main.wide{max-width:96rem}
  main.course-detail{max-width:96rem}
  .home-page .course-grid{grid-template-columns:repeat(4,minmax(0,1fr));gap:1rem}
  .home-page .course-card .card-body{padding:.85rem .95rem .95rem;gap:.32rem}
  .home-page .course-card .card-body h3{font-size:1.12rem}
  .home-page .course-card .card-lede{font-size:.88rem}
  .home-page .course-card .card-outcome{padding:.3rem .55rem;font-size:.82rem}
  .courses-page .course-grid{grid-template-columns:repeat(auto-fill,minmax(15.5rem,1fr));gap:.9rem}
  .courses-page .course-card .card-body{padding:.8rem .9rem .9rem;gap:.3rem}
}
@media (min-width:1200px) and (max-width:1439px){
  .courses-page .course-grid{grid-template-columns:repeat(auto-fill,minmax(14rem,1fr))}
}
@media (min-width:1400px){
  .home-page .hero{padding-top:clamp(1.2rem,2.6vw,2.2rem);padding-bottom:clamp(1.2rem,2.4vw,2rem)}
  .home-page .home-section{margin-top:clamp(2rem,3.6vw,3rem)}
  .courses-page .group>h2{margin-top:1rem}
}


/* ---- Course page: checklist + release cards (latest version expanded, old versions folded) ---- */
.checklist{list-style:none;margin:.5rem 0 0;padding:0;display:grid;gap:.35rem}
.checklist li{position:relative;padding-left:1.55rem}
.checklist li::before{content:"☐";position:absolute;left:0;top:0;color:var(--muted)}
.release-stack{display:grid;gap:.6rem;margin-top:.65rem}
.release-stack .release{border:1px solid var(--line);border-radius:.6rem;padding:.6rem .8rem;background:var(--surface)}
.release-note{margin:.35rem 0 0}
.release-head{display:inline-flex;align-items:baseline;gap:.55rem}
.release-head small{color:var(--muted);font-weight:400}
.release-actions{display:flex;flex-wrap:wrap;gap:.4rem;margin:.55rem 0 0}
.release-actions .btn.small{padding:.3rem .7rem;font-size:.84rem}
.release-more{margin-top:.5rem}
.release-more>summary{font-size:.82rem;color:var(--muted);font-weight:500}
.release-more>summary small{font-weight:400}
.release-extra{display:flex;flex-wrap:wrap;gap:.15rem .75rem;margin:.4rem 0 0;font-size:.82rem}
details.release-old{padding:.5rem .8rem}
details.release-old>summary{display:flex;align-items:baseline;gap:.4rem;list-style:none;font-weight:400}
details.release-old>summary::-webkit-details-marker{display:none}
details.release-old>summary::before{content:"▸";color:var(--muted);font-size:.8rem}
details.release-old[open]>summary::before{content:"▾"}

.method-guide{margin:.7rem 0 .8rem;border:1px solid var(--line);border-radius:.6rem;padding:.55rem .8rem;background:var(--surface)}
.method-guide>summary{font-size:.95rem;font-weight:600}
.method-guide>summary small{color:var(--muted);font-weight:400}
.method-guide .lede{margin:.55rem 0 .35rem}
.method-guide .decisions{margin:.3rem 0}
.method-guide .method-combine{margin:.5rem 0 .1rem}
.method-extra{margin:.6rem 0 0;border:1px solid var(--line);border-radius:.6rem;padding:.55rem .8rem;background:var(--surface)}
.method-extra>summary{font-size:.92rem;font-weight:600}
.method-extra>summary small{color:var(--muted);font-weight:400}
.method-extra table{margin:.55rem 0 0}
.method-selection h2 .anchor{display:none}
@media (max-width:640px){
  .method-selection tbody tr{padding:.4rem .65rem;margin:.45rem 0}
  .method-selection tbody th{padding:.1rem 0 .3rem;font-size:1rem}
  .method-selection tbody td{padding:.12rem 0;font-size:.85rem;line-height:1.55}
  .method-selection tbody td::before{display:inline;margin-right:.35rem;font-size:.72rem}
  .method-selection tbody td[data-label="实测操作量（课程源实时统计）"]::before{content:"实测操作量"}
  .method-selection tbody td[data-label="何时不选（失效信号）"]::before{content:"何时不选"}
  .method-guide{padding:.5rem .7rem}
  .method-extra{padding:.5rem .7rem}
}

.task-index{display:flex;flex-wrap:wrap;align-items:center;gap:.4rem .6rem;margin:1rem 0 0;padding:.55rem .75rem;border:1px solid var(--line);border-radius:.6rem;background:var(--surface)}
.task-index>label,.task-index>span{color:var(--muted);font-size:.82rem}
.task-index ol{display:flex;flex-wrap:wrap;gap:.35rem .7rem;margin:0;padding:0;list-style:none}
.task-index li{display:inline-flex;align-items:baseline;gap:.3rem;font-size:.88rem}
.task-index li a{font-weight:600}
.task-index .badge{font-size:.72rem;padding:.05rem .4rem}
.task-check ul{list-style:none;padding-left:0;display:grid;gap:.18rem}
.task-check li{position:relative;padding-left:1.45rem}
.task-check li::before{content:"☐";position:absolute;left:0;top:0;color:var(--muted)}
@media (max-width:640px){
  .task-index{align-items:flex-start;flex-direction:column;gap:.3rem}
  .task-index ol{gap:.25rem .8rem}
}

.play-card .card-cover img{object-fit:contain}
@media (min-width:1200px){
  .play-list{grid-template-columns:repeat(2,minmax(0,1fr));align-items:start}
  .play-card{grid-template-columns:13rem minmax(0,1fr)}
}

""".strip()



def _learn_tab_css(limit=8):
    active, shown, focus = [], [], []
    for i in range(1, limit + 1):
        active.append(f".learn-tabs>input:nth-of-type({i}):checked~.learn-tabs-nav>label:nth-child({i})")
        shown.append(f".learn-tabs>input:nth-of-type({i}):checked~.learn-tab-panel:nth-of-type({i})")
        focus.append(f".learn-tabs>input:nth-of-type({i}):focus-visible~.learn-tabs-nav>label:nth-child({i})")
    return ("\n.learn-tabs{display:block;margin:1.1rem 0 0}\n"
            ".learn-tabs>input{position:absolute;width:1px;height:1px;margin:-1px;padding:0;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}\n"
            ".learn-tabs-nav{display:flex;flex-wrap:wrap;gap:.35rem;padding:.3rem;border:1px solid var(--line2);border-radius:.75rem;background:var(--surface2);margin:0 0 1rem}\n"
            ".learn-tabs-nav label{cursor:pointer;padding:.4rem .72rem;border-radius:.55rem;border:1px solid transparent;font-size:.9rem;font-weight:600;color:var(--soft);line-height:1.35;user-select:none}\n"
            ".learn-tabs-nav label:hover{color:var(--fg);background:var(--surface)}\n"
            + ",".join(active) + "{color:var(--fg);background:var(--surface);border-color:var(--line2);box-shadow:inset 0 -2px 0 var(--accent)}\n"
            + ".learn-tab-panel{display:none;scroll-margin-top:1rem}\n"
            + ",".join(shown) + "{display:block}\n"
            + ",".join(focus) + "{outline:2px solid var(--accent);outline-offset:2px}\n"
            "@media (max-width:640px){.learn-tabs-nav{gap:.28rem;padding:.25rem}.learn-tabs-nav label{font-size:.83rem;padding:.34rem .55rem}}\n")


def _learn_lab_css():
    return """
/* ---- Knowledge center: interactive basic-key lab ---- */
.basic-lab-frame{width:100%;height:360px;border:1px solid var(--line2);border-radius:.8rem;background:var(--surface);display:block;margin:.75rem 0 .35rem}
.basic-lab-frame:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.basic-lab-fallback{margin:0 0 .5rem}
@media (max-width:640px){
  .basic-lab-frame{height:570px}
}

/* Arachne portfolio, deliberately separate from Blender course cards. */
.arachne-intro{max-width:49rem;margin-bottom:2rem}
.arachne-intro .lede{font-size:1.15rem;color:var(--soft)}
.arachne-gallery{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr));gap:1.2rem;align-items:start}
.arachne-card{min-width:0;overflow:hidden;border:1px solid var(--line);border-radius:.8rem;background:var(--surface)}
.arachne-card>img{width:100%;height:auto;aspect-ratio:4/3;object-fit:contain;display:block;background:var(--panel)}
.arachne-copy{padding:1rem}
.arachne-copy h2{border:0;margin:.35rem 0 .6rem;font-size:1.25rem}
.arachne-meta{font-size:.88rem;color:var(--muted);font-variant-numeric:tabular-nums}
.arachne-evidence{font-size:.85rem;color:var(--soft);line-height:1.6}
.arachne-downloads{border-top:1px solid var(--line);padding:.65rem 0;margin-top:.75rem}
.arachne-downloads summary{cursor:pointer;font-size:.9rem;color:var(--link)}
.arachne-full-video{display:block;width:100%;max-height:70vh;background:#111;margin:.75rem 0}
.arachne-downloads .cta-row{margin-top:.6rem;gap:.5rem}
@media(max-width:640px){.arachne-gallery{grid-template-columns:1fr}.arachne-copy{padding:.9rem}}

/* 原生场景 uses the course-card grammar; the poster is 4:3, so letterbox it on the 16:9 cover. */
.scene-cover img{object-fit:contain;background:var(--panel)}
.scene-cover{background:var(--panel)}

/* Scene detail page: the site owns the title, the embedded player owns the workbench. */
.scene-detail{max-width:min(100%,78rem)}
.scene-detail .scene-frame{border:1px solid var(--line);border-radius:.8rem;overflow:hidden;background:var(--panel);margin:1.1rem 0 .5rem;max-width:960px}
.scene-detail .scene-frame iframe{display:block;width:100%;height:640px;border:0;background:var(--panel)}
.scene-detail .arachne-meta{margin:.4rem 0 1rem}
.scene-detail .arachne-downloads .cta-row{margin-top:.4rem}
/* The player sizes the film from its own viewport, so the frame gets one height per layout
   band: wide frames start in landscape (920px+), narrow ones keep the archive's portrait
   default and need the taller box. Numbers are measured, not guessed. */
@media(max-width:899px){.scene-detail .scene-frame iframe{height:900px}}
@media(max-width:760px){.scene-detail .scene-frame iframe{height:860px}}
@media(max-width:360px){.scene-detail .scene-frame iframe{height:940px}}
"""


STYLE = STYLE.rstrip() + _learn_tab_css() + _learn_lab_css()
