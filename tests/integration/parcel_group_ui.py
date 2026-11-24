"""Explicit native UI group acceptance; prepared fixtures are labeled as such."""
from pathlib import Path
from copy import deepcopy
import bpy,sys,json,time,traceback,os,hashlib
R=Path(__file__).resolve().parents[2];O=Path(sys.argv[sys.argv.index('--')+1]).resolve();O.mkdir(parents=True,exist_ok=True)
installed=Path(bpy.utils.user_resource('SCRIPTS',path='addons'))/'building_creator';sys.path[:0]=[str(installed.parent),str(R/'tests'),str(R/'tests/integration')]
import building_creator
if not building_creator._registered:building_creator.register()
assert Path(building_creator.__file__).resolve()==installed/'__init__.py'
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene,root_for
from building_creator.blender.adapters.execution import load_plan,load_blueprint,BlenderExecutionAdapter
from building_creator.blender.village_runtime import commit_steps
from building_creator.blender import runtime,parcel_movement as movement_runtime
from building_creator.operators.parcel_movement import _drafts
from building_creator.operators.jobs import generation_running
from building_creator.validation.reconciliation import reconcile
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument
from building_creator.core.values import new_id,digest
from parcel_group_fixture import fixture
from parcel_group_support import add_fences

sample=R/'.local/environment-v1/night-20261025/ui-unit2-fixed/Untitled.blend'
with bpy.data.libraries.load(str(sample),link=False) as (src,dst):dst.scenes=src.scenes;dst.texts=src.texts
for t in dst.texts:
    if t:t.use_fake_user=True
scene=next(s for s in dst.scenes if load_environment(s));bpy.context.window.scene=scene;scene.view_layers[0].update()
original_e,original_c=load_environment(scene),load_city(scene);original_native={o['bc_environment_component']:(o.as_pointer(),facts(o)) for o in scene.objects if o.get('bc_environment_component')}
def publish(p,**kwargs):
    with runtime.MutationGuard():
        for value in commit_steps(scene,load_environment(scene),p['environment'],load_city(scene),p['city'],input_validator=p.get('validate'),**kwargs):
            if value=='WAIT':time.sleep(.001)

# Preparation only: add a separately owned, authored-road fixture. Existing
# authority is preserved and all additions use the same combined transaction.
e2,c2,group,bps=fixture(False,False);owner=e2.data['parcels'][group[0]]['owner_id'];frame=e2.data['parcels'][group[0]]['frame_id'];e2=e2.edited(lambda d:d['frames'][frame].update(origin=[600,0,0]))
locked=new_id('parcel');p=deepcopy(e2.data['parcels'][group[2]]);p.update(name='Joint locked outsider',polygon=[[23,5],[37,5],[37,25],[23,25]],point_ids=[new_id('ppt') for _ in range(4)],extensions={},locked=True);e2=e2.edited(lambda d:d['parcels'].__setitem__(locked,p))
d=original_e.to_dict();c=original_c.to_dict();extra=e2.to_dict()
for cat in ('grounds','regions','roads','sites','parcels','villages'):
    assert not set(d.get(cat,{})).intersection(extra.get(cat,{}));d.setdefault(cat,{}).update(extra.get(cat,{}))
d['frames'].update({k:v for k,v in extra['frames'].items() if v['owner_id'] in extra['villages']});d['revision']+=1
for pid,pose in c2.to_dict()['placements'].items():pose['environment_id']=original_e.building_id;c['placements'][pid]=pose
c['designs'].update(c2.to_dict()['designs']);c['revision']+=1
publish({'environment':EnvironmentDocument(d),'city':CityDocument(c)},blueprints=bps)
add_fences(scene,group,publish,True)
scene.name='BC night shared group';NAME=scene.name
e,c=load_environment(scene),load_city(scene);group_sites=[sid for sid,s in e.data['sites'].items() if s.get('parcel_id') in group];group_poses=[pid for pid,p in c.data['placements'].items() if p.get('site_id') in group_sites];group_fences=[fid for fid,f in e.data['fences'].items() if f['owner_id']==owner]
(O/'fixture.json').write_text(json.dumps({'prepared_not_UI':True,'source_sample':str(sample),'group_parcels':group,'locked_outsider':locked,'group_sites':group_sites,'group_placements':group_poses,'group_fences':group_fences,'group_owner':owner,'group_frame':frame,'added_parcels':4,'added_buildings':3,'added_designs':1,'added_independent_fences':3,'added_shared_fences':2,'old_parcels':len(original_e.data['parcels']),'old_placements':len(original_c.data['placements'])},indent=2),encoding='utf8')
baseline={k:e.to_dict()[k] for k in ('grounds','regions','roads','road_junctions','vegetation','strokes','frames','villages')};parcels=e.to_dict()['parcels'];sites=e.to_dict()['sites'];fences=e.to_dict()['fences'];town=c.to_dict();designs={bid:load_blueprint(bid).hash for bid in c.data['designs']}
for cls in list(building_creator._registered):
    if isinstance(cls,type) and issubclass(cls,bpy.types.Panel) and cls.bl_space_type=='VIEW_3D' and cls.__name__!='BC_PT_parcel_movement' and cls.is_registered:bpy.utils.unregister_class(cls)
bpy.context.preferences.edit.use_global_undo=True;bpy.context.preferences.view.show_splash=False;bpy.context.preferences.view.filebrowser_display_type='SCREEN'
bpy.ops.ed.undo_push(message='Private joint movement baseline')
area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D');area.spaces.active.show_region_ui=True
rv=area.spaces.active.region_3d;rv.view_location=(600,15,0);rv.view_rotation=(.91,.4,0,0);rv.view_distance=105;rv.view_perspective='ORTHO'
for o in scene.objects:o.select_set(False)
obj=root_for(scene,group_poses[0]);obj.select_set(True);bpy.context.view_layer.objects.active=obj
first=True;sequence=0
def tick():
    global first,sequence
    try:
        sscene=bpy.data.scenes.get(NAME)
        if not sscene:return .5
        s=sscene.bc_environment;area=next((a for a in bpy.context.screen.areas if a.type=='VIEW_3D'),None)
        if first and area:first=False;next(r for r in area.regions if r.type=='UI').active_panel_category='Building Creator';area.tag_redraw();return 1.
        request=O/'request.json'
        if request.exists():
            q=json.loads(request.read_text(encoding='utf-8-sig'));request.unlink();sequence=q['sequence']
            if q.get('quit'):os._exit(0)
            for ev in q.get('events',[]):bpy.context.window.event_simulate(**ev)
            return .5
        if generation_running():return .1
        e,c=load_environment(sscene),load_city(sscene)
        assert not reconcile(load_environment_plan(sscene),EnvironmentAdapter(sscene).bindings(e.building_id))
        assert not reconcile(c.plan(e.data['frames']),CityAdapter(sscene).bindings(c.building_id))
        assert all(not reconcile(load_plan(b),BlenderExecutionAdapter(source_scene(b)).bindings(b)) for b in c.data['designs'])
        preserved=all(e.data[k]==v for k,v in baseline.items()) and c.data['designs']==town['designs'] and all(v==town['placements'][k] for k,v in c.data['placements'].items() if k not in group_poses) and all(v==parcels[k] for k,v in e.data['parcels'].items() if k not in group) and all(v==sites[k] for k,v in e.data['sites'].items() if k not in group_sites) and all({a:b for a,b in v.items() if a!='support_token'}=={a:b for a,b in fences[k].items() if a!='support_token'} for k,v in e.data['fences'].items() if k not in group_fences) and all(load_blueprint(b).hash==v for b,v in designs.items());assert preserved
        for cid,(pointer,value) in original_native.items():
            objects=[o for o in sscene.objects if o.get('bc_environment_component')==cid];assert len(objects)==1 and objects[0].as_pointer()==pointer and facts(objects[0])==value
        q=_drafts.get(sscene.as_pointer());keys=[]
        for entry in load_environment_plan(sscene).components:
            if any(entry.component['semantic'].startswith('fence:'+fid+':') for fid,f in e.data['fences'].items() if f.get('shared')):
                obs=[o for o in sscene.objects if o.get('bc_environment_component')==entry.component_id];assert len(obs)==1;o=obs[0];keys.append(digest([list(map(list,o.matrix_world)),[list(v.co) for v in o.data.vertices],[list(p.vertices) for p in o.data.polygons]]))
        assert len(keys)==len(set(keys))
        from building_creator.blender.property_groups.parcel_movement import options
        state={'sequence':sequence,'version':building_creator.bl_info['version'],'loaded_path':building_creator.__file__,'all_loaded_modules_installed':all(Path(m.__file__).resolve().is_relative_to(installed) for n,m in sys.modules.items() if n.startswith('building_creator') and getattr(m,'__file__',None)),
          'preserved':preserved,'original_native_objects_unchanged':True,'preview':bool(q),'blocked':q['blocked'] if q else False,'report':q['report'] if q else None,'inputs':movement_runtime.inputs(sscene),'group_selected':json.loads(s.move_group_ids),'move_delta':list(s.move_delta),'enum_options':{'parcel':options(s,'parcel')},
          'parcel_data':e.data['parcels'],'sites':e.data['sites'],'city_data':c.data,'fences':e.data['fences'],'raw_hashes':{k:hashlib.sha256((sscene.get(k) or '').encode()).hexdigest() for k in ('bc_environment_document','bc_city_document','bc_environment_plan')},'file':bpy.data.filepath,'message':s.message,'plants':sum(len(p) for v in e.data['vegetation'].values() for p in v['frozen_points'].values()),'shared_actual_parts':len(keys),'actual_shared_mesh_duplicates':0}
        bpy.ops.screen.screenshot(filepath=str(O/f'ui-{sequence}.png'));(O/'state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf8');return .7
    except Exception:(O/'error.txt').write_text(traceback.format_exc(),encoding='utf8');os._exit(1)
bpy.app.timers.register(tick,first_interval=1.,persistent=True)
