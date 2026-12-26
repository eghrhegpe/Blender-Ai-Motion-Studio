"""Check actual exported GLB vertices in local coordinates, independent of Arachne's declared metadata."""
import pathlib, json, struct, zipfile, hashlib, numpy as np, math, sys
root=pathlib.Path(sys.argv[1]); inputs=json.loads((root/'design.json').read_text())
def read(path):
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        b=z.read('registration/model.glb')
    n,t=struct.unpack_from('<II',b,12); g=json.loads(b[20:20+n]); raw=b[28+n:]
    def acc(i):
        a=g['accessors'][i]; v=g['bufferViews'][a['bufferView']]; dtype={5126:'<f4',5125:'<u4',5123:'<u2'}[a['componentType']]
        dim={'SCALAR':1,'VEC3':3,'VEC2':2}[a['type']]; z=np.frombuffer(raw,dtype=dtype,count=a['count']*dim,offset=v.get('byteOffset',0)+a.get('byteOffset',0))
        assert v.get('byteStride',np.dtype(dtype).itemsize*dim)==np.dtype(dtype).itemsize*dim
        return z.reshape(-1,dim)
    rows=[]
    for node,src in zip(g['nodes'],inputs):
        p=g['meshes'][node['mesh']]['primitives'][0]; v=acc(p['attributes']['POSITION']).astype('f8')*np.array(node['scale']); f=acc(p['indices']).reshape(-1,3)
        R,w,t=src['R'],src['w'],src['t']; rr=np.linalg.norm(v[:,[0,2]],axis=1)
        err=max(abs(rr.min()-(R-t/2)),abs(rr.max()-(R+t/2)),abs(np.ptp(v[:,1])-w))
        assert err<1e-7 and node['translation']==[0,0,0] and f.max()<len(v)
        tri=v[f]; area=np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)/2; assert area.min()>1e-12
        a,b,c=np.radians(src['rotation']); ca,sa=np.cos(a),np.sin(a); cb,sb=np.cos(b),np.sin(b); cc,sc=np.cos(c),np.sin(c)
        expect=np.array([[cc,-sc,0],[sc,cc,0],[0,0,1]])@np.array([[cb,0,sb],[0,1,0],[-sb,0,cb]])@np.array([[1,0,0],[0,ca,-sa],[0,sa,ca]])
        x,y,z,wq=node['rotation']; actual=np.array([[1-2*(y*y+z*z),2*(x*y-z*wq),2*(x*z+y*wq)],[2*(x*y+z*wq),1-2*(x*x+z*z),2*(y*z-x*wq)],[2*(x*z-y*wq),2*(y*z+x*wq),1-2*(x*x+y*y)]])
        rotation_error=float(np.max(np.abs(actual-expect))); assert rotation_error<1e-12
        # Actual polygonal inner wall minimum is not vertex radius; check triangle distance below.
        # derive minimum origin-to-triangle distance independently (closest point on plane / edges / vertex).
        mins=[]
        for a,b,c in tri:
            u=b-a; vv=c-a; nn=np.cross(u,vv); q=nn*(nn@a)/(nn@nn); x=np.linalg.lstsq(np.stack([u,vv],axis=1),q-a,rcond=None)[0]
            if x.min()>=-1e-10 and x.sum()<=1+1e-10: d=np.linalg.norm(q)
            else:
                d=min(np.linalg.norm(m+np.clip(-(m@(n-m))/((n-m)@(n-m)),0,1)*(n-m)) for m,n in [(a,b),(b,c),(c,a)])
            mins.append(d)
        maxr=float(np.linalg.norm(v,axis=1).max()); minr=float(min(mins))
        rows.append(dict(name=node['name'],triangles=len(f),radial_vertex_mm=[rr.min()*1000,rr.max()*1000],axial_mm=float(np.ptp(v[:,1])*1000),max_parameter_error_mm=err*1000,rotation_matrix_max_error=rotation_error,material=g['materials'][p['material']],min_spherical_radius_mm=minr*1000,max_spherical_radius_mm=maxr*1000,sha256_position=hashlib.sha256(acc(p['attributes']['POSITION']).tobytes()).hexdigest(),sha256_indices=hashlib.sha256(f.tobytes()).hexdigest()))
    return rows,hashlib.sha256(path.read_bytes()).hexdigest()
states=[read(root/f'after-{i}.arcd') for i in range(1,4)]
assert [len(s[0]) for s in states]==[1,2,3]
assert all(s[0]==states[-1][0][:len(s[0])] for s in states)
rows=states[-1][0]
gap=[rows[i]['min_spherical_radius_mm']-rows[i+1]['max_spherical_radius_mm'] for i in range(2)]
assert min(gap)>0
report=dict(scope='Independent Arachne CLI parameter study, not Opus reconstruction nor GUI/ARCD transaction-history proof',state_archive_sha256=[s[1] for s in states],parts=rows,conservative_radial_clearance_mm=gap)
(root/'verify.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2))
