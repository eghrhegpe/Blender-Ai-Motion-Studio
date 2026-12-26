import fs from 'node:fs';import {performance} from 'node:perf_hooks';import {createHash} from 'node:crypto';
import {initial,step,steps,run} from './part.mjs';import {snapshot,diff,apply,replay,restore} from './history.mjs';
const canon=x=>Array.isArray(x)?x.map(canon):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canon(x[k])])):x;
const sh=x=>createHash('sha256').update(JSON.stringify(canon(x))).digest('hex'),size=x=>Buffer.byteLength(JSON.stringify(x));
let s=initial(),sn=[],d=[],mixed=[],rows=[];let start=performance.now();
for(let i=0;i<steps.length;i++){step(s,i);let state=snapshot(s),actual=sh(state),baseline=sh(snapshot(run(i)));if(actual!==baseline)throw Error('baseline '+i);sn.push(state);
 let ops=i?diff(sn[i-1],state):null;d.push(i?{ops}:{full:state});mixed.push(i%3===0?{full:state}:{ops});
 for(let h of [d,mixed]){let out=replay(h,i);if(sh(out)!==actual||sh(snapshot(restore(out)))!==actual)throw Error('replay mismatch '+i)}
 rows.push({step:i,title:steps[i][0],sha256:actual,triangles:Object.fromEntries(Object.entries(state).map(([id,v])=>[id,(v.attrs['@index']?Buffer.from(v.attrs['@index'].raw,'base64').length/(v.attrs['@index'].type==='Uint16Array'?2:4):Buffer.from(v.attrs.position.raw,'base64').length/12)/3])),ops:(ops||[]).map(x=>x.slice(0,3).map(v=>typeof v==='object'?'record':v))});
}
let duration=performance.now()-start;
let bad=structuredClone(d);bad[4].ops=[];if(sh(replay(bad,4))===sh(sn[4]))throw Error('negative not rejected');
function bench(f){let vals=[];for(let r=0;r<15;r++){let st=performance.now();for(let i=0;i<steps.length;i++)f(i);vals.push(performance.now()-st)}return vals.sort((a,b)=>a-b)[7]}
let proof={node:process.version,scope:'Original independent Three.js fixture; seven state boundaries; previously rejected mutation classes retained, not original Opus geometry.',steps:rows,bytesCompleteJSON:size(sn),bytesDeltasJSON:size(d),bytesCheckpoint3JSON:size(mixed),totalVerifyMs:duration,medianSevenIndependentSeeksMs:{full:bench(i=>restore(sn[i])),delta:bench(i=>restore(replay(d,i))),checkpoint3:bench(i=>restore(replay(mixed,i)))},omittedColorNegativeRejected:true};
fs.writeFileSync('history.json',JSON.stringify(d));fs.writeFileSync('report.json',JSON.stringify(proof,null,2));console.log(JSON.stringify(proof,null,2))
