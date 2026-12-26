/* Strip JavaScript lexical comments only (template literals, including GLSL, stay intact). */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { parse, tokenizer } from 'acorn';
const sha=(s)=>crypto.createHash('sha256').update(s).digest('hex');
const files=fs.readdirSync('original/src',{recursive:true}).filter(f=>f.endsWith('.js')).sort();
const rows=[];
for(const file of files){
 const src=fs.readFileSync('original/src/'+file,'utf8'),comments=[];
 const opt={ecmaVersion:'latest',sourceType:'module'};
 parse(src,{...opt,onComment:comments});
 const clean=comments.reduceRight((s,c)=>s.slice(0,c.start)+s.slice(c.start,c.end).replace(/[^\r\n\u2028\u2029]/g,' ')+s.slice(c.end),src);
 parse(clean,opt);
 const tokenKey=(s)=>JSON.stringify([...tokenizer(s,opt)].map(x=>[x.type.label,s.slice(x.start,x.end) ,x.start,x.end]));
 if(tokenKey(clean)!==tokenKey(src))throw Error('token change: '+file);
 const dest='stripped/src/'+file;
 fs.mkdirSync(path.dirname(dest),{recursive:true});fs.writeFileSync(dest,clean);
 rows.push({file:'src/'+file,sha256:sha(src),strippedSha256:sha(clean),comments:comments.length,exactTokenSequence:true});
}
fs.mkdirSync('capture',{recursive:true});
fs.writeFileSync('capture/stripped-provenance.json',JSON.stringify({files:rows.length,comments:rows.reduce((n,r)=>n+r.comments,0),rows},null,2)+'\n');
console.log('erased',rows.reduce((n,r)=>n+r.comments,0),'lexical comments in',rows.length,'files');
