/** Shared, browser-safe native semantic presentation. Not GUI verification. */
(function(root){
'use strict';
const finite=v=>typeof v==='number'&&Number.isFinite(v);
function archivedCandidate(s){
 const g=s?.gui,p=s?.params;
 if(!p||g?.status!=='candidate-not-executed'||Object.hasOwn(g,'keys')||p.bevel||p.radius||
    !Array.isArray(g.menu)||!g.menu.length||!g.menu.every(x=>typeof x==='string'&&x.trim()))return null;
 return '候选路径（未核验） '+g.menu.join(' › ');
}
function equivalentNativeRoute(s){
 const p=s?.params,g=s?.gui,t=s?.teaching,sp=t?.geometry?.sourcePart,cli=t?.singlePartCLI;
 const names={cube:'立方体',cylinder:'圆柱体',sphere:'UV 球体',cone:'圆锥体'};
 const shape=names[p?.shape];
 const vec=v=>Array.isArray(v)&&v.length===3&&v.every(finite);
 const eq=(a,b)=>vec(a)&&vec(b)&&a.every((v,i)=>Math.abs(v-b[i])<1e-8);
 const input=cli?.input,argv=['--json','part','add','--file','state.json','--from',input];
 const cliShape=typeof input==='string'&&/^micro\/[0-9]+\.json$/.test(input)&&
   JSON.stringify(cli.argv)===JSON.stringify(argv)&&cli.shell==='arachne '+argv.join(' ');
 if(!shape||!archivedCandidate(s)||!p.material||t?.perPartReplayVerified!==true||cli?.kind!=='part add'||cli.part!==s.name||!cliShape||
   !/^[a-f0-9]{64}$/.test(cli.sha256??'')||sp?.shape!==p.shape||sp.bevel||sp.radius||!eq(sp.size,p.size)||
   !vec(p.size)||p.size.some(v=>v<=0)||!vec(p.position)||!eq(p.rotation,[0,0,0])||
   !eq(g.rotationXYZ_Zup_deg,[0,0,0])||!eq(g.positionXYZ_Zup_m,[p.position[0],-p.position[2],p.position[1]])||
   !eq(g.dimensionsXYZ_Zup_m,[p.size[0],p.size[2],p.size[1]])||
   JSON.stringify(g.menu)!==JSON.stringify(['物体模式','Shift+A','网格',shape]))return null;
 return {route:g.menu.slice(1).join(' › '),basis:'archived primitive + dimensions/position axis mapping; no GUI, UV or material equivalence proof'};
}
function nativeDimensionText(step){
 const p=step?.params;if(!p||!Array.isArray(p.size)||p.size.length!==3||p.size.some(v=>!finite(v)||v<=0))return '';
 const fmt=v=>String(Number(v.toFixed(4)));
 return '尺寸 '+p.size.map(fmt).join(' × ')+' m'+(finite(p.bevel)&&p.bevel>0?' · 圆角 '+fmt(p.bevel)+' m':'')+(finite(p.radius)&&p.radius>0?' · 轮廓半径 '+fmt(p.radius)+' m':'');
}

const api=Object.freeze({archivedCandidate,equivalentNativeRoute,nativeDimensionText});
if(typeof module==='object'&&module.exports)module.exports=api;
else root.ARACHNE_NATIVE_ROUTE=api;
})(globalThis);
