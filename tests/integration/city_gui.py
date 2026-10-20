"""Real-event-loop city workflow; run in a separate Blender with --enable-event-simulate."""
from pathlib import Path
import sys
import json
import time
import traceback
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
from mathutils import Vector
from bpy_extras import view3d_utils
import building_creator
from building_creator.blender import runtime,city_catalog
from building_creator.blender.adapters.city import load_city,roots,source_collection
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.core.city import CityDocument,placement
from building_creator.profiles.authoring import create_blueprint
from building_creator.operators.city_jobs import commit_city
from building_creator.operators.city import select_root
from building_creator.operators import jobs,city
from building_creator.blender.persistence import presets
from building_creator.ui.panels.city import BC_PT_city
from building_creator.ui.panels.building import BC_PT_building

OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve(); OUT.mkdir(parents=True,exist_ok=True)
# Keep UI test presets out of the user's reusable library.
test_library=OUT/'gui-presets'; test_library.mkdir(exist_ok=True)
presets.directory=lambda:test_library
BC_PT_city.bl_category='Tool'; BC_PT_building.bl_category='Tool'
building_creator.register()
bpy.context.preferences.view.show_splash=False
scene=bpy.context.scene; scene.name='City layout demonstration'
for obj in list(scene.objects): bpy.data.objects.remove(obj,do_unlink=True)
designs=[]
for profile,params in (
    ('APARTMENT',{'building.floor_count':3,'material.color':[.53,.62,.66,1],'material.wall_texture':'BRICK'}),
    ('HOUSE',{'building.floor_count':1,'material.color':[.65,.32,.18,1],'material.wall_texture':'WOOD'})):
    with runtime.MutationGuard():
        bp,plan,_=runtime.service(scene).generate(create_blueprint(profile,parameters={
            'facade.bays':2,'vegetation.count':0,'roof.design':'RESIDENTIAL','site.width':8.,
            'site.depth':6.,**params}))
    old=load_city(scene); doc=old or CityDocument()
    p=placement(bp.building_id,(-22,len(designs)*24,0))
    new=doc.edited(lambda d:(d['designs'].update({bp.building_id:{
        'design_id':bp.building_id,'name':profile.title()}}),d['placements'].update({p['placement_id']:p})))
    commit_city(scene,old,new); designs.append(bp.building_id)
    city_catalog.render_thumbnail(bp.building_id)
mesh=bpy.data.meshes.new('Test ground')
mesh.from_pydata([(-65,-45,-.04),(65,-45,-.04),(65,75,-.04),(-65,75,-.04)],[],[(0,1,2,3)])
ground=bpy.data.objects.new('Test ground',mesh); scene.collection.objects.link(ground)
material=bpy.data.materials.new('Ground gray'); material.diffuse_color=(.16,.19,.2,1); mesh.materials.append(material)
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D')
region=next(r for r in area.regions if r.type=='WINDOW')
space=area.spaces.active; space.show_region_ui=True
space.shading.type='SOLID'; space.shading.color_type='MATERIAL'
space.region_3d.view_location=(0,8,1)
space.region_3d.view_distance=93
space.region_3d.view_rotation=Vector((.65,-1.2,1.4)).to_track_quat('Z','Y')
space.region_3d.view_perspective='ORTHO'
scene.bc_city.catalog=designs[0]
scene.bc_city.grid=1; scene.bc_city.align=False
scene.bc_city.ground=ground
bpy.ops.ed.undo_push(message='City GUI baseline')
report={'passed':False,'designs':designs,'checks':[]}
state={'phase':'START','start':time.monotonic(),'at':time.monotonic()}


def phase(value,delay=.45):
    state.update(phase=value,at=time.monotonic(),delay=delay)


def context():
    a=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D')
    r=next(r for r in a.regions if r.type=='WINDOW')
    return a,r


def invoke(idname,**kwargs):
    a,r=context()
    with bpy.context.temp_override(area=a,region=r):
        return getattr(bpy.ops.building_creator,idname)('INVOKE_DEFAULT',**kwargs)


def key(kind,shift=False):
    x,y=state.get('mouse',(800,500))
    bpy.context.window.event_simulate(type=kind,value='PRESS',shift=shift,x=x,y=y)
    bpy.context.window.event_simulate(type=kind,value='RELEASE',shift=shift,x=x,y=y)


def move(point):
    a,r=context()
    xy=view3d_utils.location_3d_to_region_2d(r,a.spaces.active.region_3d,Vector(point))
    if xy is None: raise AssertionError('Test point outside view')
    state['mouse']=(int(r.x+xy.x),int(r.y+xy.y))
    bpy.context.window.event_simulate(type='MOUSEMOVE',value='NOTHING',x=state['mouse'][0],y=state['mouse'][1])


def city_data():
    return load_city(bpy.context.scene).data


def count():
    return len(city_data()['placements'])


def screenshot(name):
    bpy.ops.screen.screenshot(filepath=str(OUT/name))


def check(value):
    report['checks'].append(value); print('GUI PASS',value,flush=True)


def tick():
    try:
        now=time.monotonic()
        if now-state['start']>240: raise AssertionError('City GUI workflow timeout at '+state['phase'])
        if now-state['at']<state.get('delay',.45): return .05
        p=state['phase']; s=bpy.context.scene
        if p=='START':
            invoke('city_place'); move((0,0,0)); phase('FIRST')
        elif p=='FIRST':
            assert len(city._placing)==1
            key('R'); key('LEFTMOUSE'); phase('FIRST_CHECK')
        elif p=='FIRST_CHECK':
            assert count()==3,count()
            state['first_new']=next(pid for pid,v in city_data()['placements'].items() if abs(v['position'][0])<2)
            assert abs(city_data()['placements'][state['first_new']]['yaw'])>.1
            check('continuous click with rotation')
            move((22,0,0)); phase('SECOND')
        elif p=='SECOND':
            key('LEFTMOUSE'); phase('SWITCH')
        elif p=='SWITCH':
            assert count()==4
            s.bc_city.catalog=designs[1]; phase('THIRD_MOVE')
        elif p=='THIRD_MOVE':
            move((0,24,0)); phase('THIRD')
        elif p=='THIRD':
            key('LEFTMOUSE'); phase('OVERLAP')
        elif p=='OVERLAP':
            assert count()==5
            state['third_new']=next(pid for pid,v in city_data()['placements'].items() if abs(v['position'][0])<2 and v['position'][1]>20)
            assert city_data()['placements'][state['third_new']]['design_id']==designs[1]
            check('switch preset without leaving placement')
            move((0,24,0)); phase('BLOCK')
        elif p=='BLOCK':
            screenshot('01-placement-overlap.png')
            key('LEFTMOUSE'); phase('NAVIGATE')
        elif p=='NAVIGATE':
            assert count()==5; check('overlap blocks duplicate click')
            a,r=context(); state['distance']=a.spaces.active.region_3d.view_distance
            key('WHEELUPMOUSE'); phase('NAV_CHECK')
        elif p=='NAV_CHECK':
            a,r=context()
            assert a.spaces.active.region_3d.view_distance!=state['distance']
            check('viewport zoom remains available')
            state['view_rotation']=a.spaces.active.region_3d.view_rotation.copy()
            state['view_location']=a.spaces.active.region_3d.view_location.copy()
            x,y=state['mouse']
            bpy.context.window.event_simulate(type='MIDDLEMOUSE',value='PRESS',x=x,y=y)
            phase('ORBIT_DRAG')
        elif p=='ORBIT_DRAG':
            x,y=state['mouse']
            bpy.context.window.event_simulate(type='MOUSEMOVE',value='NOTHING',x=x+70,y=y+30)
            phase('ORBIT_RELEASE')
        elif p=='ORBIT_RELEASE':
            x,y=state['mouse']
            bpy.context.window.event_simulate(type='MIDDLEMOUSE',value='RELEASE',x=x+70,y=y+30)
            phase('PAN_START')
        elif p=='PAN_START':
            a,r=context()
            assert a.spaces.active.region_3d.view_rotation!=state['view_rotation']
            check('viewport orbit remains available')
            x,y=state['mouse']
            bpy.context.window.event_simulate(type='MIDDLEMOUSE',value='PRESS',shift=True,x=x,y=y)
            phase('PAN_DRAG')
        elif p=='PAN_DRAG':
            x,y=state['mouse']
            bpy.context.window.event_simulate(type='MOUSEMOVE',value='NOTHING',shift=True,x=x-60,y=y+25)
            phase('PAN_RELEASE')
        elif p=='PAN_RELEASE':
            x,y=state['mouse']
            bpy.context.window.event_simulate(type='MIDDLEMOUSE',value='RELEASE',shift=True,x=x-60,y=y+25)
            phase('PAN_CHECK')
        elif p=='PAN_CHECK':
            a,r=context()
            assert a.spaces.active.region_3d.view_location!=state['view_location']
            check('viewport pan remains available')
            a.spaces.active.region_3d.view_location=state['view_location']
            a.spaces.active.region_3d.view_rotation=state['view_rotation']
            key('ESC'); phase('UNDO')
        elif p=='UNDO':
            assert not city._placing
            assert not any(o.get('bc_city_preview') for o in bpy.data.objects)
            a,r=context()
            with bpy.context.temp_override(area=a,region=r): bpy.ops.ed.undo()
            phase('UNDO_CHECK')
        elif p=='UNDO_CHECK':
            assert count()==4,('undo count',count())
            a,r=context()
            with bpy.context.temp_override(area=a,region=r): bpy.ops.ed.redo()
            phase('REDO_CHECK')
        elif p=='REDO_CHECK':
            assert count()==5,('redo count',count())
            check('per-click undo and redo without ghost objects')
            move((22,0,4)); phase('SELECT_CLICK')
        elif p=='SELECT_CLICK':
            key('LEFTMOUSE'); phase('SELECT_CHECK')
        elif p=='SELECT_CHECK':
            assert city.selected(bpy.context) is not None,'Clicking geometry did not select a whole building'
            check('geometry click selects one complete building')
            select_root(bpy.context,state['first_new']); move((0,0,0))
            phase('MOVE_START')
        elif p=='MOVE_START':
            key('G'); phase('MOVE_TARGET')
        elif p=='MOVE_TARGET':
            assert city._placing,'G did not invoke city movement'
            move((20,24,0)); phase('MOVE_CLICK')
        elif p=='MOVE_CLICK':
            key('LEFTMOUSE'); phase('MOVE_CHECK')
        elif p=='MOVE_CHECK':
            pos=city_data()['placements'][state['first_new']]['position']
            assert abs(pos[0]-20)<2 and abs(pos[1]-24)<2,pos
            check('G moves one complete instance')
            key('R'); phase('ROTATE_TARGET')
        elif p=='ROTATE_TARGET':
            move((20,36,0)); phase('ROTATE_CANCEL')
        elif p=='ROTATE_CANCEL':
            key('ESC'); phase('DUPLICATE_START')
        elif p=='DUPLICATE_START':
            assert count()==5 and not city._placing
            check('Esc cancels unconfirmed rotation')
            key('D',shift=True); phase('DUPLICATE_TARGET')
        elif p=='DUPLICATE_TARGET':
            assert city._placing,'Shift D did not invoke city duplication'
            move((22,-18,0)); phase('DUPLICATE_CLICK')
        elif p=='DUPLICATE_CLICK':
            key('LEFTMOUSE'); phase('DELETE_START')
        elif p=='DELETE_START':
            assert count()==6
            check('duplicate creates unique placement sharing design')
            key('X'); phase('DELETE_CHECK')
        elif p=='DELETE_CHECK':
            assert count()==5
            check('delete removes only selected placement')
            a,r=context()
            with bpy.context.temp_override(area=a,region=r): bpy.ops.ed.undo()
            phase('DELETE_UNDO')
        elif p=='DELETE_UNDO':
            assert count()==6
            a,r=context()
            with bpy.context.temp_override(area=a,region=r): bpy.ops.ed.redo()
            phase('DELETE_REDO')
        elif p=='DELETE_REDO':
            assert count()==5
            check('delete undo and redo preserve design links')
            select_root(bpy.context,state['first_new'])
            invoke('city_edit',scope='ALL')
            s.bc_settings.floors=9
            state['pending_bid']=s.bc_settings.building_id
            pid=next(pid for pid,v in city_data()['placements'].items() if v['design_id']==designs[1])
            select_root(bpy.context,pid)
            invoke('city_edit',scope='ALL'); phase('CANCEL_EDIT_DIALOG')
        elif p=='CANCEL_EDIT_DIALOG':
            key('ESC'); phase('CANCEL_EDIT_CHECK')
        elif p=='CANCEL_EDIT_CHECK':
            assert s.bc_settings.building_id==state['pending_bid'] and s.bc_settings.floors==9
            check('cancel design switch preserves unapplied settings')
            s.bc_settings.floors=3
            select_root(bpy.context,state['first_new'])
            invoke('city_edit',scope='ALL')
            state['positions']={pid:(v['position'],v['yaw']) for pid,v in city_data()['placements'].items()}
            state['other_hash']=load_blueprint(designs[1]).hash
            s.bc_settings.floors=4
            bpy.ops.building_creator.generate()
            phase('SHARED_WAIT',.1)
        elif p=='SHARED_WAIT':
            if jobs.generation_running(): return .1
            assert runtime.monitor.recent()[0]['state']=='SUCCESS',runtime.monitor.recent()[0]
            assert load_blueprint(designs[0]).to_dict()['parameters']['building.floor_count']==4
            assert load_blueprint(designs[1]).hash==state['other_hash']
            assert state['positions']=={pid:(v['position'],v['yaw']) for pid,v in city_data()['placements'].items()}
            check('shared design changes only its placements and preserves transforms')
            invoke('city_edit',scope='ONE'); phase('FORK_WAIT',.1)
        elif p=='FORK_WAIT':
            if jobs.generation_running(): return .1
            assert runtime.monitor.recent()[0]['state']=='SUCCESS',runtime.monitor.recent()[0]
            state['fork']=city_data()['placements'][state['first_new']]['design_id']
            assert state['fork']!=designs[0]
            s.bc_settings.floors=2
            bpy.ops.building_creator.generate(); phase('INDIVIDUAL_WAIT',.1)
        elif p=='INDIVIDUAL_WAIT':
            if jobs.generation_running(): return .1
            assert runtime.monitor.recent()[0]['state']=='SUCCESS',runtime.monitor.recent()[0]
            assert load_blueprint(designs[0]).to_dict()['parameters']['building.floor_count']==4
            assert load_blueprint(state['fork']).to_dict()['parameters']['building.floor_count']==2
            assert state['positions']=={pid:(v['position'],v['yaw']) for pid,v in city_data()['placements'].items()}
            check('individual design edit is isolated')
            a,r=context()
            with bpy.context.temp_override(area=a,region=r): bpy.ops.ed.undo()
            phase('DESIGN_UNDO')
        elif p=='DESIGN_UNDO':
            assert load_blueprint(state['fork']).to_dict()['parameters']['building.floor_count']==4
            a,r=context()
            with bpy.context.temp_override(area=a,region=r): bpy.ops.ed.redo()
            phase('DESIGN_REDO')
        elif p=='DESIGN_REDO':
            assert load_blueprint(state['fork']).to_dict()['parameters']['building.floor_count']==2
            check('design update undo and redo restore source and instances')
            from building_creator.application.commands.designs import capture_preset
            path=presets.save(capture_preset(load_blueprint(designs[1]),'Prepared during placement'))
            city_catalog.invalidate(); s.bc_city.catalog='preset:'+path.name
            invoke('city_place'); phase('UNREADY_WAIT',.1)
        elif p=='UNREADY_WAIT':
            if jobs.generation_running(): return .1
            assert runtime.monitor.recent()[0]['state']=='SUCCESS',runtime.monitor.recent()[0]
            move((22,-18,0)); phase('UNREADY_CLICK')
        elif p=='UNREADY_CLICK':
            key('LEFTMOUSE'); phase('UNREADY_CHECK')
        elif p=='UNREADY_CHECK':
            assert count()==6
            key('ESC'); phase('UNREADY_UNDO')
        elif p=='UNREADY_UNDO':
            a,r=context()
            with bpy.context.temp_override(area=a,region=r): bpy.ops.ed.undo()
            phase('UNREADY_UNDO_CHECK')
        elif p=='UNREADY_UNDO_CHECK':
            assert count()==5
            assert not city._placing and not s.bc_city.active
            assert not any(o.get('bc_city_preview') for o in bpy.data.objects)
            check('prepare during placement and undo leave no preview residue')
            select_root(bpy.context,state['first_new'])
            s.bc_city.catalog=state['fork']
            phase('EDITOR_SCREENSHOT',2.)
        elif p=='EDITOR_SCREENSHOT':
            screenshot('02-city-editor.png')
            invoke('city_place'); move((12,-18,0)); phase('SAVE_PREVIEW')
        elif p=='SAVE_PREVIEW':
            assert city._placing and any(o.get('bc_city_preview') for o in bpy.data.objects)
            state['saved']=load_city(s).dumps()
            bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'city-demo.blend'))
            assert not city._placing and not any(o.get('bc_city_preview') for o in bpy.data.objects)
            check('saving during placement removes only the transient preview')
            bpy.ops.wm.open_mainfile(filepath=str(OUT/'city-demo.blend'))
            # Nonpersistent timers are cleared by open_mainfile.
            phase('REOPEN',2.); bpy.app.timers.register(tick,first_interval=.5)
            return None
        elif p=='REOPEN':
            assert load_city(s).dumps()==state['saved']
            assert all(o.instance_collection==source_collection(o['bc_city_design_id']) for o in roots(s))
            assert not any(o.get('bc_city_preview') for o in bpy.data.objects)
            check('save/reopen preserves source links and placement state')
            path=str(city_catalog.thumbnail_path(load_blueprint(state['fork'])))
            icon=city_catalog._icons[path]
            assert icon.icon_size[0]>0 and icon.image_size[0]>0,('Thumbnail pixels unavailable',list(icon.icon_size),list(icon.image_size))
            check('catalog thumbnail pixels survive undo and reopen')
            screenshot('03-city-reopened.png')
            report['passed']=True; report['placements']=count()
            (OUT/'gui-result.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
            bpy.ops.wm.quit_blender(); return None
    except Exception:
        report['error']=traceback.format_exc(); report['phase']=state['phase']
        (OUT/'gui-result.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(report['error'],flush=True)
        try: screenshot('failure.png')
        except Exception: pass
        bpy.ops.wm.quit_blender(); return None
    return .05


bpy.app.timers.register(tick,first_interval=1)
