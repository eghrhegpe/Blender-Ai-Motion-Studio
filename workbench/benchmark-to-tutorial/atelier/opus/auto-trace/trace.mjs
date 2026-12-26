import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import crypto from 'node:crypto';
import {createRequire} from 'node:module';
const require=createRequire(import.meta.url);
const acorn=require(process.env.ACORN_DIR||'acorn');
export const sha=v=>crypto.createHash('sha256').update(v).digest('hex');
export function instrument(source,file) {
  const comments=[], tree=acorn.parse(source,{ecmaVersion:'latest',sourceType:'module',locations:true,onComment:comments});
  const edits=[], sites=[];
  for(const root of tree.body){
    const f=root.type==='ExportNamedDeclaration'?root.declaration:root;
    if(f?.type!=='FunctionDeclaration'||f.async||f.generator) continue;
    for(const s of f.body.body){
      if(['ReturnStatement','ThrowStatement','FunctionDeclaration'].includes(s.type)||s.directive) continue;
      const before=comments.filter(c=>c.end<=s.start && c.loc.start.line>f.loc.start.line).at(-1);
      const comment=before && !source.slice(before.end,s.start).trim()?before.value.trim():null;
      const meta={file,function:f.id.name,line:s.loc.start.line,endLine:s.loc.end.line,start:s.start,end:s.end,kind:s.type,comment};
      const id=sites.push(meta)-1;
      edits.push([s.start,';globalThis.__traceBefore('+id+');'],[s.end,';globalThis.__traceAfter('+id+');']);
    }
  }
  // At shared statement boundary after previous statement must execute first.
  for(const [offset,str] of edits.reverse().sort((a,b)=>b[0]-a[0])) source=source.slice(0,offset)+str+source.slice(offset);
  return {source,sites};
}
const [rootArg,entry,entryExport,output,manifestArg,browserOut]=process.argv.slice(2);
if(!rootArg||!entry||!entryExport||!output)throw Error('usage trace.mjs ROOT source.js export output.json [manifest.json]');
const root=fs.realpathSync(rootArg), manifestPath=manifestArg||path.resolve(root,'../source-manifest.json');
const manifest=JSON.parse(fs.readFileSync(manifestPath,'utf8'));
const approved=manifest.files, loaded={};
const read=(relative)=>{
  if(!approved[relative])throw Error('not approved '+relative);
  const actual=fs.realpathSync(path.resolve(root,relative));
  if(!actual.startsWith(root+path.sep))throw Error('escaped source root');
  const bytes=fs.readFileSync(actual);
  if(sha(bytes)!==approved[relative].sha256) throw Error('source digest mismatch '+relative);
  loaded[relative]=approved[relative].sha256;
  return bytes.toString('utf8');
};
const transformed=instrument(read(entry),entry);
const hashArray=Object.freeze(Object.setPrototypeOf(function(a){
  try {if(!ArrayBuffer.isView(a))return 'INVALID';return sha(Buffer.from(a.buffer,a.byteOffset,a.byteLength));}
  catch{return 'INVALID';}
},null));
const sandbox=vm.createContext({__hashArray:hashArray},{codeGeneration:{strings:false,wasm:false}});
vm.runInContext('globalThis.AbortController=class { constructor(){this.signal={aborted:false};} abort(){this.signal.aborted=true;} };',sandbox);
const mcache=new Map();
function moduleAt(relative){
  if(mcache.has(relative))return mcache.get(relative);
  const original=read(relative);
  const mod=new vm.SourceTextModule(relative===entry?transformed.source:original,{context:sandbox,identifier:relative});
  mcache.set(relative,mod);return mod;
}
const entrySpec='./'+entry;
const driver=fs.readFileSync(new URL('./observer.mjs',import.meta.url),'utf8')
  .replace('/* ENTRY */',JSON.stringify(entrySpec)).replace('/* EXPORT */',JSON.stringify(entryExport))
  .replace('/* SITES */',JSON.stringify(transformed.sites));
if(browserOut){
  fs.mkdirSync(path.join(browserOut,path.dirname(entry)),{recursive:true});
  fs.writeFileSync(path.join(browserOut,entry),transformed.source);
  fs.writeFileSync(path.join(browserOut,'trace-driver.mjs'),driver);
}
const mod=new vm.SourceTextModule(driver,{context:sandbox,identifier:'__driver.js'});
await mod.link((spec,ref)=>{
  if(!spec.startsWith('.'))throw Error('nonrelative import denied '+spec);
  const relative=path.posix.normalize(path.posix.join(path.posix.dirname(ref.identifier),spec));
  return moduleAt(relative);
});
await mod.evaluate({timeout:90000});
const result=JSON.parse(mod.namespace.result);
result.source={file:entry,export:entryExport,sha256:loaded[entry],sourceCommit:manifest.sourceCommit,dependencies:loaded,sourceManifestSha256:sha(fs.readFileSync(manifestPath)),transformedSha256:sha(transformed.source),driverSha256:sha(driver),siteCount:transformed.sites.length};
fs.writeFileSync(output,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
console.error(JSON.stringify({file:entry,events:result.events.length,prefix:result.prefix.ok,triangles:result.final.triangles,renderTriangles:result.final.renderTriangles}));
if(!result.prefix.ok)process.exitCode=2;
