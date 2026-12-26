// Observer added to reviewed original capture.js; no change to source module
// or the original capture/render path. Actual world transforms are read.
const measurements=[];
const ringMeshes=dynamic.slice(0,4), orbMesh=dynamic[4], satelliteMeshes=dynamic.slice(5,10);
if(dynamic.length!==10||ringMeshes.some(m=>m.parent!==ringMeshes[0].parent)
   ||ringMeshes[0].parent.parent!==orbMesh.parent||satelliteMeshes.some(m=>m.parent!==orbMesh.parent))throw Error('unexpected actual globe object identity');
function observeMotion(time,caseName,stage) {
  scene.updateMatrixWorld(true);
  const rings=ringMeshes.map((m,i)=>({
    id:i,vertexCount:m.geometry.attributes.position.count,indexCount:m.geometry.index.count,
    localQuaternion:m.quaternion.toArray(),
    worldQuaternion:m.getWorldQuaternion(new T.Quaternion()).toArray(),
    worldNormal:new T.Vector3(0,1,0).transformDirection(m.matrixWorld).toArray(),
    normalFromWorldQuaternion:new T.Vector3(0,1,0).applyQuaternion(m.getWorldQuaternion(new T.Quaternion())).toArray(),
    worldPosition:m.getWorldPosition(new T.Vector3()).toArray(),
    parentWorldQuaternion:m.parent.getWorldQuaternion(new T.Quaternion()).toArray(),
    matrixWorld:m.matrixWorld.toArray()
  }));
  const satellites=satelliteMeshes.map((m,i)=>({
    id:i,localPosition:m.position.toArray(),worldPosition:m.getWorldPosition(new T.Vector3()).toArray(),
    worldQuaternion:m.getWorldQuaternion(new T.Quaternion()).toArray(),
    vertexCount:m.geometry.attributes.position.count,indexCount:m.geometry.index.count,matrixWorld:m.matrixWorld.toArray()
  }));
  const center=orbMesh.getWorldPosition(new T.Vector3()).toArray();
  measurements.push({time,case:caseName,stage,center,rings,satellites});
}
