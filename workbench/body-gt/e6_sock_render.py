"""E6 sock visual: export static/knee90/combo LBS arrays and render them in Blender (Cycles CPU).

Usage: python3 workbench/body-gt/e6_sock_render.py
Requires workbench/body-gt/out/e6/e6_best_body_v.npy from e6_fullbody_stylized.py.
"""
import sys, json, shutil, subprocess, numpy as np, torch, anny
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[1]/'tools')]
import e6_fullbody_stylized as e6, e5_independent_sock as e5, e3_foot_quality as q, e3_topology_transfer as e3
from probe_anny_reference import anchors, descendants
out=e6.HERE/'out'/'e6'
model=anny.Anny(local_changes="default",facial_actions="all",topology="anny-quads",rig="anny",skinning_method="lbs"); o=model()
V0=o['vertices'][0].detach().cpu().numpy().astype(np.float64); QUADS=model.faces.detach().cpu().numpy().astype(np.int64)
Q=o['bone_poses'][0].detach().cpu().numpy().astype(np.float64); heads=o['rest_bone_heads'][0].detach().cpu().numpy().astype(np.float64)
names=list(model.bone_labels); parent=np.asarray([int(x) for x in model.bone_parents])
Wb=model.dense_vertex_bone_weights.detach().cpu().numpy().astype(np.float64); Wb/=np.maximum(Wb.sum(1,keepdims=True),1e-12)
L_IDX=[i for i,n in enumerate(names) if n.endswith('.L') and any(k in n.lower() for k in ('leg','foot','toe'))]
canon,chains=anchors(names,parent,heads); SIGN_Y=float(canon[1,1]); wl=Wb[:,L_IDX].sum(1); side=float(np.sign(V0[wl>.5,0].mean())); chain=[ch for ch in chains if Q[ch[0],0,3]*side>.01][0]
v=np.load(out/'e6_best_body_v.npy').astype(np.float64); tris_b=e3.fan_tris(QUADS)
tris_b = tris_b[:, ::-1] if __import__('trimesh').Trimesh(v,tris_b,process=False).volume < 0 else tris_b
z_bottom=float(Q[chain[2],2,3])+0.02; z_top=float(Q[chain[1],2,3])+e5.OVER_KNEE_M
sv,sf,_=e6.build_sock_tube_plus(v,tris_b,z_bottom,z_top)
leg_set=set([int(x) for x in L_IDX]+descendants(int(chain[0]),parent)); Ws=e5.transfer_weights(sv,v,Wb,Q,names,parent,leg_set,'surface_interp')
poses={'static':[], 'knee_90':[(chain[1],'x',SIGN_Y*90.0)], 'combo':[(chain[0],'x',SIGN_Y*30.0),(chain[1],'x',SIGN_Y*60.0),(chain[2],'x',SIGN_Y*20.0)]}
d={'v_body0':v,'quads':QUADS,'sock_v0':sv,'sock_quads':sf}
for pn,moves in poses.items():
    T=(q.build_pose(Q,chain,parent,moves)@np.linalg.inv(Q)) if moves else np.eye(4)
    d['b_'+pn]=e6.lbs_dense(v,T,Wb) if moves else v
    d['s_'+pn]=e6.lbs_dense(sv,T,Ws) if moves else sv
    print(pn, np.linalg.norm(d['b_'+pn]-v,axis=1).max()*1000)
np.savez_compressed(out/'e6_sock_render_data.npz', **d); print('saved', len(sv), len(sf))
bl=shutil.which('blender') or '/home/user/blender-5.2.5-linux-x64/blender'
proc=subprocess.run([bl,'-b','--python',str(HERE/'e6_sock_blender.py'),'--',str(out)],stdout=open(out/'e6_sock_blender.log','w'),stderr=subprocess.STDOUT,timeout=180)
print('blender exit',proc.returncode)
