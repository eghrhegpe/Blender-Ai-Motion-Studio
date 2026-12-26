import {Batch} from './submission/src/core/geo.js';
import crypto from 'node:crypto';
for (const key of ['plate','plate32','column','bands','lotus']) {
 const m=await import('./submission/src/scene/teach-'+key+'.js');
 const b=new Batch(),res=m.buildStarGlobe({batch:()=>b});
 if(res!==b)throw Error('unexpected');
 const g=b.geo(); const p=g.attributes.position.array, i=g.index.array;
 const min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];
 for(let k=0;k<p.length;k++){min[k%3]=Math.min(min[k%3],p[k]);max[k%3]=Math.max(max[k%3],p[k]);}
 const hex=x=>crypto.createHash('sha256').update(Buffer.from(x.buffer,x.byteOffset,x.byteLength)).digest('hex');
 console.log(JSON.stringify({key,verts:g.attributes.position.count,triangles:g.index.count/3,bbox:[min,max],position:hex(p),index:hex(i)}));
}
