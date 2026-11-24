"""Private installed UI acceptance. Mutations arrive as native window events."""
from pathlib import Path
import sys,json,time,traceback,os,hashlib
import bpy
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]).resolve();O.mkdir(parents=True,exist_ok=True)
installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path.insert(0,str(installed.parent))
import building_creator
if not building_creator._registered:building_creator.register()
assert Path(building_creator.__file__).resolve()==installed/'__init__.py'
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene
from building_creator.blender.adapters.execution import load_plan,load_blueprint,BlenderExecutionAdapter
from building_creator.blender import fence_runtime
from building_creator.operators.fences import _drafts
from building_creator.operators.jobs import generation_running
from building_creator.validation.reconciliation import reconcile
sample=R/'.local/environment-v1/b1-fences-0821/ui-native/Untitled.blend'
with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
for text in dst.texts:
    if text:text.use_fake_user=True
scene=next(s for s in bpy.data.scenes if load_environment(s));bpy.context.window.scene=scene;scene.view_layers[0].update();NAME=scene.name
# Fixture preparation, not UI demonstration: four new adjacent parcels,
# three occupied, plus a locked fourth. Existing sample content is retained.
from building_creator.application.commands.parcels import edit
from building_creator.application.commands.environment import connect_placement
from building_creator.core.city import placement,footprint
from building_creator.core.frames import point
from building_creator.profiles.authoring import create_blueprint
from building_creator.blender.village_runtime import commit_steps
from building_creator.blender import runtime
original_e,original_c=load_environment(scene),load_city(scene);e,c=original_e,original_c
road=next(r for r in e.data['roads'].values() if r.get('name')=='Main');gid=road['ground_id'];frame=e.data['frames'][road['frame_id']];region=next(k for k,r in e.data['regions'].items() if r['ground_id']==gid)
new_parcels=[];bps={}
for i,x in enumerate((-48,-32,-16,0)):
    poly=[[x,34],[x+16,34],[x+16,54],[x,54]]
    e,c,rep=edit(e,c,region,None,'CREATE',points=[point(frame,q) for q in poly],name='Shared '+chr(65+i));pid=rep[0]['parcel_id'];new_parcels.append(pid)
    if i==3:
        e=e.edited(lambda d:d['parcels'][pid].update(locked=True));continue
    bp=create_blueprint('HOUSE',parameters={'building.floor_count':1+i%2,'facade.bays':1,'vegetation.count':0,'site.width':6,'site.depth':5});bps[bp.building_id]=bp
    p=placement(bp.building_id,(x+8,44,0));p.update(owner_id=road['owner_id'],frame_id=road['frame_id'],environment_id=e.building_id)
    c=c.edited(lambda d,p=p:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'Shared fixture house '+str(i),'owner_id':road['owner_id']}),d['placements'].__setitem__(p['placement_id'],p)))
    e,c=connect_placement(e,c,p['placement_id'],footprint(bp.parameters),gid,margin=3,parcel_id=pid)
with runtime.MutationGuard():
    for v in commit_steps(scene,original_e,e,original_c,c,bps):
        if v=='WAIT':time.sleep(.001)
(O/'fixture.json').write_text(json.dumps({'prepared_not_UI':True,'parcel_ids':new_parcels,'origin':frame['origin'],'existing_parcels':len(original_e.data['parcels']),'existing_placements':len(original_c.data['placements'])},indent=2))

e,c=load_environment(scene),load_city(scene);baseline={k:e.data[k] for k in ('grounds','regions','roads','road_junctions','parcels','sites','vegetation','strokes','frames','villages')};city_before=scene.get('bc_city_document');designs={bid:load_blueprint(bid).hash for bid in c.data['designs']}
baseline_native={o['bc_environment_component']:o.as_pointer() for o in scene.objects if o.get('bc_environment_component')}
for cls in list(building_creator._registered):
    if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_fences' and cls.is_registered:bpy.utils.unregister_class(cls)
bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False;bpy.context.preferences.view.filebrowser_display_type='SCREEN'
bpy.ops.ed.undo_push(message='Private fence UI baseline')
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True
rv=area.spaces.active.region_3d;rv.view_location=(260,30,0);rv.view_rotation=(.91,.4,0,0);rv.view_distance=110;rv.view_perspective='ORTHO'
first=True;sequence=0
def tick():
    global first,sequence
    try:
        scene=bpy.data.scenes.get(NAME)
        if not scene:return .5
        s=scene.bc_environment;area=next((a for a in bpy.context.screen.areas if a.type=='VIEW_3D'),None)
        if first and area:
            first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return 1.
        request=O/'request.json'
        if request.exists():
            q=json.loads(request.read_text(encoding='utf-8-sig'));request.unlink();sequence=q['sequence']
            if q.get('quit'):os._exit(0)
            for ev in q.get('events',[]):bpy.context.window.event_simulate(**ev)
            return .5
        if generation_running():return .1
        e,c=load_environment(scene),load_city(scene)
        assert not reconcile(load_environment_plan(scene),EnvironmentAdapter(scene).bindings(e.building_id))
        assert not reconcile(c.plan(e.data['frames']),CityAdapter(scene).bindings(c.building_id))
        assert all(not reconcile(load_plan(b),BlenderExecutionAdapter(source_scene(b)).bindings(b)) for b in c.data['designs'])
        preserved=all(e.data[k]==v for k,v in baseline.items()) and scene.get('bc_city_document')==city_before and all(load_blueprint(b).hash==h for b,h in designs.items());assert preserved
        p=_drafts.get(scene.as_pointer());report=p['report'] if p else None
        hashes={k:hashlib.sha256((scene.get(k) or '').encode()).hexdigest() for k in ('bc_environment_document','bc_city_document','bc_environment_plan')}
        state={'sequence':sequence,'window':[bpy.context.window.width,bpy.context.window.height],'version':building_creator.bl_info['version'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),
          'preserved':preserved,'fences':e.data.get('fences',{}),'parcel_data':e.data['parcels'],'sites':e.data['sites'],'parcels':len(e.data['parcels']),'placements':len(c.data['placements']),'designs':len(c.data['designs']),'plants':sum(len(p) for v in e.data['vegetation'].values() for p in v['frozen_points'].values()),'preview':bool(p),'blocked':p.get('blocked') if p else False,'report':report,'inputs':fence_runtime.inputs(scene),'raw_hashes':hashes,'file':bpy.data.filepath,'message':s.message,'texts':[t.name for t in bpy.data.texts]}
        from building_creator.blender.property_groups.fences import options
        state['enum_options']={k:options(s,k) for k in ('parcel','site','shared','shared_parcel')}
        state['fixture_parcels']=new_parcels
        mesh_keys=[];shared_parts=0
        from building_creator.core.values import digest
        for entry in load_environment_plan(scene).components:
            if any(entry.component['semantic'].startswith('fence:'+fid+':') for fid,f in e.data.get('fences',{}).items() if f.get('shared')):
                objs=[o for o in scene.objects if o.get('bc_environment_component')==entry.component_id];assert len(objs)==1;obj=objs[0];shared_parts+=1
                mesh_keys.append(digest([list(map(list,obj.matrix_world)),[list(v.co) for v in obj.data.vertices],[list(p.vertices) for p in obj.data.polygons]]))
        assert len(mesh_keys)==len(set(mesh_keys))
        state['shared_actual_parts']=shared_parts;state['actual_shared_mesh_duplicates']=0
        bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'))
        (O/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8')
        return .7
    except Exception:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
bpy.app.timers.register(tick,first_interval=1.,persistent=True)
