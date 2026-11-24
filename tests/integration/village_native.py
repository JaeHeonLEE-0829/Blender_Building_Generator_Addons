"""Native modal village journey on a private copy of the frozen 0.8.3 fixture."""
from pathlib import Path
import sys,json,time,traceback,os,math
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from mathutils import Vector
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city,roots
from building_creator.operators.village import _active,_drafts
building_creator.register()
OUT=Path(sys.argv[sys.argv.index('--')+1]);OUT.mkdir(parents=True,exist_ok=True)
NAME=next(s.name for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=bpy.data.scenes[NAME]
checks=[];measurements={}
def check(text,condition=True):
    if not condition:raise AssertionError(text)
    checks.append(text);print('VILLAGE_CHECK',text,flush=True)
def scene():return bpy.data.scenes[NAME]
def state():return (scene().get('bc_environment_document'),scene().get('bc_city_document'),scene().get('bc_environment_plan'))
def ids():return {k:{v.as_pointer() for v in getattr(bpy.data,k)} for k in ('objects','meshes','materials','images','node_groups','scenes','collections','worlds','texts')}
def start(**kw):
    result=bpy.ops.building_creator.village(**kw)
    check('operator starts '+kw['action'],result=={'RUNNING_MODAL'})
def journey():
    bpy.context.preferences.edit.use_global_undo=True
    bpy.ops.ed.undo_push(message='Village fixture baseline')
    initial=state();start(action='GROUP',name='마을 A')
    while _active:yield
    env=load_environment(scene());city=load_city(scene());vid=next(iter(env.data['villages']))
    check('group upgrades only on explicit action',env.data['version']=='1.1.0' and city.data['version']=='1.2.0')
    check('three original buildings retained',len(roots(scene()))==3)
    grouped=state();check('group made editable authority',grouped!=initial)
    source_meshes={o['bc_environment_component']:o.data.as_pointer() for o in scene().objects if o.get('bc_environment_component')}
    start_time=time.perf_counter();start(action='MOVE',village_id=vid,position=(20,0,3),yaw=.16)
    while _active:yield
    measurements['move_complete']=time.perf_counter()-start_time
    moved=state();check('village rigid move committed',moved!=grouped)
    check('all environment meshes retained',{o['bc_environment_component']:o.data.as_pointer() for o in scene().objects if o.get('bc_environment_component')}==source_meshes)
    start_time=time.perf_counter();bpy.ops.ed.undo();yield
    measurements['undo_return']=time.perf_counter()-start_time
    check('native Undo restores all village documents',state()==grouped)
    bpy.ops.ed.redo();yield
    check('native Redo restores all village documents',state()==moved)
    file=OUT/'village-a.bcvillage.json'
    check('editable bundle saved',bpy.ops.building_creator.village(action='SAVE',village_id=vid,filepath=str(file),name='마을 A')=={'FINISHED'})
    before=state();before_ids=ids();scene().cursor.location=(180,0,0)
    start_time=time.perf_counter();start(action='IMPORT',filepath=str(file))
    while _active:yield
    measurements['preview_complete']=time.perf_counter()-start_time
    check('preview changes no document or datablock',before==state() and before_ids==ids())
    check('preview exists',scene().as_pointer() in _drafts)
    check('preview cancellation succeeds',bpy.ops.building_creator.village(action='CANCEL')=={'FINISHED'})
    check('cancel leaves original intact',before==state() and before_ids==ids())
    start(action='IMPORT',filepath=str(file))
    while _active:yield
    start_time=time.perf_counter();start(action='APPLY')
    while _active:yield
    measurements['import_complete']=time.perf_counter()-start_time
    env=load_environment(scene());city=load_city(scene())
    check('second village merged, first retained',len(env.data['villages'])==2 and len(city.data['placements'])==6)
    owners={v:{p['design_id'] for p in city.data['placements'].values() if p['owner_id']==v} for v in env.data['villages']}
    check('village designs independent',set.intersection(*owners.values())==set())
    check('all six buildings realized',len(roots(scene()))==6)
    pid=next(p for p,v in city.data['placements'].items() if v['owner_id']==vid)
    world=city.world_placements(env.data['frames'])[pid]
    before_others={p:v for p,v in city.data['placements'].items() if p!=pid}
    from building_creator.operators.city import _changing,_change_results
    check('one building move starts',bpy.ops.building_creator.city_change(action='MOVE',placement_id=pid,
        position=(world['position'][0]+.2,world['position'][1],world['position'][2]),yaw=world['yaw'])=={'RUNNING_MODAL'})
    while _changing:yield
    check('one building move commits',_change_results[scene().as_pointer()][0]=='SUCCESS')
    after=load_city(scene())
    check('other village and placements preserved',all(after.data['placements'][p]==v for p,v in before_others.items()))
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'village-m-foundation.blend'))
    env=load_environment(scene());city=load_city(scene())
    (OUT/'authority.json').write_text(json.dumps({'environment':env.hash,'city':city.hash}),encoding='utf8')
    camera_data=bpy.data.cameras.new('M test camera');camera=bpy.data.objects.new('M test camera',camera_data);scene().collection.objects.link(camera)
    target=Vector((100,0,0));camera.location=target+Vector((140,-240,170));camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler()
    camera_data.type='ORTHO';camera_data.ortho_scale=320;scene().camera=camera
    scene().render.engine='BLENDER_EEVEE';scene().render.resolution_x=1280;scene().render.resolution_y=720;scene().render.resolution_percentage=100
    scene().render.image_settings.file_format='PNG';scene().render.filepath=str(OUT/'village-a-b.png')
    bpy.ops.render.render(write_still=True,scene=NAME)
    check('actual six-building render produced',(OUT/'village-a-b.png').is_file())
    (OUT/'result.json').write_text(json.dumps({'passed':True,'checks':checks,'measurements':measurements,'scale':'6 buildings, 2 villages; foundation only, no facilities/water'},indent=2),encoding='utf8')
steps=journey();deadline=time.monotonic()+240
def tick():
    try:
        if time.monotonic()>deadline:raise TimeoutError('Village native test timed out')
        next(steps);return .08
    except StopIteration:os._exit(0)
    except Exception:
        (OUT/'error.txt').write_text(traceback.format_exc(),encoding='utf8');print(traceback.format_exc(),flush=True);os._exit(1)
bpy.app.timers.register(tick,first_interval=1)
