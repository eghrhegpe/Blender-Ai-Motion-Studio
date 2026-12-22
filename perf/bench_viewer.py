"""Measure the generated offline viewer on a fixed sequence of real track poses.

This is a diagnostic (not an absolute-ms CI gate). Use --baseline with another
generated page from the SAME snapshot/lesson. PNGs are decoded before hashing.
The CPU submission and explicit GL finish wait are reported separately; neither
is a hardware GPU timer. --gpu-timer uses a separate warm-cache query pass.
Video decode, normal playback cadence and page build
are deliberately outside the timed section.
"""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]

def percentile(values, q):
    if not values:
        return None
    ordered = sorted(values)
    f = (len(ordered) - 1) * q
    i = int(f)
    return ordered[i] + (ordered[min(i+1, len(ordered)-1)] - ordered[i]) * (f-i)

def framebuffer_nonblank(report):
    hashes=report.get('framebuffer')
    if hashes is None:
        return None
    # These rows were explicitly selected as visible poses. Identical
    # transparent buffers are not proof that either viewer rendered them.
    return (len(hashes)==len(report['frames']) and bool(hashes)
            and report.get('framebuffer_blank_frames')==[])

def report_failed(report):
    compared=report.get('comparison',{})
    if any(compared.get(k) is False for k in ('pixel_equal','framebuffer_equal','framebuffer_nonblank')):
        return True
    return any(framebuffer_nonblank(report[k]) is False
               for k in ('candidate','baseline') if k in report)

def compare_reports(old, new):
    if old['identity'] != new['identity'] or old['frames'] != new['frames']:
        raise ValueError('Different geometry, renderer, canvas or pose sequence; comparison invalid')
    def mismatches(field):
        a,b=old.get(field),new.get(field)
        if a is None or b is None:
            return None
        if len(a)!=len(old['frames']) or len(b)!=len(new['frames']):
            raise ValueError('Incomplete '+field+' comparison')
        return [f for f,x,y in zip(old['frames'],a,b) if x!=y]
    mismatch=mismatches('pixels')
    framebuffer=mismatches('framebuffer')
    nonblank=[framebuffer_nonblank(r) for r in (old,new)]
    return {'pixel_equal': None if mismatch is None else not mismatch,
            'pixel_mismatch_frames': mismatch,
            'framebuffer_equal':None if framebuffer is None else not framebuffer,
            'framebuffer_mismatch_frames':framebuffer,
            'framebuffer_nonblank':None if all(v is None for v in nonblank)
                                    else all(v is True for v in nonblank),
            'stats_delta': {k: new['stats'][k]-old['stats'][k]
                            for k in old['stats'].keys() & new['stats'].keys()},
            'calls_delta': {k: new['calls'][k]-old['calls'][k]
                            for k in old['calls'].keys() & new['calls'].keys()}}

SETUP = """async (stride) => {
 const debug = gl.getExtension('WEBGL_debug_renderer_info')
 v.pause()
 const data = new TextEncoder().encode(JSON.stringify(geometry))
 const digest = await crypto.subtle.digest('SHA-256',data)
 const identity = {
   geometry_sha256: Array.from(new Uint8Array(digest), b=>b.toString(16).padStart(2,'0')).join(''),
   renderer: gl.getParameter(debug?debug.UNMASKED_RENDERER_WEBGL:gl.RENDERER),
   vendor: gl.getParameter(debug?debug.UNMASKED_VENDOR_WEBGL:gl.VENDOR),
   version: gl.getParameter(gl.VERSION),
   canvas: [canvas.width,canvas.height],
 }
 const visible = ir.track.filter(r=>r[2]>0 && r[1]>=0 && r[1]<ir.steps.length)
 const rows = visible.filter((_,i)=>i%stride===0 || i===visible.length-1)
 window.__benchRows=rows
 window.__benchPose = j => {const r=rows[j];displayed=r[0];show(r[1],r)}
 gl.finish()
 return {identity,frames:rows.map(r=>r[0])}
}"""

MEASURE = """() => {
 const counts={drawArrays:0,drawElements:0,triangles:0,lines:0,points:0,
   bufferData:0,bufferSubData:0,bufferDataPayloadBytes:0,bufferSubDataPayloadBytes:0,
   bufferAllocationBytes:0}
 const saved={}
 function wrap(k, f) {
   saved[k]=gl[k]
   gl[k]=function(...args){f(args);return saved[k].apply(gl,args)}
 }
 const draw=(name,count)=>(args)=>{
   counts[name]++
   const n=args[count]
   if(args[0]===gl.TRIANGLES)counts.triangles+=n/3
   if(args[0]===gl.LINES)counts.lines+=n/2
   if(args[0]===gl.POINTS)counts.points+=n
 }
 const bytes=(data,offset,length)=>{
   if(!data)return 0
   if(length>0)return length*(data.BYTES_PER_ELEMENT||1)
   return data.byteLength-(offset||0)*(data.BYTES_PER_ELEMENT||1)
 }
 wrap('drawArrays',draw('drawArrays',2))
 wrap('drawElements',draw('drawElements',1))
 wrap('bufferData',a=>{
   counts.bufferData++
   if(typeof a[1]==='number')counts.bufferAllocationBytes+=a[1]
   else counts.bufferDataPayloadBytes+=bytes(a[1],a[3],a[4])
 })
 wrap('bufferSubData',a=>{
   counts.bufferSubData++
   counts.bufferSubDataPayloadBytes+=bytes(a[2],a[3],a[4])
 })
 const start={...viewport.stats}, submit=[], wait=[]
 try {
   for(let j=0;j<window.__benchRows.length;j++){
     const a=performance.now()
     window.__benchPose(j)
     const b=performance.now()
     gl.finish()
     submit.push(b-a);wait.push(performance.now()-b)
     if(gl.isContextLost())throw Error('WebGL context lost during benchmark')
   }
 } finally {for(const k of Object.keys(saved))gl[k]=saved[k]}
 const error=gl.getError()
 if(error!==gl.NO_ERROR)throw Error('WebGL error after measured poses: '+error)
 return {calls:counts,submit,wait,start,after:{...viewport.stats}}
}"""

GPU_TIME = """async () => {
 const ext=gl.getExtension('EXT_disjoint_timer_query_webgl2')
 if(!ext)return {status:'unsupported'}
 const queries=[]
 try{
   if(gl.getParameter(ext.GPU_DISJOINT_EXT))return {status:'disjoint'}
   // Independent pass: instrumentation does not change the upload/draw counters
   // or the CPU timings reported by MEASURE. The GPU queue may overlap CPU work.
   for(let j=0;j<window.__benchRows.length;j++){
     const q=gl.createQuery()
     if(!q)return {status:'unavailable'}
     queries.push(q)
     gl.beginQuery(ext.TIME_ELAPSED_EXT,q)
     try{window.__benchPose(j)}finally{gl.endQuery(ext.TIME_ELAPSED_EXT)}
   }
   gl.flush()
   const deadline=performance.now()+10000
   while(!queries.every(q=>gl.getQueryParameter(q,gl.QUERY_RESULT_AVAILABLE))){
     if(gl.isContextLost())return {status:'context_lost'}
     if(gl.getParameter(ext.GPU_DISJOINT_EXT))return {status:'disjoint'}
     if(performance.now()>deadline)return {status:'timeout'}
     await new Promise(resolve=>setTimeout(resolve,5))
   }
   if(gl.getParameter(ext.GPU_DISJOINT_EXT))return {status:'disjoint'}
   const values=queries.map(q=>gl.getQueryParameter(q,gl.QUERY_RESULT)/1e6)
   if(values.some(v=>!Number.isFinite(v)||v<0))return {status:'invalid'}
   return {status:'ok',values}
 }finally{for(const q of queries)gl.deleteQuery(q)}
}"""

FRAMEBUFFER = """async () => {
 const hashes=[],blank=[]
 for(let j=0;j<window.__benchRows.length;j++){
   window.__benchPose(j)
   const data=new Uint8Array(canvas.width*canvas.height*4)
   // Read before returning control to the compositor, which may discard the
   // default framebuffer (preserveDrawingBuffer is intentionally false).
   gl.readPixels(0,0,canvas.width,canvas.height,gl.RGBA,gl.UNSIGNED_BYTE,data)
   const error=gl.getError()
   if(error!==gl.NO_ERROR)throw Error('Framebuffer read failed: '+error)
   let visible=false
   for(let k=3;k<data.length;k+=4)if(data[k]){visible=true;break}
   if(!visible)blank.push(window.__benchRows[j][0])
   const digest=await crypto.subtle.digest('SHA-256',data)
   hashes.push(Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join(''))
 }
 return {hashes,blank}
}"""

def collect(browser, html, stride=1, pixels=False, gpu_timer=False, framebuffer=False):
    from PIL import Image
    context = browser.new_context(viewport={'width': 1440, 'height': 900},
                                  device_scale_factor=1, reduced_motion='reduce')
    errors = []
    try:
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(html.resolve().as_uri())
        page.wait_for_function('initialized && gl && viewport', timeout=30000)
        meta = page.evaluate(SETUP, stride)
        meta['identity']['browser_version'] = browser.version
        if not meta['frames']:
            raise ValueError(f'No visible track poses in {html}')
        result = page.evaluate(MEASURE)
        gpu = page.evaluate(GPU_TIME) if gpu_timer else {'status':'not_requested'}
        raw=page.evaluate(FRAMEBUFFER) if framebuffer else None
        hashes = None
        if pixels:
            hashes = []
            for j in range(len(meta['frames'])):
                page.evaluate('''async (j)=>{window.__benchPose(j);gl.finish();
                    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))}''', j)
                png = page.locator('#model').screenshot()
                with Image.open(BytesIO(png)) as image:
                    hashes.append(hashlib.sha256(image.convert('RGBA').tobytes()).hexdigest())
        if errors:
            raise RuntimeError('Viewer page errors: '+ '; '.join(errors))
        # Gauges are end values, not operation deltas. Preserve both snapshots.
        stats = {k:v-result['start'][k] for k,v in result['after'].items()
                 if isinstance(v,(int,float)) and k in result['start']
                 and not ('Bytes' in k and k not in {'uploadBytes','staticUploadBytes',
                           'dynamicUploadBytes','vertexUploadBytes','indexUploadBytes','pieceFlatBytes'})}
        timing = {k: {'total': sum(v), **{f'p{q}': percentile(v,q/100) for q in (50,95,99)}}
                  for k,v in [('cpu_submit_ms',result['submit']),('gl_finish_wait_ms',result['wait'])]}
        return {**meta,'page_bytes':html.stat().st_size,'pixels':hashes,
                'framebuffer':raw['hashes'] if raw else None,
                'framebuffer_blank_frames':raw['blank'] if raw else None,
                'stats':stats,'stats_before':result['start'],
                'stats_after':result['after'],'calls':result['calls'],'timing':timing,
                'upload_counter_matches_payload': (stats['uploadBytes']==result['calls']['bufferDataPayloadBytes']+
                                                  result['calls']['bufferSubDataPayloadBytes']
                                                  if 'uploadBytes' in stats else None),
                'gpu_timer_status':gpu['status'],
                'gpu_timer_ms': ({'samples':len(gpu['values']), 'total':sum(gpu['values']),
                                  **{f'p{q}':percentile(gpu['values'],q/100) for q in (50,95,99)}}
                                 if gpu['status']=='ok' else None)}
    finally:
        context.close()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('html', type=Path)
    parser.add_argument('--baseline',type=Path)
    parser.add_argument('--browser',help='Chromium browser command/path/channel, as in toolchain')
    parser.add_argument('--stride',type=int,default=1,help='Measure every Nth track pose, plus final pose')
    parser.add_argument('--pixels',action='store_true',help='Compare RGBA canvas screenshots in a separate pass')
    parser.add_argument('--framebuffer',action='store_true',help='Separate synchronous raw RGBA readPixels comparison')
    parser.add_argument('--gpu-timer',action='store_true',help='Separate EXT_disjoint_timer_query_webgl2 timing pass')
    parser.add_argument('--json',type=Path,help='Write report to this path')
    args=parser.parse_args()
    if args.stride<1:
        parser.error('--stride must be >=1')
    from playwright.sync_api import sync_playwright
    sys.path.insert(0,str(ROOT/'engine'))
    from toolchain import launch_browser
    with sync_playwright() as pw:
        browser=launch_browser(pw,args.browser)
        try:
            old=collect(browser,args.baseline,args.stride,args.pixels,args.gpu_timer,args.framebuffer) if args.baseline else None
            new=collect(browser,args.html,args.stride,args.pixels,args.gpu_timer,args.framebuffer)
        finally:
            browser.close()
    report={'candidate':new}
    if old:
        report.update(baseline=old,comparison=compare_reports(old,new))
    output=json.dumps(report,indent=2,ensure_ascii=False,sort_keys=True)+'\n'
    if args.json:
        args.json.write_text(output,encoding='utf8')
    else:
        print(output,end='')
    return int(report_failed(report))

if __name__=='__main__':
    sys.exit(main())
