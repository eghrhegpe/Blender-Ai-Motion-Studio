// Stateless sampling keeps seeks, reverse stepping and dropped frames consistent.
function cameraAt(steps,n,f,reduced){
 const {focus:b,camera}=steps[n],a=steps[n-1]?.focus||b
 if(f<camera.start)return a
 if(reduced||a===b||f>=camera.start+camera.duration)return b
 const t=(f-camera.start)/camera.duration
 const u=t*t*t*(10+t*(-15+6*t))
 const r0=a.fit||a.radius,r1=b.fit||b.radius
 const fit=r0*Math.pow(r1/r0,u)
 // Move farther in world space when wide, braking near the detail.
 const w=Math.abs(r1-r0)<1e-7?u:(fit-r0)/(r1-r0)
 const mix=(x,y,k)=>x+(y-x)*k
 const yaw=((b.view[0]-a.view[0]+540)%360)-180
 return {...b,fit,center:a.center.map((x,j)=>mix(x,b.center[j],w)),
  view:[a.view[0]+yaw*u,mix(a.view[1],b.view[1],u)],
  context:mix(+!!a.overview,+!!b.overview,u)}
}
