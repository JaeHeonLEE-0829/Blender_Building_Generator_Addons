"""Real native image selection -> immutable preview -> async creation -> save."""
from pathlib import Path
import sys,os,time,json,traceback,tempfile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from building_creator.blender.persistence import presets
from building_creator.blender import thumbnail_jobs
from building_creator.ui import preset_browser as browser
from building_creator.operators.environment import _previews,_active
from building_creator.blender.adapters.city import load_city
from building_creator.blender.adapters.environment import load_environment
OUT=ROOT/(sys.argv[sys.argv.index('--output')+1] if '--output' in sys.argv else '.local/environment-v1/starter-input');OUT.mkdir(parents=True,exist_ok=True)
private=Path(tempfile.mkdtemp(dir=str(OUT)))/'presets';private.mkdir();presets.directory=lambda:private
thumbnail_jobs.design=lambda *a,**k:None
building_creator.register();bpy.context.preferences.view.show_splash=False
scene=bpy.data.scenes.new('BC starter selection acceptance');bpy.context.window.scene=scene
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');region=next(r for r in area.regions if r.type=='WINDOW')
scene.bc_environment.start='HILLSIDE'
checks=[]
def check(label,value):
    assert value,label
    checks.append(label);print('STARTER_INPUT',label,flush=True)
def click(point):
    x,y=map(int,point)
    for kind,value in [('MOUSEMOVE','NOTHING'),('LEFTMOUSE','PRESS'),('LEFTMOUSE','RELEASE')]:
        bpy.context.window.event_simulate(type=kind,value=value,x=x+region.x,y=y+region.y)
def journey():
    bpy.context.window.event_simulate(type='ESC',value='PRESS',x=500,y=500);yield
    bpy.context.window.event_simulate(type='ESC',value='RELEASE',x=500,y=500);yield
    with bpy.context.temp_override(area=area,region=region):bpy.ops.building_creator.preset_browser(mode='STARTER',starter_slot=0)
    host=next(iter(browser._views.values()))
    for _ in range(8):yield
    check('three bundled cards have actual rendered images',len(host.library.items)==3 and all(v.get('preview') for v in host.library.items.values()))
    original_objects=len(bpy.data.objects)
    for key in ('builtin:seoul_house','builtin:showa_house'):
        identity=next(i for i,v in host.library.items.items() if v['key']==key)
        rect=next(rect for ident,rect,_ in host.layout['all_tiles'] if ident==identity)
        point=rect[0]+rect[2]/2,rect[1]+rect[3]/2
        click(point);yield;click(point);yield
        for _ in range(3):yield
        check('native double click assigns slot '+key,scene.bc_environment.starter_0==key)
    bpy.ops.screen.screenshot(filepath=str(OUT/'starter-browser.png'))
    check('choosing a starter does not create or replace scene objects',len(bpy.data.objects)==original_objects)
    browser.close_all()
    with bpy.context.temp_override(area=area,region=region):
        check('ground check and preview succeeds',bpy.ops.building_creator.environment(action='PREVIEW')=={'FINISHED'})
    preview=_previews[scene.as_pointer()]
    check('preview includes all three protected plots',len(preview['document'].data['sites'])==3 and len(preview['starters'])==3)
    check('preview creates no persistent objects',len(bpy.data.objects)==original_objects)
    scene.bc_environment.seed+=1
    check('stale preview cannot publish changed inputs',bpy.ops.building_creator.environment(action='APPLY')=={'CANCELLED'})
    scene.bc_environment.seed-=1
    check('async creation starts',bpy.ops.building_creator.environment(action='APPLY')=={'RUNNING_MODAL'})
    while _active:yield
    city=load_city(scene);env=load_environment(scene)
    check('selected designs and plots publish together',city is not None and env is not None and len(city.data['placements'])==3 and len(env.data['sites'])==3)
    check('scene preview removed after commit',scene.as_pointer() not in _previews)
    from building_creator.operators.city import _changing,_change_results
    name=scene.name;pid=next(iter(city.data['placements']));original=city.data['placements'][pid]
    bpy.context.preferences.edit.use_global_undo=True;bpy.ops.ed.undo_push(message='Starter created')
    def state():
        current=bpy.data.scenes[name]
        return current.get('bc_city_document'),current.get('bc_environment_document'),current.get('bc_environment_plan')
    initial=state()
    for follow in (False,True):
        current=bpy.data.scenes[name];current.bc_city.follow_terrain=follow
        p=load_city(current).data['placements'][pid]
        check('move starts '+str(follow),bpy.ops.building_creator.city_change(action='MOVE',placement_id=pid,
            position=(p['position'][0]-.5,p['position'][1]+2,99),yaw=.08)=={'RUNNING_MODAL'})
        while _changing:yield
        check('move commits '+str(follow),_change_results[current.as_pointer()][0]=='SUCCESS')
        moved=load_city(current).data['placements'][pid]
        check('height policy '+str(follow),moved['position'][2]!=p['position'][2] if follow else moved['position'][2]==p['position'][2])
    moved_state=state();bpy.ops.ed.undo();yield
    check('Undo restores previous move',state()!=moved_state)
    bpy.ops.ed.redo();yield
    check('Redo restores city and terrain exactly',state()==moved_state)
    current=bpy.data.scenes[name];protected=load_environment(current).data['sites'];roads=load_environment(current).data['roads']
    current.cursor.location=(0,25,0);current.bc_environment.radius=10;current.bc_environment.amount=.6
    bpy.ops.building_creator.environment(action='HEIGHT')
    while _active:yield
    check('terrain edits retain plot and road heights',load_environment(current).data['sites']==protected and load_environment(current).data['roads']==roads)
    brush_state=state();bpy.ops.ed.undo();yield
    check('Undo restores entire terrain stroke',state()==moved_state)
    bpy.ops.ed.redo();yield
    check('Redo restores entire terrain stroke',state()==brush_state)
    current=bpy.data.scenes[name];current.bc_environment.road_width=30
    check('conflicting road cannot move/delete buildings',bpy.ops.building_creator.environment(action='ROAD')=={'CANCELLED'} and state()==brush_state)
    current.bc_environment.road_width=6
    old_world=current.world
    for preset in ('DAY','NIGHT','RESTORE'):
        check('lighting '+preset,bpy.ops.building_creator.scene_look(preset=preset)=={'FINISHED'})
    check('original World restored',current.world==old_world)
    bpy.ops.building_creator.scene_look(preset='DAY')
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'starter-selection.blend'))
    city=load_city(current);env=load_environment(current)
    (OUT/'result.json').write_text(json.dumps({'passed':True,'checks':checks,'environment_hash':env.hash,'city_hash':city.hash},indent=2))
steps=journey();deadline=time.monotonic()+240
def tick():
    try:
        if time.monotonic()>deadline:raise TimeoutError('Starter workflow timed out')
        next(steps);return .12
    except StopIteration:os._exit(0)
    except Exception:
        (OUT/'error.txt').write_text(traceback.format_exc());print(traceback.format_exc(),flush=True);os._exit(1)
bpy.app.timers.register(tick,first_interval=1.)
