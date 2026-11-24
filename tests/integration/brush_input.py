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
OUT=ROOT/'.local/environment-v1/placement-input';OUT.mkdir(parents=True,exist_ok=True)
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
    from building_creator.operators.environment_brush import _brushes
    from building_creator.operators.environment import _active
    from building_creator.blender.adapters.environment import load_environment
    before=state();original=load_environment(scene)
    protected=(original.data['sites'],original.data['roads'])
    bpy.context.preferences.edit.use_global_undo=True;bpy.ops.ed.undo_push(message='Brush baseline')
    scene.bc_environment.radius=10;scene.bc_environment.amount=.7
    with bpy.context.temp_override(area=area,region=region):
        check('height brush opens',bpy.ops.building_creator.environment_brush('INVOKE_DEFAULT')=={'RUNNING_MODAL'})
    yield
    points=[view3d_utils.location_3d_to_region_2d(region,rv,Vector((x,26,2))) for x in (-6,0,6)]
    event('MOUSEMOVE','NOTHING',points[0]);event('LEFTMOUSE');yield
    event('MOUSEMOVE','NOTHING',points[1]);yield
    check('gesture does not mutate scene before release',state()==before)
    key('ESC');event('LEFTMOUSE','RELEASE');yield
    check('Esc cancels current stroke and keeps tool',state()==before and bool(_brushes))
    event('MOUSEMOVE','NOTHING',points[0]);event('LEFTMOUSE');yield
    for point in points[1:]:event('MOUSEMOVE','NOTHING',point);yield
    event('LEFTMOUSE','RELEASE');yield
    while _active or any(b.pending for b in _brushes):yield
    after=state();document=load_environment(scene)
    check('one stroke publishes height edits',after!=before and len(document.data['strokes'])>len(original.data['strokes']))
    check('protected plot and road heights remain exact',(document.data['sites'],document.data['roads'])==protected)
    bpy.ops.screen.screenshot(filepath=str(OUT/'stroke.png'))
    key('Z',ctrl=True);yield
    check('one native Undo restores entire multi-point stroke',state()==before and not _brushes)
    key('Z',ctrl=True,shift=True);yield
    check('one native Redo restores stroke',state()==after)
    check('no preview objects remain',not any(o.get('bc_city_preview') for o in bpy.data.objects))
steps=journey();deadline=time.monotonic()+120
def tick():
    try:
        if time.monotonic()>deadline:raise TimeoutError('Native brush test did not finish')
        next(steps);return .15
    except StopIteration:
        (OUT/'result.json').write_text(json.dumps({'passed':True,'checks':checks},indent=2));os._exit(0)
    except Exception:
        error=traceback.format_exc();print(error,flush=True)
        (OUT/'result.json').write_text(json.dumps({'passed':False,'checks':checks,'error':error},indent=2));os._exit(1)
bpy.app.timers.register(tick,first_interval=1)
