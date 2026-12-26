from pathlib import Path
t=Path('trace.mjs').read_text()
t=t.replace('const edits=[], sites=[];', '''const edits=[], sites=[], loops=[];
  const loopKind=n=>/^(For|While|DoWhile)/.test(n.type);
  function bindings(n){
    if(!n)return [];
    if(n.type==='Identifier')return [n.name];
    if(n.type==='VariableDeclaration')return n.declarations.flatMap(d=>bindings(d.id));
    if(n.type==='ObjectPattern')return n.properties.flatMap(p=>bindings(p.value??p.argument));
    if(n.type==='ArrayPattern')return n.elements.flatMap(bindings);
    if(n.type==='AssignmentPattern')return bindings(n.left);
    if(n.type==='RestElement')return bindings(n.argument);
    return [];
  }
  function walk(n,f,parent=null){
    if(n!==f.body&&/Function|Class/.test(n.type))return;
    let next=parent;
    if(loopKind(n)){
      const vars=bindings(n.left??n.init), body=n.body;
      if(vars.some(k=>k==='globalThis'))throw Error('instrumentation label shadowed');
      next=loops.push({file,function:f.id.name,line:n.loc.start.line,endLine:n.loc.end.line,column:n.loc.start.column,start:n.start,end:n.end,kind:n.type,parent,vars})-1;
      // Do not nest the original block statements themselves inside try:
      // preserve original lexical block, TDZ, and labelled jumps.
      edits.push([body.start,'{globalThis.__loopBegin('+next+',['+vars.join(',')+']);try{'],[body.end,'}finally{globalThis.__loopEnd('+next+');}}']);
    }
    for(const v of Object.values(n)){
      if(Array.isArray(v)){for(const x of v)if(x?.type)walk(x,f,next);}
      else if(v?.type)walk(v,f,next);
    }
  }''')
t=t.replace("    for(const s of f.body.body){","    for(const s of f.body.body){")
# edits at shared offsets must follow the order after previous, before current, loop begin, and the nested loop endings (inner-to-outer).
t=t.replace("edits.push([s.start,';globalThis.__traceBefore('+id+');'],[s.end,';globalThis.__traceAfter('+id+');']);","edits.push([s.start,';globalThis.__traceBefore('+id+');',1],[s.end,';globalThis.__traceAfter('+id+');',0]);")
t=t.replace("    }\n  }\n  // At shared", "    }\n    walk(f.body,f);\n  }\n  // At shared")
t=t.replace("edits.reverse().sort((a,b)=>b[0]-a[0])","edits.reverse().sort((a,b)=>b[0]-a[0]||(b[2]??2)-(a[2]??2)||(a[3]??0)-(b[3]??0))")
t=t.replace("[body.end,'}finally{globalThis.__loopEnd('+next+');}}']", "[body.end,'}finally{globalThis.__loopEnd('+next+');}}',-1,next]")
t=t.replace('return {source,sites};','return {source,sites,loops};')
t=t.replace("'./observer.mjs'","'./repeat_observer.mjs'").replace(".replace('/* SITES */',JSON.stringify(transformed.sites));",".replace('/* SITES */',JSON.stringify(transformed.sites)).replace('/* LOOPS */',JSON.stringify(transformed.loops));")
t=t.replace("siteCount:transformed.sites.length","siteCount:transformed.sites.length,loopCount:transformed.loops.length")
Path('repeat_trace.mjs').write_text(t)
o=Path('observer.mjs').read_text()
o=o.replace('const sites=/* SITES */, entryExport=/* EXPORT */;', 'const sites=/* SITES */, entryExport=/* EXPORT */, loops=/* LOOPS */;')
o=o.replace('let nextId=0', '''const iterations=[], active=[], checkpoints=[], counters=new Map();
let nextId=0''')
o=o.replace("if(top&&(n!==this.n||ni!==this.ni))ops['Batch.'+name]=(ops['Batch.'+name]||0)+1;", """if(top&&(n!==this.n||ni!==this.ni)){
    const key='Batch.'+name;ops[key]=(ops[key]||0)+1;
    for(const it of active) it.operations.push(key);
   }""")
o=o.replace("ops['Ctx.'+name]=(ops['Ctx.'+name]||0)+1;return val;", """const key='Ctx.'+name;ops[key]=(ops[key]||0)+1;for(const it of active)it.operations.push(key);return val;""")
key='globalThis.__traceBefore=id=>{stack.push(id);};'
o=o.replace(key,'''// Record every reached iteration but only render curated examples. Never sample
// parameters by re-running expressions. Non-scalar references are opaque.
function facts(a){return a.map(v=>v==null||typeof v==='boolean'||typeof v==='string'||(typeof v==='number'&&Number.isFinite(v))?v??null:{opaque:typeof v});}
function checkpoint(s){
 const prev=checkpoints.at(-1);
 if(prev&&JSON.stringify(prev)===JSON.stringify(s))return checkpoints.length-1;
 return checkpoints.push(s)-1;
}
globalThis.__loopBegin=(loop,values)=>{
 const meta=loops[loop], parent=active.at(-1), context=stack.join(':')+';'+(parent?.id??'top')+';'+loop;
 const nth=counters.get(context)??0;counters.set(context,nth+1);
 const before=state(), record={id:iterations.length,context,sourceStack:stack.slice(),loop,parent:parent?.id??null,nth,values:facts(values),operations:[],before:checkpoint(before)};
 iterations.push(record);active.push(record);
};
globalThis.__loopEnd=loop=>{
 const record=active.pop();
 if(record?.loop!==loop)throw Error('unbalanced iteration');
 record.after=checkpoint(state());
};
'''+key)
o=o.replace("if(stack.length)throw Error('unfinished instrumented span');","if(stack.length||active.length)throw Error('unfinished instrumented span');")
o=o.replace("for(let i=0;i<events.length;i++){\n const e=events[i];","const allStates=events.concat(checkpoints);\nfor(let i=0;i<allStates.length;i++){\n const e=allStates[i];")
o=o.replace("for(const e of events)for(const b of e.batches)","for(const e of allStates)for(const b of e.batches)")
o=o.replace("runtimeVisualState={scene,ctx,events,final,flushed,ids}","runtimeVisualState={scene,ctx,events,final,flushed,ids,checkpoints,iterations,loops}")
o=o.replace("JSON.stringify({events,final,flushed,prefix:", "JSON.stringify({events,final,flushed,checkpoints,iterations,loops,prefix:")
Path('repeat_observer.mjs').write_text(o)
