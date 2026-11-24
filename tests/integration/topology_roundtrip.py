"""Save/reopen parcel/site references, three ground modes and independent imports."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy,building_creator
from test_parcels import ParcelIntegrationTests
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,CityAdapter
from building_creator.blender.adapters.execution import load_blueprint
from building_creator.blender.ground_sources import source_evidence,validate_links,mesh_snapshot
from building_creator.blender.ground_runtime import link_proposal
from building_creator.blender.terrain_application import proposal as terrain_proposal
from building_creator.application.commands.village import capture,merge
from building_creator.validation.reconciliation import reconcile
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.core.values import digest
OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve();OUT.mkdir(parents=True,exist_ok=True)
building_creator.register()
def raw(s):return {k:s.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')}
if '--reopen' not in sys.argv:
    case=ParcelIntegrationTests();case.setUp();scene=case.scene;e,c,r,v,bps=case.setup_parcels()
    free=case.add();used=case.add(center=(0,10),width=14,depth=12);s=scene.bc_environment;s.use_parcel=True
    assert bpy.ops.building_creator.city_change(action='PLACE',design_id=next(iter(bps)),position=(0,10,0),yaw=0)=={'FINISHED'}
    e,c=load_environment(scene),load_city(scene)
    e=e.edited(lambda d:d['parcels'][used].update(future={'unknown':{'value':[3,8,13]}},extensions={'unknown':{'keep':True}}));case.publish({'environment':e,'city':c})
    from building_creator.blender.parcel_runtime import proposal as parcel_proposal
    s.parcel_operation='SPLIT';s.parcel_selection_id=used;s.parcel_cut_t_a=.02;s.parcel_cut_t_b=.98
    prop=parcel_proposal(scene);case.publish(prop);e,c=load_environment(scene),load_city(scene)
    site=next(site for site in e.data['sites'].values() if site.get('parcel_id') and site['parcel_id']!=used)
    child=site['parcel_id'];assert child!=used
    s.parcel_operation='MERGE';s.parcel_selection_id=used;s.parcel_merge_selection_id=child;case.publish(parcel_proposal(scene))
    e,c=load_environment(scene),load_city(scene);assert any(site.get('parcel_id')==used for site in e.data['sites'].values())
    preset=capture(e,c,v,{bid:load_blueprint(bid) for bid in c.data['designs']})
    source=case.source(x=-100,z=-2);source.rotation_euler.z=0;source.scale=(1,1,1);scene.view_layers[0].update();source['parcel_original']=True
    original=source_evidence(scene,source);p,target=case.copy(source,offset=(100,0,0))
    desired,town,bindings,_=terrain_proposal(scene,load_environment(scene),load_city(scene),v,target)
    case.import_commit(desired,town,{},bindings)
    scene.bc_environment.ground=None;scene.bc_environment.ground_requested=False
    d,t,blueprints,v2=merge(load_environment(scene),load_city(scene),preset,[100,0,0]);case.import_commit(d,t,blueprints)
    external=case.source(x=200);external['parcel_original']=True;originals={source.name:original,external.name:source_evidence(scene,external)}
    d,t,blueprints,v3=merge(load_environment(scene),load_city(scene),preset,[200,0,0],validate=False)
    d,t,bindings=link_proposal(scene,d,t,v3,external);case.import_commit(d,t,blueprints,bindings)
    target['parcel_applied']=True;target.name='Renamed applied ground';validate_links(scene,load_environment(scene))
    expected={'scene':scene.name,'raw':raw(scene),'originals':originals,'mesh':mesh_snapshot(scene,target)[0]}
    (OUT/'expected.json').write_text(json.dumps(expected),encoding='utf8')
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'parcels-three-ground-modes.blend'))
    result={'passed':True,'parcels':6,'placements':9,'villages':3,'saved':True}
    (OUT/'save.json').write_text(json.dumps(result,indent=2),encoding='utf8')
else:
    expected=json.loads((OUT/'expected.json').read_text(encoding='utf8'));scene=bpy.data.scenes[expected['scene']];bpy.context.window.scene=scene
    assert raw(scene)==expected['raw'];e,c=load_environment(scene),load_city(scene);plan=load_environment_plan(scene)
    validate_links(scene,e);assert not reconcile(plan,EnvironmentAdapter(scene).bindings(e.building_id))
    assert not reconcile(c.plan(e.data['frames']),CityAdapter(scene).bindings(c.building_id))
    assert all(source_evidence(scene,bpy.data.objects[n])==val for n,val in expected['originals'].items())
    target=next(o for o in scene.objects if o.get('parcel_applied'));assert mesh_snapshot(scene,target)[0]==expected['mesh']
    assert len(e.data['parcels'])==6 and len(c.data['placements'])==9
    sites=[s for s in e.data['sites'].values() if s.get('parcel_id')];assert len(sites)==3
    for site in sites:
        p=e.data['parcels'][site['parcel_id']];assert all(site[k]==p[k] for k in ('ground_id','owner_id','frame_id'))
        assert p['future']=={'unknown':{'value':[3,8,13]}}
    point_sets=[set(k for p in e.data['parcels'].values() if p['owner_id']==v for k in p['point_ids']) for v in e.data['villages']]
    assert len(set.union(*point_sets))==sum(map(len,point_sets))
    designs=[{p['design_id'] for p in c.data['placements'].values() if p['owner_id']==v} for v in e.data['villages']]
    assert all(len(x)==1 for x in designs) and len(set.union(*designs))==3
    gen=EnvironmentGenerator();gen.seed(e,plan);assert gen.generate(e).hash==plan.hash
    result={'passed':True,'occupied_split_merge_before_save':True,'raw_exact':True,'parcels':6,'placements':9,'villages':3,'site_parcel_references':3,'ground_modes':['SELF','LINK','APPLY_TERRAIN'],'unknown_data_exact':True,'independent_parcel_point_ids':True,'independent_import_designs_and_internal_sharing':True,'original_sources_preserved':True,'applied_mesh_exact':True,'terrain_generated':gen.metrics['terrain_generated'],'scatter_generated':gen.metrics['scatter_generated']}
    (OUT/'reopen.json').write_text(json.dumps(result,indent=2),encoding='utf8')
print(json.dumps(result),flush=True)
building_creator.unregister()
