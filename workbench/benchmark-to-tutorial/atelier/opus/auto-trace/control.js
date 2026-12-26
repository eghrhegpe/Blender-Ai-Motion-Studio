import {THREE} from '../core/materials.js';
export function append(ctx){
 const a=ctx.batch('a'),b=ctx.batch('b');
 a.box(0,0,0,1,1,1);
 b.box(1,0,0,1,1,1);
 a.box(2,0,0,1,1,1);
}
export function rewritePosition(ctx){
 const a=ctx.batch('a');
 a.box(0,0,0,1,1,1);
 a.pos[0]+=0.125;
 a.box(2,0,0,1,1,1);
}
export function rewriteIndex(ctx){
 const a=ctx.batch('a');
 a.box(0,0,0,1,1,1);
 const v=a.idx[0];a.idx[0]=a.idx[1];a.idx[1]=v;
 a.box(2,0,0,1,1,1);
}
export function deleteObject(ctx){
 const m=ctx.dyn(b=>b.box(0,0,0,1,1,1));
 ctx.scene.remove(m);
}
export function transformObject(ctx){
 const m=ctx.dyn(b=>b.box(0,0,0,1,1,1));
 m.position.x=1;
}
export function changedColor(ctx){
 const a=ctx.batch('a');
 a.box(0,0,0,1,1,1);
 a.col[0]=(a.col[0]+1)%256;
}
