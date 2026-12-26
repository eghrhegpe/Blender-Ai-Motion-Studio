"""Build from previously generated repeat-tracer (f0dd541) without forking its capture semantics."""
from pathlib import Path
def exactly(s,old,new):
    if s.count(old)!=1:raise ValueError(old)
    return s.replace(old,new)
t=Path('repeat_trace.mjs').read_text()
t=exactly(t,'export function instrument(source,file) {','export function instrument(source,file, scope="module", entry="") {')
t=exactly(t,"    if(f?.type!=='FunctionDeclaration'||f.async||f.generator) continue;","    if(f?.type!=='FunctionDeclaration'||f.async||f.generator||(scope==='entry'&&f.id.name!==entry)) continue;")
t=exactly(t,'output,manifestArg,browserOut]','output,manifestArg,browserOut,optsArg]')
t=exactly(t,'const transformed=instrument(read(entry),entry);',"""const opts=optsArg?JSON.parse(fs.readFileSync(optsArg,'utf8')):{};
const scope=opts.scope??"module", args=opts.args??[];
if(!['module','entry','none'].includes(scope)||!Array.isArray(args))throw Error("bad observer options");
const original=read(entry);
const transformed=scope==='none'?{source:original,sites:[],loops:[]}:instrument(original,entry,scope,entryExport);""")
t=exactly(t,"new URL('./repeat_observer.mjs',import.meta.url)","new URL('./auto_observer.mjs',import.meta.url)")
t=exactly(t,".replace('/* LOOPS */',JSON.stringify(transformed.loops));",".replace('/* LOOPS */',JSON.stringify(transformed.loops)).replace('/* ARGS */',JSON.stringify(args));")
t=exactly(t,'loopCount:transformed.loops.length','loopCount:transformed.loops.length,options:{scope,args}')
Path('auto_trace.mjs').write_text(t)
o=Path('repeat_observer.mjs').read_text()
o=exactly(o,"Entry[entryExport](ctx);","Entry[entryExport](ctx,.../* ARGS */);")
Path('auto_observer.mjs').write_text(o)
