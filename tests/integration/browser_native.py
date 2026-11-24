"""Native event regression adapted from the VFX browser's identical input journey.
Private factory-startup Blender only; source SHA256: d4097f5e2e8013aa14639e6787843a6bcccb89b211aa5f6babf9b20aff735403
-- <output-dir> [--multi] [--verify]
"""
from copy import deepcopy
import hashlib, json, os, sys, tempfile, traceback, shutil
from pathlib import Path
import bpy
REPO=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(REPO/'src'))
import building_creator
from building_creator.blender.persistence import presets
from building_creator.blender import preset_browser_index as indexing
from building_creator.core.preset_groups import ALL
from building_creator.ui import preset_browser as browser
args=sys.argv[sys.argv.index('--')+1:]
out=Path(args[0]).resolve();out.mkdir(parents=True,exist_ok=True)
verify='--verify' in args
previous=json.loads((out/'result.json').read_text(encoding='utf8')) if verify else None
root=Path(previous['library']) if verify else Path(tempfile.mkdtemp(prefix='library_',dir=str(out)))/'presets'
root.mkdir(parents=True,exist_ok=True)
building_creator.register()
presets.directory=lambda:root
if not verify:
    for source in (REPO/'.local/environment-v1/browser-fixtures').iterdir():
        shutil.copy2(source,root/source.name)
hashes=lambda:{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.iterdir() if p.suffix in ('.json','.png')}
original_hashes=hashes()
def scene_snapshot():
    return [(o.name, tuple(tuple(v) for v in o.matrix_world),o.type) for o in bpy.context.scene.objects]
client=indexing.get_library('DESIGN',bpy.context.scene);client.poll()
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D')
region=next(r for r in area.regions if r.type=='WINDOW')
bpy.context.preferences.view.show_splash=False
state=dict(checks=[],stage=0,pointer=(300,100))

def center(rect):return rect[0]+rect[2]/2,rect[1]+rect[3]/2
def mouse(kind,value,point,**kw):
    state['pointer']=point
    bpy.context.window.event_simulate(type=kind,value=value,x=int(region.x+point[0]),y=int(region.y+point[1]),**kw)
def click(point):
    mouse('MOUSEMOVE','NOTHING',point)
    mouse('LEFTMOUSE','PRESS',point);mouse('LEFTMOUSE','RELEASE',point)
def key(kind,**kw):
    mouse(kind,'PRESS',state['pointer'],**kw);mouse(kind,'RELEASE',state['pointer'],**kw)
def card(pane,kind,identifier):
    return center(next(v[1] for v in pane.layout['folders' if kind=='folder' else 'tiles'] if v[0]==identifier))
def button(pane,name):return center(next(v[2] for v in pane.layout['buttons'] if v[0]==name))
def blank(pane):
    rect=pane.layout['grid']
    return rect[0]+rect[2]-5,rect[1]+rect[3]*.5
def check(name,condition):
    assert condition,name
    state['checks'].append(name);print('DUAL_CHECK',name,flush=True)
def shot(name):bpy.ops.screen.screenshot(filepath=str(out/(name+'.png')))
def drag(start,end):
    mouse('MOUSEMOVE','NOTHING',start);mouse('LEFTMOUSE','PRESS',start);yield
    mouse('MOUSEMOVE','NOTHING',end);yield
    mouse('LEFTMOUSE','RELEASE',end);yield
def double(point):click(point);click(point)


def multi_journey(host,items):
    alpha,beta=[i['identity'] for i in items]
    for g in list(client.store.data['groups']):
        if g['parent_id'] is None:client.store.change('DELETE',group_id=g['id'])
    parent=client.store.change('CREATE',name='RootTest')
    other=client.store.change('CREATE',name='Other membership',parent_id=parent)
    client.store.change('ADD',group_id=other,preset_ids=[alpha,beta])
    client.store.clear_history();client.generation+=1
    state['ghost_draws']=[]
    draw_texture=browser._draw_texture
    def observe(view,item,rect):
        draw_texture(view,item,rect)
        if host.drag and any(rect==r for _i,r in browser._ghost_cards(host,region.width,region.height)):
            state['ghost_draws'].append((item['identity'],rect))
    browser._draw_texture=observe
    yield
    if '--manual' in args:
        # This mode receives OS mouse input through Computer Use, not event_simulate.
        import time
        deadline=time.monotonic()+600
        while time.monotonic()<deadline:
            snapshot=dict(pid=os.getpid(),group=host.group_id,
                inside=host.inside.group_id if host.inside else None,
                selected=[list(p.selected_ids) for p in browser._panes(host)],
                box=bool(host.box),drag=bool(host.drag),
                drag_count=len(host.drag['ids']) if host.drag else 0,
                ghost_draws=len(state['ghost_draws']),groups=client.store.data['groups'])
            (out/'manual_state.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2),encoding='utf8')
            if (out/'finish_manual').exists():
                check('OS mouse journey added both presets in one group',client.store.group(parent)['preset_ids']==[alpha,beta])
                check('OS mouse journey preserved existing membership',client.store.group(other)['preset_ids']==[alpha,beta])
                check('OS mouse journey opened folder and showed both results',host.inside is not None and host.inside.group_id==parent and len(host.inside.rows())==2)
                check('OS mouse journey rendered both ghost thumbnails',{i for i,_r in state['ghost_draws']}=={alpha,beta})
                check('OS mouse journey used one atomic organization change',len(client.store.undo_stack)==1)
                check('OS mouse journey preserved originals and authored scene',hashes()==original_hashes and scene_snapshot()==scene_before)
                shot('os_final');return
            yield
        raise RuntimeError('OS mouse journey timed out')

    def box_select(pane):
        a=next(r for i,r,_p in pane.layout['tiles'] if i==alpha)
        b=next(r for i,r,_p in pane.layout['tiles'] if i==beta)
        start=(min(a[0],b[0])-4,max(a[1]+a[3],b[1]+b[3])+4)
        end=(max(a[0]+a[2],b[0]+b[2])+3,min(a[1],b[1])-3)
        mouse('MOUSEMOVE','NOTHING',start);mouse('LEFTMOUSE','PRESS',start);yield
        mouse('MOUSEMOVE','NOTHING',end);yield
        check('visible rubber band contains both presets',host.box is not None and pane.selected_ids=={alpha,beta})
        shot('01_selection_rectangle' if pane is host else '05_inside_selection_rectangle')
        mouse('LEFTMOUSE','RELEASE',end);yield
        check('rubber band release keeps both presets selected',host.box is None and pane.selected_ids=={alpha,beta})

    yield from box_select(host)
    source=card(host,'preset',alpha);destination=card(host,'folder',parent)
    mouse('LEFTMOUSE','PRESS',source);yield
    mouse('MOUSEMOVE','NOTHING',destination);yield
    check('selected bundle remains intact while dragging',set(host.drag['ids'])=={alpha,beta} and host.selected_ids=={alpha,beta})
    check('folder drop target is visibly eligible',browser._drop_target(host,*destination)['action']=='ADD')
    old=browser._ghost_cards(host,region.width,region.height)
    check('GPU draw used both actual preview textures',{i for i,_r in state['ghost_draws']}=={alpha,beta})
    shot('02_drag_bundle')
    moved=(destination[0]+20,destination[1]+16)
    mouse('MOUSEMOVE','NOTHING',moved);yield
    check('thumbnail stack follows pointer movement',browser._ghost_cards(host,region.width,region.height)!=old)
    shot('03_drag_moved')
    revision=client.store.data['revision']
    mouse('LEFTMOUSE','RELEASE',moved);yield
    check('single bundle drop commits every selected preset once',client.store.data['revision']==revision+1 and client.store.group(parent)['preset_ids']==[alpha,beta] and len(client.store.undo_stack)==1)
    check('batch add preserves all previous memberships',client.store.group(other)['preset_ids']==[alpha,beta])
    double(card(host,'folder',parent));yield
    check('opening dropped folder shows both actual presets',[r['identity'] for r in host.inside.rows()]==[alpha,beta])
    shot('04_drop_results')
    yield from box_select(host.inside)
    revision=client.store.data['revision']
    yield from drag(card(host.inside,'preset',alpha),blank(host))
    check('taking bundle outside removes only source group atomically',client.store.data['revision']==revision+1 and client.store.group(parent)['preset_ids']==[] and client.store.group(other)['preset_ids']==[alpha,beta])
    key('Z',ctrl=True);yield
    check('one undo restores all taken-out memberships',client.store.group(parent)['preset_ids']==[alpha,beta])
    key('Z',ctrl=True,shift=True);yield
    check('one redo reapplies the full bundle',client.store.group(parent)['preset_ids']==[])
    yield from drag(card(host,'preset',alpha),blank(host.inside))
    check('bundle can be added to opened inside list',client.store.group(parent)['preset_ids']==[alpha,beta])
    document=deepcopy(client.store.data)
    mouse('LEFTMOUSE','PRESS',card(host,'preset',alpha));yield
    mouse('MOUSEMOVE','NOTHING',(300,region.height-30));yield
    check('invalid location rejects entire bundle',browser._drop_target(host,300,region.height-30) is None)
    shot('06_invalid_drop')
    mouse('LEFTMOUSE','RELEASE',(300,region.height-30));yield
    check('invalid drop does not write membership or order',client.store.data==document)
    mouse('LEFTMOUSE','PRESS',card(host,'preset',alpha));yield
    mouse('MOUSEMOVE','NOTHING',blank(host.inside));yield
    key('ESC');mouse('LEFTMOUSE','RELEASE',blank(host.inside));yield
    check('Esc cancels full bundle without write',client.store.data==document and host.drag is None)
    mouse('MOUSEMOVE','NOTHING',blank(host));key('BUTTON4MOUSE');yield
    check('mouse Back still works after batch drag',host.inside is None and host.group_id==ALL)
    key('BUTTON5MOUSE');yield
    check('mouse Forward still works after batch drag',host.inside.group_id==parent)
    click(card(host,'preset',alpha));yield
    check('plain click can collapse a bundle to one selection',host.selected_ids=={alpha})
    point=card(host,'preset',beta)
    mouse('LEFTMOUSE','PRESS',point,ctrl=True);mouse('LEFTMOUSE','RELEASE',point,ctrl=True);yield
    check('Ctrl click adds to existing selection',host.selected_ids=={alpha,beta})
    mouse('LEFTMOUSE','PRESS',point,ctrl=True);mouse('LEFTMOUSE','RELEASE',point,ctrl=True);yield
    check('Ctrl click toggles a selected preset',host.selected_ids=={alpha})
    click(card(host,'preset',alpha));yield
    mouse('LEFTMOUSE','PRESS',point,shift=True);mouse('LEFTMOUSE','RELEASE',point,shift=True);yield
    check('Shift click selects range in display order',host.selected_ids=={alpha,beta})
    a=next(r for i,r,_p in host.layout['tiles'] if i==alpha)
    start=(a[0]-4,a[1]+a[3]+4)
    mouse('LEFTMOUSE','PRESS',start);yield
    mouse('MOUSEMOVE','NOTHING',(a[0]+a[2]*.5,a[1]+a[3]*.5));yield
    key('ESC');yield
    mouse('LEFTMOUSE','RELEASE',start);yield
    check('Esc restores previous selection when rubber band cancelled',host.selected_ids=={alpha,beta} and host.box is None)
    check('entire continuous multi-select journey preserves originals',hashes()==original_hashes)
    check('entire continuous journey preserves authored scene',scene_snapshot()==scene_before)


def journey():
    global scene_before
    while client.process:
        client.poll();yield
    assert not client.error,client.error
    scene_before=scene_snapshot()
    with bpy.context.temp_override(area=area,region=region):
        bpy.ops.building_creator.preset_browser(mode='DESIGN')
        host=browser._views[browser.view_key(bpy.context)]
    state['host']=host
    yield
    if '--apply-live-script' in args:
        path=Path(args[args.index('--apply-live-script')+1])
        exec(compile(path.read_text(encoding='utf8'),str(path),'exec'),{'EXPLORER_HOTFIX_REPORT':str(out/'hotfix.json')})
    items=sorted(client.items.values(),key=lambda i:i['name'])
    alpha,beta=[i['identity'] for i in items]
    if '--multi' in args and not verify:
        yield from multi_journey(host,items)
        return
    if verify:
        check('fresh process restores hierarchy and per-group order',client.store.data['groups']==previous['groups'])
        check('preset originals survive process restart',hashes()==previous['source_hashes'])
        parent=next(g['id'] for g in client.store.data['groups'] if g['name']=='RootTest')
        double(card(host,'folder',parent));yield
        check('two contents lists open after restart',host.group_id==ALL and host.inside.group_id==parent)
        check('inside displays persisted manual order',[i['identity'] for i in host.inside.rows()]==client.store.group(parent)['preset_ids'])
        shot('restart');return
    for group in list(client.store.data['groups']):
        if group['name']=='General':client.store.change('DELETE',group_id=group['id'])
    parent=client.store.change('CREATE',name='RootTest')
    child=client.store.change('CREATE',name='ChildA',parent_id=parent)
    keep=client.store.change('CREATE',name='Other membership',parent_id=child)
    for g,ids in [(parent,[alpha]),(child,[alpha,beta]),(keep,[alpha])]:
        for identifier in ids:client.store.change('ADD',group_id=g,preset_id=identifier)
    client.store.clear_history();client.generation+=1
    yield
    double(card(host,'folder',parent));yield
    check('double click keeps outside and opens inside side by side',host.group_id==ALL and host.inside.group_id==parent)
    check('both grids have independent nonoverlapping geometry',host.layout['panel'][0]+host.layout['panel'][2]<host.inside.layout['panel'][0])
    check('native popup key resolves inside pane',browser._current(bpy.context,str(host.inside.key)) is host.inside)
    shot('two_lists')
    yield from drag(card(host,'preset',beta),blank(host.inside))
    check('outside to inside background adds at end',client.store.group(parent)['preset_ids']==[alpha,beta])
    check('adding inside preserves other memberships',beta in client.store.group(child)['preset_ids'])
    yield from drag(card(host.inside,'preset',alpha),blank(host))
    check('taking outside to All removes only source group',client.store.group(parent)['preset_ids']==[beta] and alpha in client.store.group(child)['preset_ids'] and alpha in client.store.group(keep)['preset_ids'])
    check('take-out confirmation explains preserved memberships','다른 소속' in host.message)
    yield from drag(card(host,'preset',alpha),card(host,'folder',parent))
    check('folder card drop always adds preserving other groups',client.store.group(parent)['preset_ids']==[beta,alpha] and alpha in client.store.group(keep)['preset_ids'])
    # Reorder only inside; folder cards are not sorting positions.
    rect=next(v[1] for v in host.inside.layout['tiles'] if v[0]==beta)
    yield from drag(card(host.inside,'preset',alpha),(rect[0]+rect[2]*.15,rect[1]+rect[3]*.5))
    check('inside manual order changes independently',client.store.group(parent)['preset_ids']==[alpha,beta] and client.store.group(child)['preset_ids']==[alpha,beta])
    double(card(host.inside,'folder',child));yield
    check('opening nested folder keeps its parent outside',host.group_id==parent and host.inside.group_id==child)
    # Remove parent membership first, then verify both halves of take-out commit.
    host.edit('REMOVE',group_id=parent,preset_id=beta);yield
    before=deepcopy(client.store.data['groups']);revision=client.store.data['revision']
    yield from drag(card(host.inside,'preset',beta),blank(host))
    check('take-out to parent adds parent and removes child atomically',client.store.data['revision']==revision+1 and client.store.group(parent)['preset_ids']==[alpha,beta] and client.store.group(child)['preset_ids']==[alpha])
    key('Z',ctrl=True);yield
    check('one undo restores both memberships',client.store.data['groups']==before)
    key('Z',ctrl=True,shift=True);yield
    check('one redo reapplies both memberships',client.store.group(parent)['preset_ids']==[alpha,beta] and client.store.group(child)['preset_ids']==[alpha])
    mouse('MOUSEMOVE','NOTHING',blank(host));key('BUTTON4MOUSE');yield
    check('mouse Back restores both visited lists',host.group_id==ALL and host.inside.group_id==parent)
    key('BUTTON5MOUSE');yield
    check('mouse Forward restores nested visit',host.group_id==parent and host.inside.group_id==child)
    key('BUTTON4MOUSE');yield
    # Folder out, like dragging a file from a folder window back to the desktop.
    yield from drag(card(host.inside,'folder',child),blank(host))
    check('folder can be dragged out to top level',client.store.group(child)['parent_id'] is None)
    key('BUTTON5MOUSE');yield
    check('history resolves moved folder against its current parent',host.group_id==ALL and host.inside.group_id==child)
    key('BUTTON4MOUSE');yield
    # Cancel a real cross-pane drag without a write.
    before=deepcopy(client.store.data)
    start=card(host,'preset',alpha);end=blank(host.inside)
    mouse('LEFTMOUSE','PRESS',start);yield
    mouse('MOUSEMOVE','NOTHING',end);yield
    check('cross-pane hover describes adding membership','기존 소속' in browser._drop_caption(host))
    key('ESC');mouse('LEFTMOUSE','RELEASE',end);yield
    check('Esc cancels cross-pane drag without write',client.store.data==before and not host.drag and not host.press)
    # Side buttons over the scene must not navigate the browser.
    visit=browser._visit_state(host)
    mouse('MOUSEMOVE','NOTHING',(300,region.height-30));key('BUTTON4MOUSE');yield
    check('side buttons outside browser pass through',browser._visit_state(host)==visit)
    # Independent scroll in a narrow/high-scale layout remains within each pane.
    # Modern large viewports can fit the original two fixtures without scrolling.
    # Populate enough folders to exercise overflow rather than assuming a window size.
    for n in range(18):client.store.change('CREATE',name='Scroll fixture '+str(n))
    client.generation+=1
    host.height=180;area.tag_redraw();yield
    mouse('MOUSEMOVE','NOTHING',blank(host));key('WHEELDOWNMOUSE');yield
    check('scrolling outside leaves inside scroll unchanged',host.scroll>0 and host.inside.scroll==0)
    host.scroll=0;host.height=240;area.tag_redraw();yield
    with bpy.context.temp_override(area=area,region=region):
        layout=browser.build_browser_layout(host,region.width,region.height,2.,0,360)
    check('high-scale narrow panes stay within half viewport',layout['panel'][3]<=region.height*.5 and all(p.layout['buttons'][-1][2][0]+p.layout['buttons'][-1][2][2]<=p.layout['panel'][0]+p.layout['panel'][2] for p in browser._panes(host)))
    area.tag_redraw();yield
    # Use the inner pane's native name dialog and cancel it; host input recovers.
    click(button(host.inside,'new'));yield
    check('inside new-folder button routes native popup',host.popup_active)
    key('ESC');yield
    if host.popup_active:key('ESC');yield
    check('inside popup cancel releases shared input',not host.popup_active)
    check('inside popup cancel preserves opened folder and path',host.inside.group_id==parent and 'RootTest' in browser._group_path(host.inside))
    check('all preset original hashes unchanged',hashes()==original_hashes)
    check('all authored scene sections unchanged',scene_snapshot()==scene_before)
    shot('final')


def finish(error=None):
    browser.close_all()
    if not error:check('closing both panes releases cursor ownership',not browser._cursor_owners)
    result=dict(passed=error is None,error=error,stage=state['stage'],blender=bpy.app.version_string,
                checks=state['checks'],library=str(root),source_hashes=original_hashes)
    if not verify and client.store.data:result['groups']=deepcopy(client.store.data['groups'])
    (out/('restart.json' if verify else 'result.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print('DUAL_RESULT',json.dumps(result,ensure_ascii=True),flush=True)
    building_creator.unregister()
    if error:os._exit(1)
    # A private factory-startup test must not overwrite Blender's global
    # temporary quit.blend recovery record when leaving its disposable process.
    os._exit(0)


steps=journey()
def step():
    try:
        state['stage']+=1
        print('DUAL_STAGE',state['stage'],flush=True)
        next(steps)
        return .3
    except StopIteration:
        finish();return None
    except Exception:
        finish(traceback.format_exc());return None

bpy.app.timers.register(step,first_interval=.6)
