import pathlib, sys, time, json
import bpy
from mathutils import Vector
args=sys.argv[sys.argv.index('--')+1:];root=pathlib.Path(args.pop(0));root.mkdir(parents=True,exist_ok=False);outs=root/'views';outs.mkdir()
views={'isometric':((.8,-1.1,1.55),(0,0,.80)), 'rear':((0,1.2,1.04),(0,0,.80)), 'underside':((.45,-.7,.1),(0,0,.79))}
trows={}
for item in args:
    path=pathlib.Path(item);start=time.perf_counter();bpy.ops.wm.open_mainfile(filepath=str(path))
    sc=bpy.context.scene;sc.render.engine='BLENDER_WORKBENCH'
    sc.render.resolution_x=400;sc.render.resolution_y=300;sc.render.resolution_percentage=100;sc.render.image_settings.file_format='PNG';sc.render.film_transparent=False
    sh=sc.display.shading;sh.light='STUDIO';sh.color_type='OBJECT';sh.show_shadows=True;sh.show_cavity=True;sh.cavity_type='BOTH';sh.show_object_outline=True
    sh.background_type='WORLD';sc.world=bpy.data.worlds.new('ABC_Observe_World');sc.world.color=(.05,.06,.07)
    sc.display.render_aa='8'
    # Consistent neutral shading; preserve relative geometric differences.
    for ob in sc.objects:
        if ob.type=='MESH':ob.color=(.72,.76,.8,1)
    cd=bpy.data.cameras.new('ABC_OBSERVE_CAMERA');camera=bpy.data.objects.new('ABC_OBSERVE_CAMERA',cd);sc.collection.objects.link(camera);sc.camera=camera;cd.type='ORTHO';cd.ortho_scale=.78
    parts={}
    for name,(loc,target) in views.items():
        camera.location=loc;camera.rotation_euler=(Vector(target)-camera.location).to_track_quat('-Z','Y').to_euler()
        sc.render.filepath=str(outs/(path.stem+'-'+name+'.png'))
        start1=time.perf_counter();bpy.ops.render.render(write_still=True);parts[name]=time.perf_counter()-start1
    trows[path.stem]={'duration':time.perf_counter()-start,'renders':parts};print('ABC_VIEWS',path.stem,trows[path.stem],flush=True)
(root/'views-times.json').write_text(json.dumps(trows,indent=2))
