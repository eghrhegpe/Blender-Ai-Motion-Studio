// Diagnostic only. No replacement renderer, native runtime patch or publish path.
// Selection independently reproduced by capture_cost.py. Use first real wide
// camera for each representative state, and spread four growth samples.
export function selectCostFrames(frames){
 const seen=new Set(),representatives=[],growth=[];
 for(const f of frames){
  if(f.mode==='visibility-close')continue;
  if(f.representative&&!seen.has(f.sourceStep)){
   seen.add(f.sourceStep);representatives.push(f.frame);
  }else if(f.mode==='growth')growth.push(f.frame);
 }
 const spread=(a,n)=>a.length<=n?a:Array.from({length:n},(_,i)=>a[Math.floor(i*(a.length-1)/(n-1))]);
 const picked=[...new Set([...spread(representatives,6),...spread(growth,4)])].sort((a,b)=>a-b);
 if(picked.length<8||picked.length>10)throw Error('Capture cost probe needs 8–10 original camera rows');
 return picked;
}
export const SCALE_SIZES=[[1280,720],[960,540],[640,360]];
export const SCALE_ORDERS=[[0,1,2],[1,2,0],[2,0,1],[0,2,1]];
export function selectScaleFrames(frames){
 const sample=selectCostFrames(frames),reps=sample.filter(i=>frames[i].representative),growth=sample.filter(i=>frames[i].mode==='growth'&&!frames[i].representative);
 if(reps.length<2||growth.length<2)throw Error('Scale probe needs two representative and two growth cameras');
 const result=[reps[0],reps.at(-1),growth[0],growth.at(-1)].sort((a,b)=>a-b);
 if(new Set(result).size!==4)throw Error('Scale sample uniqueness');
 return result;
}
export function viewportContext(host,width,height){
 // Do not request a context on unrelated material/helper canvases.
 const candidates=[...host.querySelectorAll('canvas')].filter(c=>c.getAttribute('aria-label')?.startsWith('三维模型视口'));
 if(candidates.length!==1)throw Error('Expected one loaded native viewport canvas');
 const canvas=candidates[0],gl=canvas.getContext('webgl2');
 if(!gl||gl.canvas!==canvas||gl.isContextLost()||gl.drawingBufferWidth!==width||gl.drawingBufferHeight!==height)throw Error('Expected existing native WebGL2 context at exact capture extent');
 const ext=gl.getExtension('WEBGL_debug_renderer_info');
 const backend={vendor:gl.getParameter(gl.VENDOR),renderer:gl.getParameter(gl.RENDERER),version:gl.getParameter(gl.VERSION),
  unmaskedVendor:ext?gl.getParameter(ext.UNMASKED_VENDOR_WEBGL):null,unmaskedRenderer:ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):null,
  attributes:gl.getContextAttributes(),timerQuerySupported:gl.getSupportedExtensions()?.includes('EXT_disjoint_timer_query_webgl2')??false};
 return {canvas,gl,backend};
}
export function measureNativeCapture(view,canvas,gl,variant,width,height){
 const original=canvas.toDataURL,own=Object.getOwnPropertyDescriptor(canvas,'toDataURL');
 let hookCount=0,insideStart,insideEnd,pngMs,finishMs=null,readMs=null,repeatReadMs=null,raw=null,repeatEqual=null,pack=null;
 const rawBottom=variant==='C'?new Uint8Array(width*height*4):null;
 const rawRepeat=rawBottom?new Uint8Array(rawBottom.length):null;
 const begin=performance.now();
 Object.defineProperty(canvas,'toDataURL',{configurable:true,writable:true,value:function(...args){
  if(this!==canvas||args[0]!=='image/png'||++hookCount!==1)throw Error('Unexpected native serialization invocation');
  insideStart=performance.now();
  if(gl.drawingBufferWidth!==width||gl.drawingBufferHeight!==height)throw Error('Native serialization extent changed');
  if(variant!=='A'){
   if(gl.isContextLost())throw Error('Native diagnostic context lost');
   if(gl.getParameter(gl.READ_FRAMEBUFFER_BINDING)!==null||gl.getParameter(gl.PIXEL_PACK_BUFFER_BINDING)!==null)throw Error('Not a directly readable default framebuffer');
   pack={alignment:gl.getParameter(gl.PACK_ALIGNMENT),rowLength:gl.getParameter(gl.PACK_ROW_LENGTH),skipRows:gl.getParameter(gl.PACK_SKIP_ROWS),skipPixels:gl.getParameter(gl.PACK_SKIP_PIXELS)};
   if(![1,2,4,8].includes(pack.alignment)||pack.rowLength||pack.skipRows||pack.skipPixels||width*4%pack.alignment)throw Error('Unsupported existing pixel-pack state');
   if(gl.getError()!==gl.NO_ERROR)throw Error('Preexisting GL error in cost diagnostic');
   let t=performance.now();gl.finish();finishMs=performance.now()-t;
   if(rawBottom){
    t=performance.now();gl.readPixels(0,0,width,height,gl.RGBA,gl.UNSIGNED_BYTE,rawBottom);readMs=performance.now()-t;
    t=performance.now();gl.readPixels(0,0,width,height,gl.RGBA,gl.UNSIGNED_BYTE,rawRepeat);repeatReadMs=performance.now()-t;
    if(gl.getError()!==gl.NO_ERROR)throw Error('Diagnostic RGBA readback failed');
   }
  }
  const t=performance.now(),data=Reflect.apply(original,canvas,args);pngMs=performance.now()-t;insideEnd=performance.now();
  return data;
 }});
 let data,wallMs;
 try{data=view.capture();wallMs=performance.now()-begin;}
 finally{if(own)Object.defineProperty(canvas,'toDataURL',own);else delete canvas.toDataURL;}
 if(hookCount!==1||typeof data!=='string'||!data.startsWith('data:image/png;base64,'))throw Error('Native capture did not return its original PNG');
 const metrics={wallMs,preSerializeMs:insideStart-begin,pngDataUrlMs:pngMs,postSerializeMs:begin+wallMs-insideEnd,finishMs,readMs,repeatReadMs};
 let fixedPng=null,encodeMs=null,flipMs=null;
 if(rawBottom){
  repeatEqual=rawBottom.every((x,i)=>x===rawRepeat[i]);
  const t=performance.now();raw=new Uint8ClampedArray(rawBottom.length);
  for(let y=0;y<height;y++)raw.set(rawBottom.subarray(y*width*4,(y+1)*width*4),(height-y-1)*width*4);
  flipMs=performance.now()-t;
  // Independent same-browser 2D control, not claimed equivalent to WebGL serialization.
  const fixed=document.createElement('canvas');fixed.width=width;fixed.height=height;
  const ctx=fixed.getContext('2d',{alpha:true});ctx.putImageData(new ImageData(raw,width,height),0,0);
  const encodeStart=performance.now();fixedPng=fixed.toDataURL('image/png');encodeMs=performance.now()-encodeStart;
 }
 return {data,metrics:{...metrics,encodeMs,flipMs},raw,fixedPng,repeatEqual,pack,hookCount};
}
