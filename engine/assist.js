// Distances are CSS pixels. Compare interpolated eye depth on the active mesh.
function occluded([x,y,z],points,triangles){
 for(const [a,b,c] of triangles){
  const [ax,ay,az]=points[a],[bx,by,bz]=points[b],[cx,cy,cz]=points[c]
  const det=(by-cy)*(ax-cx)+(cx-bx)*(ay-cy)
  if(Math.abs(det)<1e-8)continue
  const u=((by-cy)*(x-cx)+(cx-bx)*(y-cy))/det
  const v=((cy-ay)*(x-cx)+(ax-cx)*(y-cy))/det
  if(Math.min(u,v,1-u-v)>=-1e-7&&u*az+v*bz+(1-u-v)*cz>z+1e-6)return true
 }
 return false
}

// The original scan lets the last visible edge win a distance tie.
function pickBlindEdge(near,visible){
 let nearest=null
 for(const item of near)if(!nearest||item[2]<=nearest[2])nearest=item
 if(!nearest||visible(nearest[1]))return nearest
 // Only the known-hidden nearest edge is skipped; keep the old order otherwise.
 let hit=null,best=14
 for(const item of near)if(item!==nearest&&item[2]<=best&&visible(item[1])){
  hit=item;best=item[2]
 }
 return hit
}

function createAssist(canvas,help){
 const original=help.textContent
 const ring=document.createElement('span')
 ring.id='snap'
 ring.style.cssText='position:absolute;pointer-events:none;transform:translate(-50%,-50%);width:20px;height:20px;border:2px solid #fff59b;border-radius:50%;box-shadow:0 0 0 2px #17232d,0 0 14px #ffbd46;background:radial-gradient(#fff 2px,#122028 3px,transparent 4px)'
 ring.hidden=true
 const area=document.createElement('span')
 area.id='areaHint'
 area.hidden=true
 canvas.after(area,ring)
 let mouse,edges=[],surface,project,result,hitIndex
 const signed=n=>n>0?'+'+n:n
 function paint(picking=false){
  let hit=null,best=14,projected
  hitIndex=-1
  const blind=exercise?.round>0
  const blindPick=blind&&picking
  const meshEdges=blindPick?surface[2]:null
  // In dense blind picking, edges and visibility share this one projection.
  // Do not eagerly project a large population of disconnected vertices.
  const reuse=meshEdges?.length>=64&&surface[0].length<=meshEdges.length
  const candidates=reuse?meshEdges:blindPick?meshEdges.map(pair=>pair.map(k=>surface[0][k])):edges
  const near=blindPick&&candidates.length>=64?[]:null
  const visible=p=>{
   projected=projected||surface[0].map(project)
   return !occluded(p,projected,surface[1])
  }
  if(mouse&&reuse)projected=surface[0].map(project)
  if(mouse&&(!blind||picking))for(const [index,edge] of candidates.entries()){
   const [a,b]=reuse?[projected[edge[0]],projected[edge[1]]]:edge.map(project)
   const dx=b[0]-a[0],dy=b[1]-a[1]
   const len=dx*dx+dy*dy
   if(len<1)continue
   const t=Math.max(0,Math.min(1,((mouse[0]-a[0])*dx+(mouse[1]-a[1])*dy)/len))
   const p=a.map((x,k)=>x+t*(b[k]-x))
   const d=Math.hypot(mouse[0]-p[0],mouse[1]-p[1])
   if(d<=best){
    if(near)near.push([index,p,d])
    else if(visible(p)){best=d;hit=p;hitIndex=index}
   }
  }
  if(near){
   const selected=pickBlindEdge(near,visible)
   if(selected){hitIndex=selected[0];hit=selected[1]}
  }
  if(blind&&picking)hitIndex=exercise.edges.indexOf(hitIndex)
  ring.hidden=blind||!hit
  area.hidden=exercise?.round!==1||!edges.length
  if(!area.hidden){
   const pts=edges.flat().map(project)
   for(const [k,pos,size] of [[0,'left','width'],[1,'top','height']]){
    const values=pts.map(p=>p[k]),lo=Math.min(...values),hi=Math.max(...values)
    area.style[pos]=(lo+hi)/2+'px'
    area.style[size]=Math.max(90,(hi-lo)*1.55)+'px'
   }
  }
  if(hit){ring.style.left=hit[0]+'px';ring.style.top=hit[1]+'px'}
  if(exercise){
   const {picked,edges:ids,message,error}=exercise
   help.textContent=picked.size+' / '+ids.length+'　'+message
   help.style.color=error?'#ffac94':picked.size?'#79ffe0':'#fff19b'
   return
  }
  const text=result?result.label+'完成　顶点 '+signed(result.vertices)+'　边 '+signed(result.edges)
   :hit?'已对准目标边　·　拖动旋转':edges.length?'靠近黄线，定位目标边':original
  if(help.textContent!==text){
   help.textContent=text
   help.style.color=result?'#78ffdb':edges.length?'#fff19b':''
  }
 }
 return {
  pick(x,y){mouse=[x,y];paint(true);return hitIndex},
  clear(){edges=[];result=null;paint()},
  leave(){mouse=null;paint()},
  hover(x,y){mouse=[x,y];if(edges.length)paint()},
  update(lines,mesh,change,projection){
   edges=lines;surface=mesh;result=change;project=projection;paint()
  }
 }
}
