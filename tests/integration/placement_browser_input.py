"""Native events across the browser/placement input boundary in a private window."""
from pathlib import Path
import sys,json,os,time,traceback,tempfile
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from mathutils import Vector,Quaternion
from bpy_extras import view3d_utils
from building_creator.blender.adapters.city import load_city,root_for
from building_creator.blender import thumbnail_jobs
from building_creator.blender.persistence import presets
from building_creator.operators import city as operations
from building_creator.ui import preset_browser as browser
OUT=ROOT/(sys.argv[sys.argv.index('--output')+1] if '--output' in sys.argv else '.local/environment-v1/placement-input');OUT.mkdir(parents=True,exist_ok=True)
private=Path(tempfile.mkdtemp(dir=str(OUT)))/'presets';private.mkdir()
presets.directory=lambda:private
# Thumbnails have their own real-image input regression. Do not launch render
# workers during a timing/keyboard ownership test.
thumbnail_jobs.design=lambda *a,**k:None
building_creator.register();scene=bpy.data.scenes['BC Environment Hillside Acceptance'];bpy.context.window.scene=scene
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');region=next(r for r in area.regions if r.type=='WINDOW')
rv=area.spaces.active.region_3d;rv.view_rotation=Quaternion((1,0,0,0));rv.view_perspective='ORTHO';rv.view_distance=95;rv.view_location=(0,5,0)
checks=[];pointer=(region.width*.5,region.height*.7)
def check(name,value):
    assert value,name
    checks.append(name);print('INPUT_CHECK',name,flush=True)
def event(kind,value='PRESS',point=None,**kw):
    global pointer
    if point is not None:pointer=point
    bpy.context.window.event_simulate(type=kind,value=value,x=int(region.x+pointer[0]),y=int(region.y+pointer[1]),**kw)
def key(kind,**kw):event(kind,**kw);event(kind,'RELEASE',**kw)
def click(point):event('MOUSEMOVE','NOTHING',point);event('LEFTMOUSE');event('LEFTMOUSE','RELEASE')
def center(rect):return rect[0]+rect[2]/2,rect[1]+rect[3]/2
def state():
    s=bpy.context.scene
    return s.get('bc_city_document'),s.get('bc_environment_document'),s.get('bc_environment_plan')
def invoke_move(pid):
    operations.select_root(bpy.context,pid)
    with bpy.context.temp_override(area=area,region=region):
        return bpy.ops.building_creator.city_place('INVOKE_DEFAULT',mode='MOVE')
def journey():
    pid=next(iter(load_city(scene).data['placements']));original=state()
    bpy.context.preferences.edit.use_global_undo=True;bpy.ops.ed.undo_push(message='Input baseline')
    check('placement tool opens',invoke_move(pid)=={'RUNNING_MODAL'});yield
    with bpy.context.temp_override(area=area,region=region):
        bpy.ops.building_creator.preset_browser(mode='CITY');host=browser._views[browser.view_key(bpy.context)]
    yield
    store=host.library.store
    group=store.change('CREATE',name='Input owner');store.change('RENAME',group_id=group,name='Input owner changed')
    host.library.generation+=1;yield
    rect=next(rect for gid,rect,_ in host.layout['folders'] if gid==group)
    click(center(rect));click(center(rect));yield
    check('two panes open during placement',host.inside is not None)
    point=center(host.inside.layout['grid']);event('MOUSEMOVE','NOTHING',point);key('Z',ctrl=True);yield
    check('inside pane Undo edits folder only',store.group(group)['name']=='Input owner' and bool(operations._placing) and state()==original)
    key('ESC');yield
    check('browser Esc preserves browser and active placement',bool(browser._views) and bool(operations._placing))
    search=center(next(rect for key,_label,rect in host.inside.layout['buttons'] if key=='search'))
    click(search);yield
    check('search dialog owns input',host.popup_active)
    before_groups=json.dumps(store.data,sort_keys=True)
    key('Z',ctrl=True);yield
    check('search Ctrl Z does not undo folders or scene',json.dumps(store.data,sort_keys=True)==before_groups and state()==original and bool(operations._placing))
    key('ESC');yield
    if host.popup_active:key('ESC');yield
    check('search Esc restores original query',not host.popup_active and host.inside.query=='')
    # Exercise the native text editor's own undo stack, not merely key routing
    # while an empty search popup happens to be open.
    click(search);yield
    for char in 'Alpha':
        event(char.upper(),unicode=char);event(char.upper(),'RELEASE');yield
    key('Z',ctrl=True);yield
    key('RET');yield
    if host.popup_active:key('RET');yield
    check('typed search text undo stays in native text editor',host.inside.query=='' and state()==original)
    event('MOUSEMOVE','NOTHING',(region.width*.7,region.height*.8));key('ESC');yield
    check('viewport Esc removes only unconfirmed placement',not operations._placing and state()==original and not any(o.get('bc_city_preview') for o in bpy.data.objects))
    browser.close_all();yield
    p=load_city(scene).data['placements'][pid]
    check('move tool reopens',invoke_move(pid)=={'RUNNING_MODAL'});yield
    target=Vector((p['position'][0]+2,p['position'][1]+2,p['position'][2]))
    point=view3d_utils.location_3d_to_region_2d(region,rv,target)
    event('MOUSEMOVE','NOTHING',point);yield
    click(point);yield
    while operations._changing or operations._placing:yield
    changed=state();check('pointer move commits changed plot and city',changed!=original)
    event('MOUSEMOVE','NOTHING',point);key('Z',ctrl=True);yield
    check('one native Ctrl Z restores placement and plot',state()==original)
    key('Z',ctrl=True,shift=True);yield
    check('one native redo restores move',state()==changed)
    check('no preview objects remain',not any(o.get('bc_city_preview') for o in bpy.data.objects))
    bpy.context.scene.bc_city.follow_terrain=True
    check('follow move tool opens',invoke_move(pid)=={'RUNNING_MODAL'});yield
    from building_creator.blender.adapters.environment import load_environment
    from building_creator.generators.environment import raw_height
    env=load_environment(bpy.context.scene);g=next(iter(env.data['grounds'].values()))
    target=Vector((-29,21,0));point=view3d_utils.location_3d_to_region_2d(region,rv,target)
    event('MOUSEMOVE','NOTHING',point);yield
    tool=next(iter(operations._placing));p=tool._candidate
    check('follow terrain preview shows committed height rule',abs(p['position'][2]-raw_height(g,*p['position'][:2],env.data['strokes']))<1e-6)
    point=view3d_utils.location_3d_to_region_2d(region,rv,Vector((-29,-8,0)))
    event('MOUSEMOVE','NOTHING',point);yield
    check('road collision is visible before commit',not tool._valid and '도로' in tool._environment_issue)
    click(point);yield
    check('click cannot commit a colliding placement',state()==changed and bool(operations._placing))
    key('ESC');yield
    bpy.context.scene.bc_city.follow_terrain=False
    bpy.ops.screen.screenshot(filepath=str(OUT/'final.png'))
steps=journey();deadline=time.monotonic()+120
def tick():
    try:
        if time.monotonic()>deadline:raise TimeoutError('Native input test did not finish')
        next(steps);return .15
    except StopIteration:
        (OUT/'result.json').write_text(json.dumps({'passed':True,'checks':checks},indent=2));os._exit(0)
    except Exception:
        error=traceback.format_exc();print(error,flush=True)
        (OUT/'result.json').write_text(json.dumps({'passed':False,'checks':checks,'error':error},indent=2));os._exit(1)
bpy.app.timers.register(tick,first_interval=1)
