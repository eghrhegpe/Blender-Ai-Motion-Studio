// Synthetic schema fixture for unit tests only. Never a GUI capture or a
// publishable receipt. Production has to obtain actual isolated-run artifacts.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
export const sha=b=>createHash('sha256').update(b).digest('hex');
export const bytes=x=>Buffer.from(JSON.stringify(x));
export function fixture(){
 const ref=JSON.parse(readFileSync(new URL('./reference/expected-cube.json',import.meta.url)));
 const o=ref.objects[0],vs=o.vertices,fs=o.faces,es=o.edges;
 const version='TEST-FIXTURE-NOT-A-GUI-RUN', buildHash='testfixture',sessionNonce='schema-fixture-NOT-A-REAL-SESSION';
 const h=Object.fromEntries(['observer.py','reference.py','run_gui_proof.py'].map(k=>[k,sha(Buffer.from('test only:'+k))]));
 const snap=(scale,t)=>({version,buildHash,nonce:sessionNonce,monoNs:t,background:false,active:'Cube',meshSelectMode:[true,false,false],objects:[{name:'Cube',mode:'OBJECT',source:'object_mesh',selected:true,location:[0,0,0],scale:[scale,scale,scale],matrix:Array.from({length:4},(_,i)=>Array.from({length:4},(_,j)=>i===j?(i===3?1:scale):0)),vertices:vs,worldVertices:vs.map(v=>v.map(x=>x*scale)),edges:es,faces:fs,selectedVertices:[0,1,2,3,4,5,6,7],selectedEdges:es.map((_,i)=>i),selectedFaces:[0,1,2,3,4,5]}]});
 const image=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jM1sAAAAASUVORK5CYII=','base64');
 const after=snap(.25,100),before=snap(1,10),reference={...after,background:true};
 const inputEvents=[['xdotool','key','s'],['xdotool','type','--delay','70','0.25'],['xdotool','key','Return']].map((argv,i)=>({command:'xdotool',argv,exitCode:0,monotonicNs:20+i*20,completedNs:25+i*20}));
 const receipt={schema:'bams.gui.evidence.v1',case:'cube-scale',sessionNonce,blenderVersion:version,buildHash,sourceSha256:h,result:'pass',steps:[{id:1,command:'S 0.25',before,after,expected:reference,inputEvents,images:{before:{path:'before.png',sha256:sha(image)},after:{path:'after.png',sha256:sha(image)}}}]};
 const context={software:'Blender',case:'cube-scale',step:1,operation:'S 0.25',blenderVersion:version,buildHash,sessionNonce,sourceSha256:h};
 return {receipt,context,image};
}
export function pack(r,context,image){
 const s=r.steps[0],receiptBytes=bytes(r);
 return {receiptBytes,expected:{...context,receiptSha256:sha(receiptBytes),beforeSha256:sha(image),afterSha256:sha(image)},evidenceFiles:{
 'before.json':bytes(s.before),'after.json':bytes(s.after),'events.json':bytes(s.inputEvents),'expected-scale.json':bytes(s.expected),'before.png':image,'after.png':image}};
}
