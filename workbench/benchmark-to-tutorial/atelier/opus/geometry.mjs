// Compare triangles within each local mesh. No tolerance, no cross-object
// comparisons: dynamic meshes often share a shape but have different poses.
export function auditor() {
  const seen = new Map();
  return (positions, index, start, end, stage) => {
    const result={checked:0,degenerate:0,repeated:0,opposite:0,samples:[]};
    function point(i) {
      const j=3*(index ? index[i] : i);
      const v=[positions[j],positions[j+1],positions[j+2]];
      if (!v.every(Number.isFinite)) throw Error('Invalid vertex at '+i);
      return v;
    }
    if(start%3 || end%3) throw Error('Incomplete triangle');
    for(let i=start;i<end;i+=3){
      const vertices=[point(i),point(i+1),point(i+2)];
      const [a,b,c]=vertices;
      const [x,y,z]=b.map((v,k)=>v-a[k]);
      const [u,v,w]=c.map((q,k)=>q-a[k]);
      result.checked++;
      const flat=y*w===z*v && z*u===x*w && x*v===y*u;
      const names=vertices.map(p=>p.join(','));
      const key=[...names].sort().join('|');
      const winding=(names[0]<names[1]) ^ (names[1]<names[2]) ^ (names[2]<names[0]);
      const first=seen.get(key);
      const face={stage,triangle:i/3,winding};
      if(flat) result.degenerate++;
      else if(first) {
        result.repeated++;
        if(first.winding!==winding) result.opposite++;
      }
      else {seen.set(key,face);continue;}
      if(result.samples.filter(s=>s.kind===(flat?'degenerate':'repeated')).length<3)
        result.samples.push({...face,vertices,kind:flat?'degenerate':'repeated',first:flat?null:first});
    }
    return result;
  };
}
