"""Run against a trusted local copy of the pinned Opus submission. No network access needed."""
import hashlib
import json
import os
import re
import sys
import subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright

here = Path(__file__).resolve().parent
root, three = map(Path, sys.argv[1:3])
verify = '--verify' in sys.argv[3:]
out = Path(sys.argv[sys.argv.index('--output')+1]) if '--output' in sys.argv else here
out.mkdir(parents=True, exist_ok=True)
target = 'src/scene/starglobe.js'
raw = (root / target).read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'c929e445562d2fad00023365c6e756d672124b16b01f91520f0bdae0a0c64997'
def analyse(path, entry):
    return json.loads(subprocess.check_output([
        'node', here/'boundaries.mjs', root/path, entry, three.parent.parent]))

plan = analyse(target, 'buildStarGlobe')
plans = {target: plan}
if verify:
    other = 'src/scene/interior.js'
    assert hashlib.sha256((root/other).read_bytes()).hexdigest() == '84eda563dee7aaeea348ec8301799dc28938b2fac5b2b31d2cb420366be35e47'
    plans[other] = analyse(other, 'buildInterior')
stops = plan['stops']
animation, = [s for s in stops if s['kind']=='animation' and s['name']=='buildStarGlobe']

def serve(route):
    p = route.request.url.removeprefix('http://lesson.local/')
    if p == '':
        return route.fulfill(content_type='text/html', body='<script type=module src="/capture.js"></script>')
    if p in plans:
        body = plans[p]['probe']
    elif p.endswith('?original') and p[:-9] in plans:
        body = (root/p[:-9]).read_text()
    elif p in ('capture.js','verify.js','details.js','methods.js','geometry.mjs'):
        body = (here / p).read_text()
    elif re.fullmatch(r'src/\w+/\w+\.js', p):
        body = (root / p).read_text()
    elif p in ('vendor/three.module.js','vendor/three.core.js'):
        body = (three / Path(p).name).read_text()
    else:
        return route.abort()
    route.fulfill(content_type='text/javascript', body=body)

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ.get("BAMS_SOURCE_CHROMIUM", "/usr/bin/chromium") or None, args=['--enable-unsafe-swiftshader'])
    page = browser.new_page(service_workers='block', offline=True)
    page.route('**/*',serve)
    page.on('pageerror', lambda e: print(e.stack))
    page.goto('http://lesson.local/')
    page.wait_for_function('window.framesOut !== undefined',timeout=8000)
    frames = page.evaluate('framesOut')
    if verify:
        page.add_script_tag(url='/verify.js',type='module')
        page.wait_for_function('window.done',timeout=40000)
        report = ['# 原作执行记录 · 章节候选', '',
                  '仅统计场景中的静态合批与独立网格，不含光效。行号链接到原作。']
        base = ('https://github.com/Wendystar0628/AI-All-Round-Bench/blob/'
                'c083134787cb132a1cf887357833838cd430ae6f/archives/aesthetics/'
                'Claude/Opus5.6/秋庭观星画室/submission/src/scene/')
        interior = []
        geometry = []
        for module,result in page.evaluate('results').items():
            candidates = plans[f'src/scene/{module}.js']['stops']
            print(module, result['meshes'], 'matching mesh buffers;',len(result['stages']), 'stages')
            report.extend(['', f"## {module} · {len(result['stages'])} 段", '',
                           '| 源码 | 原注释或函数名 | 新增三角面 | 累计 |',
                           '|---|---|---:|---:|'])
            previous = 0
            for event in result['stages']:
                stop = candidates[event['id']]
                start, end = stop['line'], stop['end']
                count = event['triangles']
                audit = event['audit']
                for item in audit:
                    for sample in item['samples']:
                        if sample['first']:
                            sample['first']['line'] = candidates[sample['first']['stage']]['line']
                geometry.append(dict(module=module,line=start,title=stop['title'],meshes=audit))
                report.append(f"| [{start}–{end}]({base}{module}.js#L{start}-L{end}) "
                              f"| {stop['title']} | {count-previous} | {count} |")
                if module == "interior":
                    interior.append(dict(stop, audit=audit, methods=event["methods"], image=event["image"], alternate=event["alternate"], delta=count-previous,
                                         link=f"{base}{module}.js#L{start}-L{end}"))
                previous = count
        for metric in ('checked','degenerate','repeated','opposite'):
            print(metric,sum(m[metric] for r in geometry for m in r['meshes']))
        if out != here:
            (out/'geometry.json').write_text(json.dumps(geometry, ensure_ascii=False, indent=2)+'\n')
        shelf, = [r for r in interior if r['title']=='书架']
        assert sum(m['triangles'] for m in shelf['methods']) == shelf['delta']
        (out/'stages.md').write_text('\n'.join(report)+'\n')
        (out/'interior.html').write_text((here/'index.template.html').read_text()
            .replace('LICENSE_TEXT', (here.parents[1]/'LICENSE.upstream').read_text())
            .replace('DATA_JSON',json.dumps(interior,ensure_ascii=False,indent=1).replace('</',r'<\/')))
        check = browser.new_page()
        errors = []
        check.on('pageerror', lambda error: errors.append(str(error)))
        check.set_content((out/'interior.html').read_text())
        checked = check.evaluate("""() => {
          let n=0;
          for (const [i,row] of rows.entries()) {
            show(i);
            const buttons = [...document.querySelectorAll('#sites button')].slice(1);
            if (buttons.length !== row.methods.length) throw Error('Missing methods');
            for (const button of buttons) {
              button.click();
              const code=document.querySelector('#stats code').textContent;
              if (!row.methods.some(m=>code==='L'+m.line+' · '+m.expression))
                throw Error('Wrong call site');
              n++;
            }
          }
          return n;
        }""")
        assert not errors, errors
        print(checked, 'method buttons checked')
    browser.close()
for frame in frames:
    stop = stops[frame.pop('id')]
    if frame['animation']:
        stop = dict(animation, title='环面重合 · 观察小星体')
    frame.update(stop)
    print(frame['line'], frame['title'], frame['triangles'], frame['objects'])
template = (here/'template.html').read_text()
if out != here:
    template = template.replace('../../LICENSE.upstream', 'LICENSE.upstream')
license_text = (here.parents[1]/'LICENSE.upstream').read_text()
payload = json.dumps(frames, ensure_ascii=False, indent=1).replace('</', '<\\/')
(out/'lesson.html').write_text(template.replace('LICENSE_TEXT',license_text)
                              .replace('/*FRAMES*/',payload))

if verify and out != here:
    # Navigation metadata only. The source viewer is not a Blender DSL replay.
    def entry(step):
        return {k:step[k] for k in ('title','name','line','end','chapter','delta','time','triangles') if k in step}
    course = {'format':'source-viewer-v1', 'pages':[
        {'title':'观星球 · 分步跟练','file':'lesson.html', 'steps':[entry(f) for f in frames]},
        {'title':'画室室内 · 构造图册','file':'interior.html', 'steps':[entry(f) for f in interior]}]}
    (out/'course.json').write_text(json.dumps(course,indent=2,ensure_ascii=False)+'\n')
