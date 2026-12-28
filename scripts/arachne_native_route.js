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
// Archived guide explicitly names the conditional transform panel entry. This
// supports an absolute field-fill route only, not synthetic S/G or historical keys.
const transformPanelNote='选定对应对象后按 N（仅未打开时），项目→变换；填写精确数值；不猜测鼠标位置。';
const placementScope='尺寸/位置等效推导 · GUI 未实测';
function equivalentNativePlacement(s){
 const mapped=equivalentNativeRoute(s);if(!mapped)return null;
 const p=s.params,g=s.gui,t=s.teaching,sp=t.geometry.sourcePart;
 // Legacy entry-only hints remain available, but actionable placement requires
 // the archived transform controls and explicit source units/version.
 if(sp.units!=='m'||sp.version!==1||!/^[a-f0-9]{64}$/.test(sp.id??'')||
    !Array.isArray(g.notes)||!g.notes.includes(transformPanelNote))return null;
 const operationFields=new Set(['name','shape','size','position','rotation','material','bevel','radius']);
 const sourceFields=new Set(['id','shape','size','units','version','bevel','radius']);
 const absent=v=>v===undefined||v===null||v===0;
 if(Object.keys(p).some(k=>!operationFields.has(k))||Object.keys(sp).some(k=>!sourceFields.has(k))||
    ![p.bevel,p.radius,sp.bevel,sp.radius].every(absent))return null;
 return {scope:placementScope,basis:mapped.basis+'; archived conditional N/project/transform control note',
  coordinateFrame:'Z-up XYZ',units:'m',
  entry:{keys:[g.menu[1]],menu:g.menu.slice(2).join(' › '),scope:'形体入口 · 未实测'},
  transformPanel:{key:'N',optional:true,menu:'项目 › 变换',condition:'仅面板未打开时'},
  dimensionsXYZ_Zup_m:[...g.dimensionsXYZ_Zup_m],
  positionXYZ_Zup_m:[...g.positionXYZ_Zup_m],
  rotationXYZ_Zup_deg:[...g.rotationXYZ_Zup_deg],
  limitations:'只验证归档的坐标换轴；没有验证实际 GUI 输入、UV、拓扑或材质。尺寸和位置按绝对字段设定，不声称执行 S/G。'};
}
function nativePlacementText(step){
 const p=equivalentNativePlacement(step);if(!p)return null;
 const values=v=>v.map(n=>String(Number(n.toFixed(6)))).join(' / ');
 return {scope:p.scope,coordinateFrame:p.coordinateFrame,
  dimensions:'XYZ '+values(p.dimensionsXYZ_Zup_m)+' m',
  position:'XYZ '+values(p.positionXYZ_Zup_m)+' m',
  transformPanel:p.transformPanel};
}
const nativeShapeLabels=Object.freeze({cube:'立方体',cylinder:'圆柱体',sphere:'球体',cone:'圆锥体',ring:'圆环件',torus:'圆环体',plane:'平面',knob:'旋钮轮廓',cyclorama:'弧面背景'});
function nativeShapeLabel(step){
 const p=step?.params;if(!p)return '';
 return (finite(p.bevel)&&p.bevel>0?'圆角':'')+(nativeShapeLabels[p.shape]||'原生 '+(p.shape||'形状'));
}
function nativeRadiusLabel(step){return step?.params?.shape==='ring'?'内半径':'轮廓半径';}
function nativeDimensionText(step){
 const p=step?.params;if(!p||!Array.isArray(p.size)||p.size.length!==3||p.size.some(v=>!finite(v)||v<=0))return '';
 const fmt=v=>String(Number(v.toFixed(4)));
 return '尺寸 '+p.size.map(fmt).join(' × ')+' m'+(finite(p.bevel)&&p.bevel>0?' · 圆角 '+fmt(p.bevel)+' m':'')+(finite(p.radius)&&p.radius>0?' · '+nativeRadiusLabel(step)+' '+fmt(p.radius)+' m':'');
}

const api=Object.freeze({archivedCandidate,equivalentNativeRoute,equivalentNativePlacement,nativePlacementText,nativeDimensionText,nativeShapeLabel,nativeRadiusLabel});
if(typeof module==='object'&&module.exports)module.exports=api;
else root.ARACHNE_NATIVE_ROUTE=api;
})(globalThis);
