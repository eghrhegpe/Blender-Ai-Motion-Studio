"""Shared, offline paired native-experiment worksheet; not a release viewer."""
import html
import json
from pathlib import Path

TEMPLATE=r"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title><style>
*{box-sizing:border-box}body{margin:0;background:#101a20;color:#eaf0ee;font:16px/1.6 system-ui,sans-serif}
main{max-width:1100px;margin:auto;padding:24px}h1{font-size:clamp(24px,4vw,38px);margin:8px 0}
h2{color:#a6d8cd;margin:0;font-size:20px}small,.muted{color:#a7b8bb}a{color:#a6d8cd}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.card,details{border:1px solid #344a50;border-radius:12px;padding:14px;background:#17262c}
img{width:100%;background:#22343d;display:block;object-fit:contain;aspect-ratio:16/9;border-radius:6px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.5 monospace;min-height:70px;color:#ebd4a4}
button,select{font:inherit;color:#eaf0ee;background:#29494d;border:1px solid #4d7475;padding:7px 13px;border-radius:6px}
button:disabled{opacity:.4}.controls{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:16px 0}
details{margin:12px 0}summary{cursor:pointer;color:#a6d8cd}
@media(max-width:600px){main{padding:12px}.grid{grid-template-columns:1fr}}
</style><main><small>__EYEBROW__</small><h1>__TITLE__</h1><p>__INTRO__</p>
<div class="controls"><button id="prev">← 上一步</button><select id="step" aria-label="选择实际操作"></select><button id="next">下一步 →</button><button id="focus" hidden></button><span id="counter"></span></div>
<div class="grid" id="grid"></div>__NOTES__
<p><a href="__ORIGINAL__">原版正式课程（在线）</a> · 本页不是正式 Release，不修改原始课程。</p></main>
<script type="application/json" id="evidence">__DATA__</script>
<script>
const d=JSON.parse(document.getElementById('evidence').textContent), el=id=>document.getElementById(id), step=el('step');
const cases=d.cases,stages=d.stages;
let current=0, showDetail=!!d.defaultDetail;
for(let i=0;i<stages.length;i++){const opt=document.createElement('option');opt.value=i;opt.textContent=(i+1)+' · '+stages[i];step.append(opt)}
for(const c of cases){const card=document.createElement('article');card.id=c.directory;card.className='card';el('grid').append(card)}
function render(){
 for(const c of cases){const row=c.rows[current], dir=c.directory, card=el(dir);card.replaceChildren();
  const heading=document.createElement('h2');heading.textContent=c.label+(row?' · '+row.triangles.toLocaleString()+' 三角面':' · 无对应步骤');
  card.append(heading);
  if(!row){const p=document.createElement('p');p.textContent='这个构造阶段在该版本没有发生，不用其他帧冒充。';card.append(p);continue;}
  const img=document.createElement('img');img.src=dir+'/frames/'+(showDetail&&row.detail?row.detail:row.frame);img.alt=c.label+'第'+row.state+'次真实原生事务'+(showDetail&&row.detail?'的实际局部视口':'的实际全景视口');
  const p=document.createElement('p');p.textContent='实际第 '+row.state+' 步 · '+row.label+' · '+row.parameters.join(' · ');
  const pre=document.createElement('pre');pre.textContent=row.source.join('\n');
  const link=document.createElement('a');link.href=c.sourceHref;link.textContent=c.sourceLabel||'完整构建源码';
  const arcd=document.createElement('a');arcd.href=dir+'/final.arcd';arcd.textContent='可编辑 ARCD';arcd.download='';
  const glb=document.createElement('a');glb.href=dir+'/final.glb';glb.textContent='最终 GLB';glb.download='';
  card.append(img,p,pre,link,' · ',arcd,' · ',glb);
 }step.value=current;el('counter').textContent=(current+1)+' / '+stages.length+' 个对照阶段';el('prev').disabled=current===0;el('next').disabled=current===stages.length-1;
 el('focus').hidden=!cases.some(c=>c.rows[current]?.detail);el('focus').textContent=showDetail?'切换全景':'切换原生特写';
}
step.addEventListener('change',()=>{current=Number(step.value);render()});el('prev').onclick=()=>{if(current>0){current--;render()}};el('next').onclick=()=>{if(current<stages.length-1){current++;render()}};el('focus').onclick=()=>{showDetail=!showDetail;render()};render();
</script></html>"""


def write_worksheet(out, *, title, eyebrow, intro, cases, stages, notes, original_url, default_detail=False):
    if not stages or len(cases)!=2 or any(len(c["rows"])!=len(stages) for c in cases):
        raise ValueError("paired observed stages required")
    if not original_url.startswith("https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/courses/"):
        raise ValueError("only the existing official course link belongs here")
    def escape(s):return html.escape(str(s),quote=True)
    detail_html="".join(f"<details><summary>{escape(title)}</summary>"+
                        "".join(f"<p>{escape(p)}</p>" for p in paragraphs)+"</details>" for title,paragraphs in notes)
    data=json.dumps({"cases":cases,"stages":stages,"defaultDetail":default_detail},ensure_ascii=False,allow_nan=False).replace("<","\\u003c")
    values={"TITLE":escape(title),"EYEBROW":escape(eyebrow),"INTRO":escape(intro),"NOTES":detail_html,
            "ORIGINAL":escape(original_url),"DATA":data}
    import re
    page=re.sub(r"__(TITLE|EYEBROW|INTRO|NOTES|ORIGINAL|DATA)__",lambda m:values[m[1]],TEMPLATE)
    (Path(out)/"index.html").write_text(page,encoding="utf8")


def bind_sampled_cases(result,out,specs,caps,stats,describe,*,include_hero=False):
    """Copy paired real native states after checking their common-camera evidence.

    Source-specific replay and geometry validation must run before this helper.
    The row describer receives actual recorded operation, not a claimed command.
    """
    import hashlib, shutil
    def sha(b):return hashlib.sha256(b).hexdigest()
    def require(ok,message):
        if not ok:raise ValueError(message)
    require(len(specs)==len(caps)==2 and caps[0]["runtime"]==caps[1]["runtime"]
            and caps[0]["cameraPlan"]["camera"]==caps[1]["cameraPlan"]["camera"]
            and caps[0]["focusBounds"]==caps[1]["focusBounds"]==stats["focusBounds"],"comparison cameras/bounds differ")
    result=Path(result);out=Path(out);out.mkdir(parents=True,exist_ok=False);cases=[]
    focus=caps[0]["rows"][0]["focusDetail"]["camera"]
    for (name,directory,label,indices,recipe,recipefile),cap in zip(specs,caps,strict=True):
        root=result/name;dest=out/directory;dest.mkdir();(dest/"frames").mkdir();(dest/"checkpoints").mkdir()
        r=json.loads((root/"replay.json").read_text())
        require(json.loads((result/"source"/recipefile).read_text())==recipe,"worksheet downloadable recipe differs")
        require(cap["scope"]=="selected real states only; full replay retained"
                and cap["sampleIndices"]==[i for i in indices if i is not None]
                and cap["sourceGLBSha256"]==r["sourceGLBSha256"]==sha((root/"final.glb").read_bytes())
                and [f["index"] for f in cap["rows"]]==cap["sampleIndices"],"actual sampled captures differ")
        rec={f["index"]:f for f in cap["rows"]};rows=[]
        for i in indices:
            if i is None:rows.append(None);continue
            f=rec[i];rr=r["rows"][i-1];detail=f["focusDetail"];cp=root/f"checkpoints/{i:03}.glb"
            require(rr["index"]==i and f["inputSha256"]==detail["inputSha256"]==rr["sha256"]==sha(cp.read_bytes())
                    and detail["camera"]==focus and detail["restoredSha256"]==f["nativeCaptureSha256"]
                    and detail["worldBounds"]==stats["focusBounds"],"focus/checkpoint binding differs")
            for entry,digest in ((f,f["nativeCaptureSha256"]),(detail,detail["sha256"])):
                require(Path(entry["file"]).name==entry["file"],"unsafe capture path")
                file=root/"native"/entry["file"];require(sha(file.read_bytes())==digest,"capture bytes differ")
                shutil.copyfile(file,dest/"frames"/entry["file"])
            shutil.copyfile(cp,dest/"checkpoints"/cp.name)
            op=rr["operation"];label_,params,text=describe(name,i,op)
            rows.append({"state":i,"label":label_,"parameters":params,"triangles":f["triangleCount"],
                         "frame":f["file"],"detail":detail["file"],"source":[text]})
        for filename in ("final.arcd","final.glb","replay.json","native-history.json","report.json")+(("hero.png",) if include_hero else ()):
            shutil.copyfile(root/filename,dest/filename)
        shutil.copyfile(root/"native/capture.json",dest/"capture.json")
        shutil.copyfile(result/"source"/recipefile,dest/"recipe.json")
        cases.append({"directory":directory,"label":label,"sourceHref":directory+"/recipe.json","sourceLabel":"完整原生配方（JSON）","rows":rows})
    shutil.copyfile(result/"experiment-result.json",out/"experiment-result.json")
    return cases
