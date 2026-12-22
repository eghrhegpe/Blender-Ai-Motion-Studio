import bpy, bmesh, math, sys, os
from mathutils import Vector
args=sys.argv[sys.argv.index('--')+1:]
blend,outdir,plan=args[0],args[1],args[2]
os.makedirs(outdir,exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=blend)
sc=bpy.context.scene
sc.render.engine='BLENDER_WORKBENCH'
sh=sc.display.shading
sh.light='MATCAP'; sh.studio_light='basic_bright.exr'
sh.color_type='OBJECT'; sh.show_shadows=True; sh.show_cavity=True; sh.cavity_type='BOTH'
sh.curvature_ridge_factor=1.0; sh.curvature_valley_factor=1.0
sh.show_object_outline=True; sh.object_outline_color=(0.02,0.02,0.025)
sc.display.render_aa='16'
sc.render.resolution_x=900; sc.render.resolution_y=720; sc.render.resolution_percentage=100
sc.render.film_transparent=False
world=bpy.data.worlds.new('W'); sc.world=world; world.color=(0.045,0.052,0.062)
colsA={'衣身':(0.72,0.64,0.50,1),'袖子':(0.13,0.21,0.34,1),'领口':(0.58,0.18,0.15,1),'口袋':(0.58,0.18,0.15,1)}
colsB={'衣身':(0.72,0.68,0.58,1)}
cols=colsA if plan=='A' else colsB
for ob in [o for o in bpy.data.objects if o.type=='MESH']:
    c=cols.get(ob.name,(0.72,0.68,0.58,1))
    ob.color=c
    mat=bpy.data.materials.new('E_'+ob.name); mat.diffuse_color=c; ob.data.materials.clear(); ob.data.materials.append(mat)
cam_data=bpy.data.cameras.new('Cam'); cam=bpy.data.objects.new('Cam',cam_data); sc.collection.objects.link(cam); sc.camera=cam
def setup_cam(loc,target,ortho=None,lens=50,clip=.01):
    cam_data.type='ORTHO' if ortho else 'PERSP'
    if ortho: cam_data.ortho_scale=ortho
    cam_data.lens=lens; cam_data.clip_start=clip; cam_data.clip_end=20
    cam.location=Vector(loc)
    d=Vector(target)-Vector(loc)
    cam.rotation_euler=d.to_track_quat('-Z','Y').to_euler()
def render(name):
    sc.render.filepath=os.path.join(outdir,name+'.png')
    bpy.ops.render.render(write_still=True)
def set_mods(disable_types=()):
    for ob in [o for o in bpy.data.objects if o.type=='MESH']:
        for m in ob.modifiers:
            m.show_viewport = (m.type not in disable_types)
    bpy.context.view_layer.update()
# 1 front / 2 back / 3 threequarter / 4 armpit closeup
setup_cam((0,-3,0.34),(0,0,0.34),ortho=1.02); render('front')
setup_cam((0,3,0.34),(0,0,0.34),ortho=1.02); render('back')
setup_cam((3,0,0.34),(0,0,0.34),ortho=1.02); render('side')
setup_cam((1.6,-2.4,1.35),(0,0,0.34),ortho=1.05); render('hero')
# armpit: from front-below-right looking up to right armhole
setup_cam((0.72,-1.1,0.12),(0.255,0.0,0.47),ortho=0.46); render('armpit')
# 5 interior: perspective camera inside torso looking toward right sleeve junction (armhole interior)
setup_cam((0.0,0.0,0.14),(0.0,0.0,0.70),lens=14,clip=0.003); render('interior')
# interior from below looking up toward neck/shoulder inside (alternative?) keep one
# 6 wireframe control cage: keep Mirror only, drop Subdiv/Solidify/Bevel
set_mods(disable_types=('SUBSURF','SOLIDIFY','BEVEL'))
# duplicate evaluated meshes to wireframe display
wire_objs=[]
dg=bpy.context.evaluated_depsgraph_get()
for ob in [o for o in bpy.data.objects if o.type=='MESH']:
    ev=ob.evaluated_get(dg); me=bpy.data.meshes.new_from_object(ev, depsgraph=dg)
    new=bpy.data.objects.new('WIRE_'+ob.name,me); sc.collection.objects.link(new)
    new.matrix_world=ob.matrix_world.copy()
    new.color=(0.55,0.86,1.0,1) if plan=='B' else tuple([min(1,c*1.5+.15) for c in ob.color[:3]])+(1,)
    mat=bpy.data.materials.new('WireMat_'+ob.name); mat.diffuse_color=new.color; me.materials.clear(); me.materials.append(mat)
    m=ob.modifiers.new('WF','WIREFRAME'); m.thickness=0.0038 if plan=='B' else 0.0032; m.use_replace=True; m.use_even_offset=False
    # instead of modifier on original, use separate wireframe object copy
    ob.modifiers.remove(m)
    wm=new.modifiers.new('WF','WIREFRAME'); wm.thickness=0.0038 if plan=='B' else 0.0032; wm.use_replace=True; wm.use_even_offset=False
    wire_objs.append(new)
    ob.hide_render=True
sh.type='SOLID' if False else sh.type
sh.light='FLAT'; sh.show_cavity=False; sh.show_shadows=False; sh.show_object_outline=False
setup_cam((0,-3,0.38),(0,0,0.34),ortho=1.05); render('wire_cage')
# restore not needed
print('RENDER_OK',outdir)
