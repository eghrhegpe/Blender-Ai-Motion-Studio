// From BAMS root, pass the path to Arachne's workbench/console.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

const {planMeshFaces} = await import(pathToFileURL(resolve(process.argv[2], 'public/uv-selection-geometry.mjs')));
const source = `
import bpy, json
for path, prefix, n, scale in [
    ('kitchen/kitchen-first-pass.blend','Sink · 1.2',64,1),
    ('pencil-case/Nagi.blend','Tray',52,.001),
    ('pencil-case/Nagi.blend','Knuckle',48,.001),
    ('randoseru/randoseru-study.blend','Main body ·',24,1),
    ('student-study-corner/student-study-corner.blend','Chair · bentwood',4,1),
]:
    with bpy.data.libraries.load('workbench/'+path) as (src,dst):
        dst.objects=[name for name in src.objects if name==prefix or (prefix!='Knuckle' and name.startswith(prefix))]
    obj,=dst.objects
    mesh=obj.data
    xyz=[list(v.co*scale) for v in mesh.vertices]
    print('DATA '+json.dumps([obj.name,n,xyz,[list(f.vertices) for f in mesh.polygons]]))
`;
const log=execFileSync('blender',['-b','--factory-startup','--python-exit-code','1','--python-expr',source],{encoding:'utf8'});
const rows=log.split('\n').filter(s=>s.startsWith('DATA '));
assert.equal(rows.length,5);
const key=ids=>[...ids].sort((a,b)=>a-b).join(',');
for (const row of rows) {
  const [name,n,xyz,polygons]=JSON.parse(row.slice(5));
  const sides=new Map(polygons.filter(f=>Math.floor(Math.min(...f)/n)!==Math.floor(Math.max(...f)/n)).map(f=>[key(f),f]));
  const bands=xyz.length/n-(name==='Knuckle'?0:1);
  assert.equal(sides.size,bands*n);
  const remaining=new Map(sides);
  for(let a=0;a<bands*n;a+=n){
    // Temporary caps expose two boundary loops to the planner. Discard both caps.
    const ring=start=>xyz.slice(start,start+n).map(([x,y,z],i)=>[start+i,[x,z,-y],[0,0]]);
    const faces=[ring(a).reverse(),ring((a+n)%xyz.length)];
    const picked=faces.flatMap(f=>f.flatMap(([id],i)=>[id,f[(i+1)%n][0]]));
    const plan=planMeshFaces({mode:'bridgeEdges',picked,selected:[],faces,segments:1,bridgeUV:true,nextVertex:xyz.length});
    assert.equal(plan.faces.length,n);
    assert.equal(new Map(plan.uv).size,2*n);
    for(const f of plan.faces){
      const ref=remaining.get(key(f));
      assert.ok(ref, 'unexpected or duplicate face');
      const offset=ref.indexOf(f[0]);
      assert.deepEqual(f,ref.slice(offset).concat(ref.slice(0,offset)));
      remaining.delete(key(f));
    }
  }
  assert.equal(remaining.size,0);
  console.log(name,{bands,matched:sides.size});
}
