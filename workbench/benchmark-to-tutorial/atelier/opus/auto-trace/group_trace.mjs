// Derive teaching groups without per-asset line rules.
// Comments only supply names. Real executed trace events determine membership.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {createRequire} from 'node:module';
const require=createRequire(import.meta.url);
const acorn=require(process.env.ACORN_DIR||'acorn');
export function groupTrace(trace,root) {
  if(!trace.prefix?.ok||!Array.isArray(trace.events)||!trace.events.length)throw Error('verified events needed');
  const sources=new Map();
  function get(file){
    if(sources.has(file))return sources.get(file);
    const rp=fs.realpathSync(root),fp=fs.realpathSync(path.resolve(rp,file));
    if(!fp.startsWith(rp+path.sep)||!trace.source.dependencies[file])throw Error('unbound source file');
    const bytes=fs.readFileSync(fp);if(crypto.createHash('sha256').update(bytes).digest('hex')!==trace.source.dependencies[file])throw Error('source span input hash mismatch');
    const text=bytes.toString('utf8'),comments=[];
    const tree=acorn.parse(text,{ecmaVersion:'latest',sourceType:'module',locations:true,onComment:comments}),funcs=new Map();
    for(const x of tree.body){const f=x.type==='ExportNamedDeclaration'?x.declaration:x;if(f?.type==='FunctionDeclaration')funcs.set(f.id.name,f);}
    const val={text,lines:text.split('\n'),comments,funcs};sources.set(file,val);return val;
  }
  const clean=s=>s.trim().replace(/^[—\s-]+|[—\s-]+$/g,'');
  function scope(m){
    const s=get(m.file),f=s.funcs.get(m.function);if(!f)return null;
    // Comment must be a standalone comment directly between statements of
    // this function body, not a comment inside a loop, string, or shader.
    const labels=s.comments.filter(c=>c.start>=f.body.start&&c.end<=m.start&&
      !f.body.body.some(x=>x.start<c.start&&c.end<x.end)&&
      !s.lines[c.loc.start.line-1].slice(0,c.loc.start.column).trim()&&clean(c.value));
    const c=labels.at(-1);return c?{key:m.file+':'+m.function+':'+c.start,label:clean(c.value),line:c.loc.start.line}:null;
  }
  const groups=[];
  for(const [i,e] of trace.events.entries()){
    const top=e.callStack?.[0]??e.source, own=e.source;
    // A helper with its own top-level named region contributes distinct
    // knowledge; anonymous helper operations remain with the caller's scope.
    const a=scope(top),b=scope(own);
    const parentKey=a?.key??top.file+':'+top.function;
    const local=own.function!==top.function?b:null;
    const prev=i?trace.events[i-1]:null;
    const delta=e.triangles-(prev?.triangles||0),visibleDelta=e.renderTriangles-(prev?.renderTriangles||0);
    const directNew=e.objects.filter(o=>o.zone==='scene'&&!prev?.objects.some(p=>p.id===o.id)).length;
    const fxNew=e.fxObjects-(prev?.fxObjects||0);
    const role=visibleDelta===0&&delta>0?'hidden':visibleDelta===0&&fxNew!==0?'fx':'visible';
    const previousRole=groups.at(-1)?.role;
    const directHelper=directNew>0&&own.function!==top.function&&previousRole==='hidden';
    const key=(local?parentKey+'/'+local.key:parentKey)+(directHelper?'/'+own.function:'')+'/'+role;
    const helperComment=directHelper?get(own.file).comments.filter(c=>c.end<=get(own.file).funcs.get(own.function)?.start&&!get(own.file).text.slice(c.end,get(own.file).funcs.get(own.function).start).trim()&&clean(c.value)).at(-1):null;
    const title=(directHelper?(helperComment?clean(helperComment.value):own.function):local?.label||a?.label||top.function)+(role==='hidden'?'（隐藏几何）':role==='fx'?'（FX 记录）':'');
    let g=groups.at(-1);
    if(!g||g.key!==key){g={key,title,role,startEvent:i,endEvent:i,operations:{},sourceRanges:[],rawEventCount:0};groups.push(g);}
    g.endEvent=i;g.rawEventCount++;
    for(const [k,v] of Object.entries(e.operations))g.operations[k]=(g.operations[k]||0)+v;
    for(const m of [own,top]){if(!g.sourceRanges.some(x=>x.file===m.file&&x.start===m.start&&x.end===m.end))g.sourceRanges.push(m);}
  }
  return groups.map((g,i)=>{
    const prev=g.startEvent?trace.events[g.startEvent-1]:null,last=trace.events[g.endEvent];
    // Combine source slices on the same function/line range; preserve
    // separate helper ranges, and never pretend one physical line is all work.
    const rangeMap=new Map();
    for(const m of g.sourceRanges){const k=m.file+':'+m.function;let x=rangeMap.get(k);if(!x){x={file:m.file,function:m.function,line:m.line,endLine:m.endLine};rangeMap.set(k,x);}else{x.line=Math.min(x.line,m.line);x.endLine=Math.max(x.endLine,m.endLine);}}
    const ranges=[...rangeMap.values()].map(x=>({...x,source:get(x.file).lines.slice(x.line-1,x.endLine).join('\n')}));
    return {...g,index:i,sourceRanges:ranges,triangles:last.triangles,renderTriangles:last.renderTriangles,
     triangleDelta:last.triangles-(prev?.triangles||0),visibleTriangleDelta:last.renderTriangles-(prev?.renderTriangles||0),
     sceneObjects:last.objects.filter(x=>x.zone==='scene').length,fxObjects:last.fxObjects,
     batches:last.batches.map(b=>({name:b.name,triangles:b.indices/3,visible:b.visible})),
     linkedToSource:true};
  });
}
const [file,root,out]=process.argv.slice(2);
if(file&&root&&out){let t=JSON.parse(fs.readFileSync(file));const g=groupTrace(t,root);fs.writeFileSync(out,JSON.stringify({source:t.source,groups:g},null,2)+'\n');console.log(JSON.stringify({events:t.events.length,groups:g.length,titles:g.map(x=>[x.title,x.rawEventCount,x.visibleTriangleDelta])}));}
