// Inspect the Model write boundary so a repeated paint is distinguishable
// from a shape that never reached any cells. Keep nested calls in their parent.
export function observe(Model) {
  const logs=new WeakMap(), write=Model.prototype.setN;
  Model.prototype.setN=function(x,y,z,...args) {
    const call=logs.get(this)?.active;
    if(call) {
      const k=this.k(x,y,z);
      call.writes++;
      if(k>=0 && !call.before.has(k)) call.before.set(k,[this.data[k],this.nrm[k]]);
    }
    return write.call(this,x,y,z,...args);
  };
  for(const name of ['box','fill','rod','cyl','cylX','cylZ','sphere','ellipsoid','set']) {
    const fn=Model.prototype[name];
    if(!fn) throw Error('Missing '+name);
    Model.prototype[name]=function(...args) {
      if(!logs.has(this)) logs.set(this,{steps:[]});
      const log=logs.get(this);
      if(log.active) return fn.apply(this,args);
      // Only the third, experimental pass changes arguments. Leave empty
      // space carving, procedural materials and nonpositive radii alone.
      if(logs.variant) {
        const candidate=sampleGap(this,name,args);
        if(candidate) args=candidate.args;
      }
      const call=log.active={before:new Map(),writes:0};
      let result;
      try { result=fn.apply(this,args); } finally { log.active=null; }
      let step=log.steps.at(-1);
      if(step?.name!==name) {
        step={name,count:0,add:0,clear:0,paint:0,miss:0,outside:0,unchanged:0,normalOnly:0};
        log.steps.push(step);
      }
      step.count++;
      let changed=false, normal=false;
      for(const [i,[prev,n]] of call.before) {
        if(n!==this.nrm[i]) normal=true;
        if(prev===this.data[i]) continue;
        changed=true;
        if(!prev) step.add++;
        else if(!this.data[i]) step.clear++;
        else step.paint++;
      }
      if(!call.writes) {
        step.miss++;
        const candidate=sampleGap(this,name,args);
        if(candidate) (step.gaps??=[]).push({call:step.count,...candidate});
      } else if(!call.before.size) step.outside++;
      else if(!changed) step[normal?'normalOnly':'unchanged']++;
      step.data=this.data.slice();
      return result;
    };
  }
  return logs;
}

// Both tests follow the pinned Vox.box / Vox.cyl sampling conventions.
export function sampleGap(model,name,values) {
  const args=[...values], s=model.vs;
  if(name==='cyl' && Number.isInteger(args[5]) && args[5]>0 && args[2]>0 && args[4]>args[3] && !args[6]) {
    const offset=a=>(Math.floor(a/s)+.5)*s-a;
    const distance=Math.hypot(offset(args[0]),offset(args[1]));
    if(distance>=args[2]) {
      const radius=args[2];
      args[2]=Math.ceil((distance+.001)*1000)/1000;
      return {distance,radius,args};
    }
  }
  if(name==='box' && Number.isInteger(args[6]) && args[6]>0) {
    const axes=[];
    for(let i=0;i<3;i++) {
      const a=args[i], b=args[i+3];
      if(a===b) return;
      if(model.i(a)!==model.i(b)) continue;
      axes.push('XYZ'[i]);
      const half=Math.sign(b-a)*s*.51;
      args[i]=(a+b)/2-half;
      args[i+3]=(a+b)/2+half;
    }
    if(axes.length) return {axes,original:values,args};
  }
}
