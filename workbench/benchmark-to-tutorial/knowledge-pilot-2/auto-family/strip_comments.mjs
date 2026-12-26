/* Materialize a source-identified ablation, not a claim to be the upstream bytes. */
import fs from 'node:fs';import path from 'node:path';import {parse} from 'acorn';import crypto from 'node:crypto';
const [manifest,root,out]=process.argv.slice(2);
const m=JSON.parse(fs.readFileSync(manifest));const stripped={}, files={};
const hash=x=>crypto.createHash('sha256').update(x).digest('hex');
for(const [name,r] of Object.entries(m.files)){
 const bytes=fs.readFileSync(path.join(root,name));
 if(hash(bytes)!==r.sha256)throw Error('source mismatch '+name);
 let changed=bytes;
 if(name.startsWith('src/')){
  const source=bytes.toString('utf8'),comments=[];parse(source,{sourceType:'module',ecmaVersion:'latest',onComment:comments});
  let s=source;
  for(const c of comments.toReversed()){s=s.slice(0,c.start)+s.slice(c.start,c.end).replace(/[^\r\n\u2028\u2029]/g,' ')+s.slice(c.end)}
  changed=Buffer.from(s);
  stripped[name]=comments.length;
 }
 const target=path.join(out,'submission',name);fs.mkdirSync(path.dirname(target),{recursive:true});fs.writeFileSync(target,changed);
 files[name]={...r,sha256:hash(changed),bytes:changed.length,originalSha256:r.sha256};
 if(hash(changed)!==r.sha256)delete files[name].gitBlob;
}
fs.writeFileSync(path.join(out,'source-manifest.json'),JSON.stringify({...m,files,ablation:{kind:'Acorn comment removal, source locations preserved',sourceManifestSha256:hash(fs.readFileSync(manifest)),stripped}},null,2)+'\n');
console.log(stripped)
