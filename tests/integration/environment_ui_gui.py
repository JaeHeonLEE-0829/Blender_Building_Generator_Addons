"""Private native sidebar smoke test. No popover/call_panel invocation."""
from pathlib import Path
import sys,os,time,json,traceback
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
OUT=ROOT/'.local/environment-v1/start-ui';OUT.mkdir(parents=True,exist_ok=True)
building_creator.register()
scene=bpy.data.scenes.new('BC start UI test');bpy.context.window.scene=scene
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D')
area.spaces.active.show_region_ui=True
deadline=time.monotonic()+180
first=True;sequence=0
def tick():
    global first,sequence
    try:
        if first:
            first=False
            region=next(r for r in area.regions if r.type=='UI')
            region.active_panel_category='Building Creator';area.tag_redraw()
            return 1.
        request=OUT/'request.json'
        if request.exists():
            command=json.loads(request.read_text());request.unlink()
            if command['action']=='QUIT':os._exit(0)
            for event in command.get('events',[]):bpy.context.window.event_simulate(**event)
            sequence=command.get('sequence',sequence+1)
            return .5
        bpy.ops.screen.screenshot(filepath=str(OUT/f'ui-{sequence}.png'))
        (OUT/'state.json').write_text(json.dumps({'sequence':sequence,'start':scene.bc_environment.start,
            'regions':[(r.type,r.x,r.y,r.width,r.height) for r in area.regions]},indent=2))
        if time.monotonic()>deadline:os._exit(0)
        return 1.
    except Exception:
        (OUT/'error.txt').write_text(traceback.format_exc());os._exit(1)
bpy.app.timers.register(tick,first_interval=1.)
