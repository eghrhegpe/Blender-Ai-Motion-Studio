import test from 'node:test';
import assert from 'node:assert/strict';
import {safeCalloutPanel,targetSafeOverlay} from '../scripts/arachne_target_callout.mjs';
const w=1280,h=720,group=[369.9039008936,65.6672614862,997.3200348421,592.2595656834];
const cases=[
 // Exact V7 source projection/anchor evidence (converted from NDC and
 // native camera readback). Full 4-part group bound is conservative for 416.
 {targetRect:[408.29881451599,421.30233581198,933.07212443262,450.03883660373],anchor:[639.9999999999997,439.0991827699394]},
 {targetRect:[570.13983138634,438.03379472555,714.56824558481,559.98426675045],anchor:[639.9999999999998,495.74622338670315]}
];
const disjoint=(a,b,p=12)=>a[2]+p<=b[0]||b[2]+p<=a[0]||a[3]+p<=b[1]||b[3]+p<=a[1];

test('actual V7 target and assembly projections support non-overlapping cards',()=>{
 for(const c of cases){
  const t=safeCalloutPanel({...c,groupRect:group,cardWidth:284,cardHeight:50,w,h});
  assert.ok(t);assert.equal(t.groupClear,true);assert.equal(t.side,'left');
  assert.ok(disjoint(t.panelRect,c.targetRect));assert.ok(disjoint(t.panelRect,group));
  assert.ok(t.panelRect[0]>=24&&t.panelRect[1]>=217&&t.panelRect[2]<=1256&&t.panelRect[3]<=666);
  assert.ok(t.panelRect[2]===t.endpoint[0]);
 }
});

test('reject full assembly, invalid target, mismatched group, and off-target anchor; valid target fallback only if group null',()=>{
 const c={...cases[0],cardWidth:284,cardHeight:50,w,h};
 assert.equal(safeCalloutPanel({...c,groupRect:[0,0,w,h]}),null);
 assert.equal(safeCalloutPanel({...c,groupRect:[100,100,200,200]}),null);
 assert.equal(safeCalloutPanel({...c,groupRect:[-1,0,w,h]}),null);
 assert.equal(safeCalloutPanel({...c,anchor:[200,200]}),null);
 assert.equal(safeCalloutPanel({...c,targetRect:null}),null);
 assert.ok(safeCalloutPanel({...c,groupRect:null}));
 assert.equal(safeCalloutPanel({...c,groupRect:null}).groupClear,false);
});

// Small mock of the *insertion contract*; not a copied V8 renderer. The
// integration separately exercises the real pinned overlay with actual PNGs.
function overlay(f,r){
 const a=r.anchors.active;
 return Buffer.from('<svg><text>header</text>'+ (f.active!=null?
 '<path d="M'+a[0]+' '+a[1]+'L668 416" fill="none" stroke="#9bf1dd"/>'+
 '<circle cx="'+a[0]+'" cy="'+a[1]+'" r="3" fill="#9bf1dd"/>'+
 '<rect x="668" y="391" width="284" height="50" fill="#0e242e"/><text>exact label</text><text>exact dimensions</text>':'')+
 (f.op.detail?'<text>'+f.op.detail+'</text>':'')+'<rect id="rail"/>'+(f.extraSvg||'')+'</svg>');
}

test('reuses old card glyphs, relocates only card, and preserves true native point',()=>{
 const c=cases[0],frame={active:415,activeLabel:'exact label',op:{annotation:'exact dimensions'}},render={anchors:{active:c.anchor}};
 const r=targetSafeOverlay({overlay,frame,render,plan:{W:w,H:h},...c,groupRect:group});
 const p=r.placement,s=String(r.svg);
 assert.equal(p.mode,'target-safe-card');assert.ok(p.groupClear);assert.deepEqual(p.anchor,c.anchor);
 assert.ok(s.includes('<circle cx="'+c.anchor[0]+'" cy="'+c.anchor[1]+'"'));
 assert.ok(s.includes('<g transform="translate('));assert.ok(s.includes('<rect x="668" y="391" width="284" height="50" fill="#0e242e"/><text>exact label</text><text>exact dimensions</text></g>'));
 assert.ok(s.includes('L'+p.endpoint[0].toFixed(1)+' '+p.endpoint[1].toFixed(1)));
 assert.ok(s.endsWith('<rect id="rail"/></svg>'));
 assert.ok(disjoint(p.panelRect,c.targetRect));
});

test('no safe group-space: only exact native anchor glyph and HUD dimensions',()=>{
 const c=cases[1],frame={active:416,op:{annotation:'exact dimensions'}},render={anchors:{active:c.anchor}};
 const r=targetSafeOverlay({overlay,frame,render,plan:{W:w,H:h},...c,groupRect:[0,0,w,h]});
 assert.equal(r.placement.mode,'anchor-only');assert.equal(r.placement.panelRect,null);
 const s=String(r.svg);assert.ok(s.includes('<text>exact dimensions</text>'));assert.ok(s.includes('<circle cx="'+c.anchor[0]+'" cy="'+c.anchor[1]+'"'));
 assert.ok(!s.includes('exact label'));assert.ok(!s.includes('id="card"'));
});

test('unknown/non-contiguous callout output or fake anchor fails closed',()=>{
 const c=cases[0],frame={active:415,op:{annotation:'exact dimensions'}},render={anchors:{active:c.anchor}};
 const arg={frame,render,plan:{W:w,H:h},...c,groupRect:group};
 assert.throws(()=>targetSafeOverlay({...arg,overlay:(f,r)=>overlay(f,r).toString().replace('<circle','<ellipse')}),/structure/);
 assert.throws(()=>targetSafeOverlay({...arg,overlay:(f,r)=>overlay(f,r).toString().replace('cx="'+c.anchor[0]+'"','cx="1"')}),/ray anchor/);
});
