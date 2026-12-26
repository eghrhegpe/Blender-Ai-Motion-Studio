/* Opt-in adapter for standard Three.js demos: no authored chapters or line selectors. */
import fs from 'node:fs';
import assert from 'node:assert/strict';
import { parse } from 'acorn';
const html=fs.readFileSync('source/examples/webgl_geometry_extrude_shapes.html','utf8');
const match=html.match(/(<script type="module">)([\s\S]*?)(<\/script>)/);
const comments=[];
const ast=parse(match[2],{ecmaVersion:'latest',sourceType:'module',locations:true,onComment:comments});
const line=(i)=>html.slice(0,match.index+match[1].length+i).split('\n').length;
const nodeLine=n=>[line(n.start),line(n.end)];
const add=[];
const variants=[];
const id=x=>x?.type==='Identifier';
const member=(n,owner,prop)=>n?.type==='MemberExpression'&&!n.computed&&n.object?.name===owner&&n.property?.name===prop;
const wc=(x,parents=[])=>{
 if (!x?.type)return;
 if(x.type==='VariableDeclaration'){
  for(const d of x.declarations){
   const v=d.init,c=v?.callee,p=c?.property?.name;
   if(v?.type==='NewExpression'&&member(c,'THREE',p)&&id(d.id)){
    if((p==='Shape'&&id(v.arguments[0]))||/Curve3$/.test(p))
     add.push([x.end,`\n;crossObservation.profile(${d.id.name},${id(v.arguments[0])?v.arguments[0].name:d.id.name+'.points'},${JSON.stringify(nodeLine(x))});`]);
    if(p==='ExtrudeGeometry'&&v.arguments.length===2&&v.arguments.every(id))
     add.push([x.end,`\n;crossObservation.geometry(${d.id.name},${v.arguments[0].name},${v.arguments[1].name},${JSON.stringify(nodeLine(x))});`]);
   }
   if(v?.type==='ObjectExpression'&&id(d.id)){
    if(v.properties.some(p=>p.key?.name==='steps'))add.push([x.end,`\n;crossObservation.options(${d.id.name},${JSON.stringify(nodeLine(x))});`]);
    const depth=v.properties.find(p=>p.key?.name==='depth'&&typeof p.value?.value==='number');
    if(depth)variants.push([depth.value.start,depth.value.end,depth.value.value]);
   }
  }
 }
 if(x.type==='ExpressionStatement'){
  const c=x.expression;if(c?.type==='CallExpression'&&c.callee?.type==='MemberExpression'&&!c.callee.computed){
   const f=c.callee?.property?.name, arr=c.callee.object;
   if(f==='push'&&id(arr)&&parents.some(n=>/^For/.test(n.type))&&parents.at(-1)?.type==='BlockStatement'){
    add.push([x.end,`\n;crossObservation.append(${arr.name},${JSON.stringify(nodeLine(x))},${JSON.stringify(nodeLine(parents.findLast(n=>/^For/.test(n.type))))});`]);
   }
   if(f==='add'&&id(arr)&&c.arguments.length===1&&id(c.arguments[0])&&parents.at(-1)?.type==='BlockStatement'){
    add.push([x.end,`\n;crossObservation.attach(${arr.name},${c.arguments[0].name},${JSON.stringify(nodeLine(x))},()=>scene,()=>renderer,()=>camera);`]);
   }
  }
 }
 for (const [key,v] of Object.entries(x)){
  if(key==='loc') continue;
  if(Array.isArray(v))v.forEach(w=>wc(w,[...parents,x]));else wc(v,[...parents,x]);
 }
};
wc(ast);
const stripped=comments.reduceRight((s,c)=>s.slice(0,c.start)+s.slice(c.start,c.end).replace(/[^\n\r]/g,' ')+s.slice(c.end),match[2]);
const htmlFrom=body=>html.slice(0,match.index+match[1].length)+body+html.slice(match.index+match[1].length+match[2].length);
const reportSuffix='\n;window.crossOriginal={scene,renderer,camera};\n';
const instrument=(src,variant=false)=>{
 const patches=add.map(([i,s])=>[i,i,s]);
 if(variant){assert(variants.length===1);const [l,r,v]=variants[0];patches.push([l,r,String(v+12)]);}
 return patches.sort((a,b)=>b[0]-a[0]).reduce((s,[l,r,after])=>s.slice(0,l)+after+s.slice(r),src)+reportSuffix;
};
fs.mkdirSync('capture',{recursive:true});
for(const [name,body] of Object.entries({baseline:match[2]+reportSuffix,instrumented:instrument(match[2]),stripped:instrument(stripped),variant:instrument(stripped,true)}))
 fs.writeFileSync(`capture/${name}.html`,htmlFrom(body));
fs.writeFileSync('capture/original-no-comments.html',htmlFrom(stripped));
console.log('AST insertions:',add.length,'comments erased:',comments.length,'variant:',variants);
