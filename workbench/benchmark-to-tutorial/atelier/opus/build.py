"""Run against a trusted local copy of the pinned Opus submission. No network access needed."""
import hashlib
import json
import re
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

here = Path(__file__).resolve().parent
root, three = map(Path, sys.argv[1:])
target = 'src/scene/starglobe.js'
raw = (root / target).read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'c929e445562d2fad00023365c6e756d672124b16b01f91520f0bdae0a0c64997'
lines = raw.decode().splitlines()
# Only top-level comment boundaries inside buildStarGlobe. Never split a loop.
labels = {i: s[4:].strip(' —') for i,s in enumerate(lines,1)
          if 15 <= i <= 45 and s.startswith('  //')}
labels[61] = '周边仪器'
starts = list(labels)
probe = lines.copy()
for start,end in zip(starts, starts[1:]+[63]):
    probe[end-2] += f'\n  ctx.mark({start});'

def serve(route):
    p = route.request.url.removeprefix('http://lesson.local/')
    if p == '':
        return route.fulfill(content_type='text/html', body='<script type=module src="/capture.js"></script>')
    if p == target:
        body = '\n'.join(probe)
    elif p == 'capture.js':
        body = (here / p).read_text()
    elif re.fullmatch(r'src/\w+/\w+\.js', p):
        body = (root / p).read_text()
    elif p in ('vendor/three.module.js','vendor/three.core.js'):
        body = (three / Path(p).name).read_text()
    else:
        return route.abort()
    route.fulfill(content_type='text/javascript', body=body)

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--enable-unsafe-swiftshader'])
    page = browser.new_page()
    page.route('**/*',serve)
    page.on('pageerror', lambda e: print(e.stack))
    page.goto('http://lesson.local/')
    page.wait_for_function('window.framesOut !== undefined',timeout=8000)
    frames = page.evaluate('framesOut')
    browser.close()
assert [f['line'] for f in frames[:-2]] == starts
for i,f in enumerate(frames):
    start = f['line']
    end = (starts+[63])[i+1] if i<len(starts) else 53
    if start == 61:
        start, end = 108, 122
    if i >= len(starts):
        start = 49
    f.update(title=labels[f['line']] if i < len(starts) else '环面重合 · 观察小星体',
             source='\n'.join(lines[start-1:end-1]), line=start)
    print(start, f['title'], f['triangles'], f['objects'])
template = (here/'template.html').read_text()
license_text = (here.parents[1]/'LICENSE.upstream').read_text()
payload = json.dumps(frames, ensure_ascii=False, indent=1).replace('</', '<\\/')
(here/'lesson.html').write_text(template.replace('LICENSE_TEXT',license_text)
                              .replace('/*FRAMES*/',payload))
