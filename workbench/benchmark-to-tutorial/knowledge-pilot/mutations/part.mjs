import * as T from 'three';
export const steps=[
 ['安装薄板与定位帽','在 3 × 3 的面板上建立 18 个三角面。圆形定位帽是独立对象。','组装'],
 ['打开中心透光口','删掉正中两个三角面；顶点仍保留。单层面板的开口，不是有厚度的布尔切孔。','删除面'],
 ['抬起一角','修改原有顶点的深度。三角面数不变，但右上角由平面变为折面。','改写顶点'],
 ['改换折面对角线','四角保持不动，把右上单元的公共边换到另一条对角线。非共面四边形因此换了一条折脊。','改写索引'],
 ['标出上方折边','只改变原顶点的颜色。网格位置、索引和对象矩阵应完全不变。','改写颜色'],
 ['移开定位帽','只移动帽的对象矩阵，没有移动面板顶点。','对象变换'],
 ['移除定位帽','从场景删除定位帽，面板的透光口和折面仍保留。','删除对象']
];
export function initial(){return new T.Scene()}
export function step(s,n){
 const p=s.getObjectByName('panel'), cap=s.getObjectByName('pin');
 if(n===0){let pos=[],col=[],idx=[];
 for(let j=0;j<4;j++)for(let i=0;i<4;i++){pos.push(i-1.5,j-1.5,0);col.push(.14+i*.022,.48+j*.025,.43+i*.027)}
 for(let j=0;j<3;j++)for(let i=0;i<3;i++){let a=j*4+i;idx.push(a,a+1,a+5,a,a+5,a+4)}
 let g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(pos,3));g.setAttribute('color',new T.Float32BufferAttribute(col,3));g.setIndex(idx);
 let panel=new T.Mesh(g,new T.MeshBasicMaterial({vertexColors:true,side:T.DoubleSide}));panel.name='panel';s.add(panel);
 let pin=new T.Mesh(new T.CylinderGeometry(.25,.25,.20,20),new T.MeshBasicMaterial({color:0xf3ae4c}));pin.name='pin';pin.position.set(-1,-1,.16);pin.rotation.x=Math.PI/2;s.add(pin);
 } else if(n===1){let a=Array.from(p.geometry.index.array);a.splice(4*6,6);p.geometry.setIndex(a)}
 else if(n===2){p.geometry.attributes.position.setZ(15,1.05);p.geometry.attributes.position.needsUpdate=true}
 else if(n===3){let a=p.geometry.index.array;a.set([10,11,14,11,15,14],a.length-6);p.geometry.index.needsUpdate=true}
 else if(n===4){let c=p.geometry.attributes.color;for(let i of [10,11,14,15])c.setXYZ(i,.98,.40,.11);c.needsUpdate=true}
 else if(n===5){cap.position.set(1,-1,.16)}
 else if(n===6){s.remove(cap)}
 else throw Error('invalid step');s.updateMatrixWorld(true);return s
}
export function run(n){let s=initial();for(let k=0;k<=n;k++)step(s,k);return s}
