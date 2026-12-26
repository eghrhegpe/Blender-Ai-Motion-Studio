from pathlib import Path
import sys, math, json, subprocess, time, traceback
from native_studio import Studio, dump, unpack, mesh_info
HERE=Path(__file__).parent.resolve()
RUNTIME=Path('/tmp/opus-shared/runtime/opt/arachne/resources')
P=[(0,0,0),(0,30,0),(10,60,4),(28,88,10),(50,108,22),(74,120,38),(94,127,58)]
def dot(x,y): return sum(a*b for a,b in zip(x,y))
def add(x,y): return tuple(a+b for a,b in zip(x,y))
def mul(a,x): return tuple(a*b for b in x)
def sub(x,y): return add(x,mul(-1,y))
def cross(x,y):return (x[1]*y[2]-x[2]*y[1],x[2]*y[0]-x[0]*y[2],x[0]*y[1]-x[1]*y[0])
def unit(x):return mul(1/math.sqrt(dot(x,x)),x)
def frames():
    result=[];x=None
    for i,p in enumerate(P):
        t=unit(sub(P[min(i+1,len(P)-1)],P[max(0,i-1)]))
        x=unit(cross((1,0,0),t)) if x is None else unit(sub(x,mul(dot(t,x),t)))
        z=cross(x,t)
        result.append(dict(center=p,tangent=t,minor=x,major=z,r=12-i))
    return result
def point(f,k):
    # Native loft polygons use u x v = tangent. Negate phase along its
    # logical k while maintaining the requested set of 16 samples.
    a=-2*math.pi*k/16
    return mul(.001,add(f['center'],add(mul(.8*f['r']*math.cos(a),f['minor']),mul(1.25*f['r']*math.sin(a),f['major']))))
def main():
    start=time.monotonic()
    st=Studio(HERE/'run',RUNTIME)
    try:
        F=frames()
        dump(st.out/'section-frames.json',F)
        st.op('放样出七个有端盖的椭圆截面',dict(type='loft',sections=[[p[0],-p[2],p[1],.8*(12-i),1.25*(12-i)] for i,p in enumerate(P)],segments=16,count=1,position=[0,0,0],twist=0,cap=True))
        d,_=unpack(st.current);n=next(i for i,row in enumerate(d['nodes']) if 'mesh'in row)
        native=json.loads(subprocess.check_output([str(st.node),str(HERE/'rows-with-ids.mjs'),str(st.c),str(st.cp/'001.glb'),str(n)],env=st.env,text=True))
        # Export renumbers logical IDs to each group's first render row.
        # Native loft emits 4 rows for each lateral quad before cap rows.
        logical={}
        for i in range(6):
            for j in range(16):
                for c,(station,k) in enumerate(((i,j),(i,(j+1)%16),(i+1,(j+1)%16),(i+1,j))):
                    logical[4*(16*i+j)+c]=(station,k)
        assert len(native)==112 and {logical[p['row']] for p in native}=={(i,j) for i in range(7) for j in range(16)}
        for p in native:
            p['station'],p['sample']=logical[p['row']]
        dump(st.out/'native-logical-map.json',native)
        st.op('用逐环投影标架定位原有顶点',dict(type='vertexPatch',node=n,primitive=0,moves=[[p['row'],point(F[p['station']],p['sample'])] for p in native]))
        st.op('对侧壁重建平滑法线',dict(type='weightedNormals',node=n,primitive=0))
        # Leave the caps flat while keeping the side normals continuous.
        pts,faces,_,_=mesh_info(st.current,n)
        for i,sign in [(0,-1),(6,1)]:
            t=F[i]['tangent'];center=F[i]['center']
            cap=[j for j,face in enumerate(faces) if all(abs(dot(sub(mul(1000,pts[v]),center),t))<1e-4 for v in face)]
            assert len(cap)==14
            st.op('校正端盖平面法线',dict(type='setNormals',node=n,primitive=0,triangles=cap,axis=mul(sign,t)))
        st.mat('弧形把手',n,'Satin copper','#bd764a')
        st.parts['handle']=n
        st.finish()
    except Exception:
        (st.out/'exception.log').write_text(traceback.format_exc());raise
    finally:
        (st.out/'elapsed-seconds.txt').write_text(f'{time.monotonic()-start:.3f}\n')
        st.stop()
if __name__=='__main__':main()
