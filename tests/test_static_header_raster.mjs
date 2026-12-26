import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import fs from 'node:fs/promises';
import {resolveStaticHeaderPlan} from '../scripts/arachne_hud_backdrop.mjs';
const sharp=createRequire(import.meta.url)('sharp'),file=process.env.V8_OVERLAY_TEST;
const make=title=>({W:960,H:810,fps:30,frames:{length:100},chapters:[],visual:{
 title,credit:'Blender · BAMS',creditX:Math.min(320,Math.max(155,50+Array.from(title).length*28)),theme:'网格造形 / 建模练习'}});
test('actual pinned header places long course title and credit without overlap or taller row',{skip:!file},async()=>{
 const bytes=await fs.readFile(file);
 assert.equal(createHash('sha1').update(Buffer.from('blob '+bytes.length+'\0')).update(bytes).digest('hex'),'590ad52aaef95db5e66cc5150ce9d190803174a6');
 const {overlay}=await import(pathToFileURL(file));
 const plan=make('抽屉办公桌 · 真实尺寸直建'),r=await resolveStaticHeaderPlan({sharp,overlay,plan});
 assert.equal(plan.visual.creditX,320);
 assert(r.evidence.titleCreditGap>=12&&r.evidence.creditThemeGap>=12);
 assert.equal(r.plan.visual.title,plan.visual.title);
 assert.equal(r.plan.visual.credit,plan.visual.credit);
 assert(r.evidence.titleBounds[3]<46&&r.evidence.creditBounds[3]<46&&r.evidence.themeBounds[3]<46);
 const short=make('八角笔筒'),s=await resolveStaticHeaderPlan({sharp,overlay,plan:short});
 assert.equal(s.plan,short,'noncolliding legacy layout must remain identical');
 await assert.rejects(resolveStaticHeaderPlan({sharp,overlay,plan:make('超长标题'.repeat(30))}),/clipped|cannot fit/);
});
