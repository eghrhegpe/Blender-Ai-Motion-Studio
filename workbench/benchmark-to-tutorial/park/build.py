"""Generate the reviewed voxel subset in a network-disabled browser."""
import json
import os
from pathlib import Path
import subprocess
import sys
from playwright.sync_api import sync_playwright

here = Path(__file__).resolve().parent
root, three = map(Path, sys.argv[1:3])
out = Path(sys.argv[sys.argv.index('--output') + 1])
manifest = json.loads((here.parents[2]/'scripts/course_sources/opus-park.json').read_text())
plan = json.loads(subprocess.check_output([
    'node', here/'select.mjs', root/'gen/models.mjs', three.parent.parent]))
base = (f"https://github.com/{manifest['repository']}/blob/{manifest['revision']}/"
        f"{manifest['path']}/gen/models.mjs")
names = '遮阳伞 大阳伞 躺椅 长椅 桌椅组 凉亭 帘幕 救生台 立牌 三角旗 小旗 大旗 风向袋 泳圈 双人泳圈 四叶泳圈 家庭筏 四人筏 双人筏 浮垫 浮床 小鸭泳圈 浮标 浮台A 浮台B 翻斗 水面 小翻斗 水轮 灯板 舱盖'.split()


def serve(route):
    path = route.request.url.removeprefix('http://lesson.local/').split('?')[0]
    if not path:
        return route.fulfill(content_type='text/html',body='<script type=module src="/capture.js"></script>')
    if path == 'gen/models.mjs':
        body = plan['code']
    elif path in manifest['files']:
        body = (root/path).read_text()
    elif path in ('three.module.js','three.core.js'):
        body = (three/path).read_text()
    elif path in ('capture.js','audit.mjs'):
        body = (here/path).read_text()
    else:
        return route.abort()
    route.fulfill(content_type='text/javascript', body=body)


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ.get("BAMS_SOURCE_CHROMIUM", "/usr/bin/chromium") or None,args=['--enable-unsafe-swiftshader'])
    page = browser.new_page(service_workers='block', offline=True)
    page.route('**/*',serve)
    page.on('pageerror',lambda e:print(e.stack,flush=True))
    page.goto('http://lesson.local/')
    page.wait_for_function('window.result !== undefined',timeout=30000)
    results = page.evaluate('result')
    rows = plan['rows']
    steps = []
    for row,title in zip(rows,names,strict=True):
        row.update(results.pop(row['name']),title=title,link=f"{base}#L{row['line']}-L{row['end']}")
        if 'experiment' in row:
            print(row['name'], 'variant net voxels',row['experiment']['extra'])
        row['miss']=sum(s['miss'] for s in row['steps'])
        steps.append({k:row[k] for k in ('title','name','chapter','line','end','occupied','unit','miss')})
    assert not results
    audit = {r['name']:[{k:v for k,v in s.items() if k!='image'} for s in r['steps']] for r in rows}
    (out/'audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    template = (here.parent/'atelier/opus/index.template.html').read_text()
    html = (template.replace('秋庭观星画室','晴空水上乐园').replace('室内构造图册','体素构造图册')
            .replace('如书架','如泳圈').replace('本段新增几何','体素模型')
            .replace('仅展示新增几何，使用简化顶点色，不含贴图、光效和动画播放。','原作体素数据，简化布光，替换色槽使用调色板示例色。')
            .replace('LICENSE_TEXT',(here.parent/'LICENSE.upstream').read_text())
            .replace('DATA_JSON',json.dumps(rows,ensure_ascii=False).replace('</',r'<\/')))
    page.set_content(html)
    n = page.evaluate("""async ()=>{
      let n=0;
      for(const [i,row] of rows.entries()){
        show(i);
        for (const btn of document.querySelectorAll('#sites button')){
          btn.click();
          await document.querySelector('figure img').decode();
          n++;
        }
      }
      return n;
    }""")
    assert n == sum(len(row['steps'])+1+int('experiment' in row) for row in rows)
    print(len(rows),'models,',sum(len(r['steps']) for r in rows),'operation groups,',sum(r['occupied'] for r in rows),'occupied voxels')
    browser.close()

(out/'park.html').write_text(html,encoding='utf-8')
course = {'format':'source-viewer-v1','pages':[{'title':'体素构造图册','file':'park.html','steps':steps}]}
(out/'course.json').write_text(json.dumps(course,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
