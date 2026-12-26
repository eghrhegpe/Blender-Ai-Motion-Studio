/** Independently verify the particular edit-cage route "one open boundary
 * loop extruded by one global-axis delta". This is not a GUI input receipt.
 * Strictly declines other E variants; never falls back after a proof failure. */
const TOL=3e-6;
const assert=(v,msg)=>{if(!v)throw Error('open boundary extrusion: '+msg);};
const vec=p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite);
const deltaOf=(a,b)=>a.map((x,i)=>x-b[i]),near=(a,b)=>vec(a)&&vec(b)&&Math.hypot(...deltaOf(a,b))<=TOL;
const key=p=>p.join(',');
const edge=(x,y)=>x<y?x+':'+y:y+':'+x;
const orient=(x,y)=>x+':'+y;
const cycle=f=>{
 let k=f.indexOf(Math.min(...f));return [...f.slice(k),...f.slice(0,k)].join(',');
};
const faceSet=f=>f.slice().sort((a,b)=>a-b).join(',');
const same=(a,b)=>a.size===b.size&&[...a].every(x=>b.has(x));
function readCage(t,side){
 assert(t?.mode==='EDGE'&&Array.isArray(t.v)&&t.v.length>0&&t.v.length<=10000&&t.v.every(vec)&&Array.isArray(t.e)&&Array.isArray(t.f),'invalid '+side+' edit cage');
 const vid=i=>Number.isInteger(i)&&i>=0&&i<t.v.length;
 const coords=new Map();for(const [i,p] of t.v.entries()){assert(!coords.has(key(p)),'ambiguous coincident '+side+' vertex');coords.set(key(p),i);}
 const edges=new Map();
 for(const e of t.e){assert(Array.isArray(e)&&e.length===2&&e.every(vid)&&e[0]!==e[1],'invalid '+side+' edge');let k=edge(...e);assert(!edges.has(k),'duplicate '+side+' edge');edges.set(k,[]);}
 const faces=new Set(),faceIds=new Set(),vertexFaces=Array.from({length:t.v.length},()=>[]);
 for(const [i,f] of t.f.entries()){
  assert(Array.isArray(f)&&f.length>=3&&new Set(f).size===f.length&&f.every(vid),'invalid '+side+' face');
  const k=faceSet(f);assert(!faceIds.has(k),'duplicate '+side+' face');faceIds.add(k);faces.add(cycle(f));for(const u of f)vertexFaces[u].push(i);
  for(let j=0;j<f.length;j++){
   const a=f[j],b=f[(j+1)%f.length],entries=edges.get(edge(a,b));assert(entries,'face edge absent in '+side+' cage');entries.push(orient(a,b));assert(entries.length<=2,'nonmanifold '+side+' edge');
  }
 }
 for(const v of edges.values())assert(v.length===1||v.length===2&&v[0]!==v[1],'loose or inconsistently oriented '+side+' edge');
 assert(vertexFaces.every(v=>v.length>0),'unreferenced '+side+' vertex');
 assert(Array.isArray(t.sel)&&t.sel.length===3&&t.sel.every((s,i)=>Array.isArray(s)&&new Set(s).size===s.length&&s.every(x=>Number.isInteger(x)&&x>=0&&x<[t.v.length,t.e.length,t.f.length][i]))&&t.sel[2].length===0,'invalid '+side+' edge-mode selection');
 const selected=new Set(t.sel[0]),selEdges=new Set();const neighbors=new Map([...selected].map(u=>[u,new Set()]));
 for(const r of t.sel[1]){
  const [u,v]=t.e[r],k=edge(u,v);assert(selected.has(u)&&selected.has(v)&&edges.get(k).length===1,'selected '+side+' edge is not a boundary or not selected vertices');selEdges.add(k);neighbors.get(u).add(v);neighbors.get(v).add(u);
 }
 assert(selected.size>=3&&selEdges.size===selected.size&&[...neighbors.values()].every(v=>v.size===2),'selected '+side+' edges do not form one closed ring');
 const seen=new Set(),pending=[[...selected][0]];while(pending.length){const u=pending.pop();if(seen.has(u))continue;seen.add(u);pending.push(...neighbors.get(u));}
 assert(same(seen,selected),'disconnected '+side+' boundary ring');
 return {coords,edges,faces,faceIds,vertexFaces,selected,selEdges};
}
// Position lookup is bounded and rejects ambiguous near-coincident cage rows.
function locator(points){
 const buckets=new Map();const grid=p=>p.map(x=>Math.floor(x/TOL));const k=p=>p.join(':');
 points.forEach((p,i)=>{let g=k(grid(p));if(!buckets.has(g))buckets.set(g,[]);buckets.get(g).push(i);});
 return p=>{
  assert(vec(p),'invalid evaluated coordinate');
  const g=grid(p),matches=[];
  for(let i=-1;i<=1;i++)for(let j=-1;j<=1;j++)for(let l=-1;l<=1;l++)for(const x of buckets.get(k([g[0]+i,g[1]+j,g[2]+l]))??[])if(near(p,points[x]))matches.push(x);
  assert(matches.length===1,'evaluated position lacks unique source cage vertex');return matches[0];
 };
}
function verifySurface(t,cage,world,side){
 assert(Array.isArray(world)&&world.length>0&&world.length%3===0&&world.length<=300000,'invalid '+side+' evaluated triangle rows');
 const locate=locator(t.v),rows=world.map(locate);
 if(t.triangles!==undefined)assert(Array.isArray(t.triangles)&&t.triangles.length===rows.length&&t.triangles.every((x,i)=>x===rows[i]),side+' evaluated triangle rows differ from source mapping');
 const meshFaces=t.f.map(f=>new Set(f)),seen=new Set(),triCounts=t.f.map(()=>0),incidence=t.f.map(()=>new Map());
 for(let i=0;i<rows.length;i+=3){
  const ids=rows.slice(i,i+3),k=faceSet(ids),owners=cage.vertexFaces[ids[0]].filter(j=>ids.every(v=>meshFaces[j].has(v)));
  assert(new Set(ids).size===3&&!seen.has(k)&&owners.length===1,'duplicate, collapsed, or ambiguously owned '+side+' evaluated triangle');seen.add(k);
  const [p,q,r]=world.slice(i,i+3),a=deltaOf(q,p),b=deltaOf(r,p);
  assert(Math.hypot(a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])>1e-14,'degenerate '+side+' evaluated triangle');
  const owner=owners[0];triCounts[owner]++;
  for(let j=0;j<3;j++){const u=ids[j],v=ids[(j+1)%3],k=edge(u,v),map=incidence[owner];if(!map.has(k))map.set(k,[]);map.get(k).push(orient(u,v));}
 }
 for(const [i,f] of t.f.entries()){
  assert(triCounts[i]===f.length-2,'incomplete '+side+' evaluated face triangulation');
  const map=incidence[i],outer=new Set(f.map((v,j)=>edge(v,f[(j+1)%f.length])));
  for(let j=0;j<f.length;j++){const a=f[j],b=f[(j+1)%f.length],v=map.get(edge(a,b));assert(v?.length===1&&v[0]===orient(a,b),'incorrect '+side+' evaluated face boundary');}
  for(const [k,v] of map)if(!outer.has(k))assert(v.length===2&&v[0]!==v[1],'invalid '+side+' evaluated internal triangulation edge');
 }
 return rows.length/3;
}
export function verifyOpenBoundaryExtrude({before,after,delta,beforeWorld,afterWorld}){
 assert(vec(delta)&&delta.filter(v=>v!==0).length===1&&Math.hypot(...delta)>2*TOL,'invalid nonzero global-axis delta');
 const b=readCage(before,'before'),a=readCage(after,'after'),n=b.selected.size;
 assert(a.selected.size===n&&after.v.length===before.v.length+n&&after.e.length===before.e.length+2*n&&after.f.length===before.f.length+n,'wrong extrusion topology growth');
 // Retained coordinates must be exact; old numeric vertex indices are not
 // assumed stable. Resolve the entire old cage independently in the new cage.
 const retained=before.v.map(p=>a.coords.get(key(p))),retainedSet=new Set(retained);
 assert(!retainedSet.has(undefined)&&retainedSet.size===before.v.length&&[...a.selected].every(u=>!retainedSet.has(u)),'retained or selected vertex changed');
 const findNew=locator(after.v),translated=new Map();
 let maxTranslationError=0;
 for(const u of b.selected){
  const target=before.v[u].map((v,k)=>v+delta[k]),v=findNew(target);
  assert(a.selected.has(v)&&!retainedSet.has(v),'translated vertex not a new selected vertex');
  translated.set(u,v);maxTranslationError=Math.max(maxTranslationError,Math.hypot(...deltaOf(after.v[v],target)));
 }
 assert(translated.size===n&&same(new Set(translated.values()),a.selected),'translated ring is not bijective');
 const retainedEdges=new Set(before.e.map(([u,v])=>edge(retained[u],retained[v]))),expectedEdges=new Set(retainedEdges);
 const retainedFaces=new Set(before.f.map(f=>cycle(f.map(i=>retained[i])))),expectedFaces=new Set(retainedFaces);
 const expectedRing=new Set();const expectedQuads=new Set();
 for(const row of before.sel[1]){
  const [u,v]=before.e[row],oldEdge=edge(retained[u],retained[v]),newEdge=edge(translated.get(u),translated.get(v));
  assert(a.edges.get(oldEdge)?.length===2&&a.edges.get(newEdge)?.length===1,'extruded edge incidence does not move boundary');
  expectedRing.add(newEdge);expectedEdges.add(newEdge);expectedEdges.add(edge(retained[u],translated.get(u)));expectedEdges.add(edge(retained[v],translated.get(v)));
  // Existing directed face boundary determines the required opposite
  // orientation on the side face, independent of edge list row ordering.
  const direction=b.edges.get(edge(u,v))[0];
  const [x,y]=direction===orient(u,v)?[u,v]:[v,u];
  const quad=[retained[y],retained[x],translated.get(x),translated.get(y)];
  expectedFaces.add(cycle(quad));expectedQuads.add(faceSet(quad));
 }
 assert(expectedQuads.size===n&&same(expectedRing,a.selEdges)&&same(expectedEdges,new Set(a.edges.keys()))&&same(expectedFaces,a.faces),'extrusion faces, connectors or selected ring differ');
 if(after.origins!==undefined){
  assert(Array.isArray(after.origins)&&after.origins.length===after.v.length&&after.origins.every(vec),'invalid extrusion origin cage');
  assert(retained.every((v,i)=>near(after.origins[v],before.v[i]))&&[...translated].every(([u,v])=>near(after.origins[v],before.v[u])),'extrusion origin cage differs from verified retained or translated vertices');
 }
 const beforeTriangles=verifySurface(before,b,beforeWorld,'before'),afterTriangles=verifySurface(after,a,afterWorld,'after');
 return Object.freeze({ringVertices:n,generatedQuads:n,maxTranslationError,beforeTriangles,afterTriangles});
}
