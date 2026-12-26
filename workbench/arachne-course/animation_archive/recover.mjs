import fs from 'node:fs';import path from 'node:path';import {spawn,spawnSync} from 'node:child_process';import net from 'node:net';import {createHash} from 'node:crypto';
if(!process.env.ARACHNE_RESOURCES)throw Error('Set ARACHNE_RESOURCES to the verified official resources directory');
const R=path.resolve(process.env.ARACHNE_RESOURCES),C=R+'/workspace/workbench/console',CLI=C+'/arachne',NODE=R+'/runtime/node/bin/node';
if(process.argv.length!==4)throw Error('Usage: node recover.mjs INPUT_ARCD NEW_OUTPUT_DIRECTORY');
const source=path.resolve(process.argv[2]),out=path.resolve(process.argv[3]),data=path.join(out,'data');
if(fs.existsSync(out)&&fs.readdirSync(out).length)throw Error('Output directory must be empty');
fs.mkdirSync(out,{recursive:true});fs.mkdirSync(data,{recursive:true});
const hash=b=>createHash('sha256').update(b).digest('hex'),sourceSha=hash(fs.readFileSync(source)),delay=ms=>new Promise(r=>setTimeout(r,ms));
function cli(name,...args){const r=spawnSync(CLI,[...args,'--data-dir',data,'--json'],{encoding:'utf8',timeout:300000,maxBuffer:48*1024*1024});fs.writeFileSync(path.join(out,name+'.json'),r.stdout??'');fs.writeFileSync(path.join(out,name+'.err'),r.stderr??'');if(r.status!==0)throw Error(name+': '+r.stderr+' '+r.stdout);return JSON.parse(r.stdout)}
const opened=cli('archive-open','project','open',source),id=opened.project;
const socket=net.createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const PORT=socket.address().port;await new Promise(r=>socket.close(r));
const server=spawn(NODE,[C+'/server.mjs','--port',String(PORT)],{cwd:C,env:{...process.env,ARACHNE_DATA_DIR:data,ARACHNE_ALLOW_EXTERNAL_DATA:'1',ARACHNE_SERVICE_STDIN:'1'},stdio:['pipe','pipe','pipe']});let log='';server.stdout.on('data',d=>log+=d);server.stderr.on('data',d=>log+=d);
try{
 let ready=false;for(let i=0;i<80;i++){if(server.exitCode!==null)throw Error(log);try{if((await fetch('http://127.0.0.1:'+PORT+'/')).ok){ready=true;break}}catch{}await delay(250)}if(!ready)throw Error('official server unavailable');
 const inspect=cli('archive-animation-inspect','animation','inspect','--project',id);
 const anim=cli('archive-animation-complete','animation','--project',id);
 if(!Array.isArray(anim.tracks)||!Number.isInteger(anim.start)||!Number.isInteger(anim.end))throw Error('not native animation');
 const frames=anim.end-anim.start+1;
 const sampled=cli('archive-animation-sampled','animation','--project',id,'--frames',anim.start+':'+anim.end);
 const probes=[];
 for(const [i,track] of anim.tracks.entries()){
  const mid=track.keys[Math.floor(track.keys.length/2)]?.frame;
  for(const frame of [...new Set([track.keys[0]?.frame,mid,track.keys.at(-1)?.frame])]){
   if(!Number.isInteger(frame))throw Error('missing native key');
   const p=cli('inspect-track-'+i+'-frame-'+frame,'animation','inspect','--project',id,'--kind',track.kind,'--target',track.target,'--frame',String(frame));probes.push({track:i,kind:track.kind,target:track.target,frame});
  }
 }
 const req=path.join(out,'history-request.json');fs.writeFileSync(req,JSON.stringify({revision:opened.revision,history:true}));
 const history=cli('archive-mesh-history','mesh','--project',id,'--request',req);
 const saved=cli('archive-save-reopened','project','save','--project',id,'--output',path.join(out,'recovered-motion.arcd'));
 console.log('archive restored',frames,'frames, tracks',anim.tracks.length,'mesh steps',history.length,'inspect probes',probes.length);
 const movie=cli('native-rerender','animation','render','--project',id,'--frames',anim.start+':'+anim.end,'--resolution','960x540','--realtime','--output',path.join(out,'Sea-Breeze-eyewear-archive-native-motion.mp4'));
 console.log('native rerender',movie);
 const chosen=[anim.start,Math.round(anim.start+frames*.22),Math.round(anim.start+frames*.35),Math.round(anim.start+frames*.58),anim.end];
 const stills=cli('native-stills-rerender','animation','render','--project',id,'--frames',[...new Set(chosen)].join(','),'--resolution','960x540','--realtime','--output',path.join(out,'native-recovered-stills.png'));
 fs.writeFileSync(path.join(out,'recovery-receipt.json'),JSON.stringify({sourceArchiveSHA256:sourceSha,sourceArchiveUnchanged:hash(fs.readFileSync(source))===sourceSha,sourceArchiveOnly:true,animationFrames:frames,animationTracks:anim.tracks.length,inspectProbes:probes,movie,stills,stillsSourceFrame:chosen},null,2));
}finally{server.kill('SIGTERM');fs.writeFileSync(path.join(out,'server.log'),log)}
