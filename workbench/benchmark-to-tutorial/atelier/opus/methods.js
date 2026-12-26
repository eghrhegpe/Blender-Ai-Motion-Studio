// The proxy is ephemeral. A chained method returns the real Batch again.
export function recordMethods(ctx) {
  let sites = new Map();
  globalThis.__bamsReceiver = (batch,line,column,expression) => new Proxy(batch,{
    get(target,name) {
      return (...args)=>{
        const start=target.ni;
        const result=target[name](...args);
        const key=line+':'+column;
        if(!sites.has(key)) sites.set(key,{name,line,column,expression,count:0,triangles:0,
          bounds:[],colors:new Set(),nonzero:0,ranges:[]});
        const site=sites.get(key);
        site.count++;
        site.triangles+=(target.ni-start)/3;
        if(target===ctx.groups.get('inside')?.b && target.ni>start) site.ranges.push([start,target.ni]);
        if(name==='mat' && typeof args[1]==='string') site.colors.add(args[1]);
        if(['RX','RY','RZ'].includes(name) && args[0]!==0) site.nonzero++;
        args.forEach((x,i)=>{
          if(!Number.isFinite(x)) return;
          const [lo,hi]=site.bounds[i]??[x,x];
          site.bounds[i]=[Math.min(lo,x),Math.max(hi,x)];
        });
        return result;
      };
    }
  });
  return ()=>{
    const records=Array.from(sites.values(),s=>({...s,colors:[...s.colors]}));
    sites=new Map();
    return records;
  };
}
