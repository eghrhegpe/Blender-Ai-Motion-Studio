from cut import *
import sys
import os
import perf
import theme
import presentation
import expect_contract
import render_plan
import viewer_shell
from web_track import compile_track
from html import escape
import shared_teaching
from geometry_pool import choose_geometry
# Snapshot keys already include the transform step. Bake world coordinates once.
wire=json.loads((out/'wire.json').read_text(encoding='utf8'))
pieces={}
frames=[]
for n,objects in enumerate(snaps[1:]):
 frame=[]
 for k,loc,rot,scale,name in objects:
  frame.append([k,name])
  if k not in pieces:
   verts,edges,tris=wire[k]
   world=(np.array(verts)*scale)@matrix(rot).T+loc
   pieces[k]=[world.round(7).tolist(),edges,tris]
 frames.append(frame)
from focus import guide_steps, plan_camera
ir=compile_track(pieces,frames)
guide_steps(ir["steps"],overlay.topo,pieces,frames)
plan_camera(ir,pieces,frames)
(out/'lesson.ir.json').write_text(json.dumps(ir),encoding='utf8')
# The formal renderer has already validated the complete operation proof.
# Keep source geometry and original timeline unchanged; only projected teaching
# metadata may replace unsupported keys in an explicitly shared release.
proof_path=os.environ.get("MOTION_STUDIO_SHARED_PROOF")
taught=shared_teaching.formal_steps(proof_path,src,S,{"fps":FPS,"introEnd":round(intro*FPS),"outroStart":round(last*FPS),"totalFrames":round(total*FPS)}) if proof_path else S
def teaching_fields(st):
 return {k:st[k] for k in ("evidenceLevel","recordedCommand") if k in st}
# Compact step metadata for share derivatives (engine/share.py); keeps them free of GL/Blender imports.
meta=dict(title=L['title'],number=L.get('number','01'),subtitle=L.get('subtitle',''),closing=L.get('closing',''),
          summary=L.get('summary',''),color=L['color'],fps=FPS,chapters=[r['title'] for r in R],theme=THEME,
          steps=[dict(index=i,chapter=st['chapter'],title=st['title'],op=st['op'],keys=st['keys'],hints=st['hints'],narration=st['narration'],
                      start=ir['steps'][i]['start'],length=ir['steps'][i]['length'],
                      cues=[[c.frame,c.row,c.text] for c in events[i]],**teaching_fields(st)) for i,st in enumerate(taught)])
(out/'lesson.meta.json').write_text(json.dumps(meta,ensure_ascii=False),encoding='utf8')
geometry_data,geometry_binding=choose_geometry(pieces,frames,ir)
web_plan=render_plan.web_layout_plan()
initial_cursor=L.get('cursor',[0,0,0])
start_hint='从空场景和原点游标开始' if not any(initial_cursor) else '从空场景和游标 ('+', '.join(f'{x:g}' for x in initial_cursor)+') 开始'
css_blocks=viewer_shell.shell_css_blocks(THEME)
chapters=[r["title"] for r in R]
step_meta=[{"chapter":st["chapter"],"title":st["title"],"keys":st["keys"],"hints":st["hints"],"narration":st.get("narration",""),**({"material":st["material"]} if st.get("material") else {}),**teaching_fields(st)} for st in taught]
contract=expect_contract.export_contract(R)
runtime=viewer_shell.player_runtime_js(setup_js=geometry_binding,stops_js=json.dumps(stops),total_js=str(total),steps_js=json.dumps(step_meta,ensure_ascii=False,separators=(',',':')),chapters_js=json.dumps(chapters,ensure_ascii=False,separators=(',',':')),expect_js=json.dumps(contract,ensure_ascii=False,separators=(',',':')),materials_js=json.dumps(L.get('materials',[]),ensure_ascii=False,separators=(',',':')))
html=viewer_shell.viewer_document(
 title=L['title'],chapters=R,steps=taught,at=at,lengths=lengths,start_hint=start_hint,
 layout_id=web_plan.id,layout_fp=web_plan.fingerprint[:16],
 head=css_blocks,body_scripts=geometry_data+'<script>\n'+runtime+'\n</script>')
if len(sys.argv)==4 and sys.argv[2]=="--transfer":
 from transfer import render
 test=render(out,Path(sys.argv[3]))
 html=html.replace('<select id="rate"','<button id="transfer">迁移测试</button><select id="rate"')
 html+=f"""<dialog id="exam" style="background:#0c1419;width:96vw;height:94vh;border:1px solid #37515b;border-radius:16px;padding:0">
 <button id="returnCourse" style="position:absolute;right:12px;top:10px">返回课程</button>
 <iframe title="独立选边" style="width:100%;height:100%;border:0" srcdoc="{escape(test)}"></iframe></dialog>
 <script>
 $('transfer').disabled=!gl
 $('transfer').onclick=()=>{{v.pause();$('exam').showModal()}}
 $('returnCourse').onclick=()=>$('exam').close()
 </script>"""
(out/'index.html').write_text(html,encoding='utf8')
hero(1).save(out/'cover.jpg',quality=97)
if os.environ.get('MOTION_STUDIO_VERIFY_SHOTS')=='1':
 for idx,s in enumerate(S):
  perf.inc('page.verify_shot')
  im=shot(at[idx]+lengths[idx]*.72)
  assert im.size==(1440,810)
subprocess.run(['node','--check'],input=html.split('<script>')[1].split('</script>')[0].encode(),check=True)
print(len(S),'steps')
