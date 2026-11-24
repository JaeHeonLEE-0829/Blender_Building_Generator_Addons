"""Fresh private file: all three ground modes, independent designs and ownership."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy,building_creator
from test_regions import RegionIntegrationTests
from building_creator.blender.adapters.execution import load_blueprint
from building_creator.blender.terrain_application import proposal
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,CityAdapter
from building_creator.blender.ground_sources import source_evidence,validate_links,mesh_snapshot
from building_creator.blender.ground_runtime import link_proposal
from building_creator.application.commands.village import capture,merge
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.validation.reconciliation import reconcile
from building_creator.core.values import digest
OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve();OUT.mkdir(parents=True,exist_ok=True)
building_creator.register()
def state(scene):return {k:scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')}
if '--reopen' not in sys.argv:
    case=RegionIntegrationTests();case.setUp();scene=case.scene
    env,city,a,b,vid=case.setup_regions();case.share(a,b)
    env,city=load_environment(scene),load_city(scene);bps={bid:load_blueprint(bid) for bid in city.data['designs']};preset=capture(env,city,vid,bps)
    source=case.source(x=-100,z=-2);source.rotation_euler.z=0;source.scale=(1,1,1);scene.view_layers[0].update();source['roundtrip_original']=True
    original=source_evidence(scene,source);p,target=case.copy(source,offset=(100,0,0))
    desired,town,bindings,_=proposal(scene,load_environment(scene),load_city(scene),vid,target)
    case.import_commit(desired,town,{},bindings)
    env,city=load_environment(scene),load_city(scene)
    scene.bc_environment.ground=None;scene.bc_environment.ground_requested=False
    desired,town,designs,other=merge(env,city,preset,[100,0,0]);case.import_commit(desired,town,designs)
    external=case.source(x=200);external['roundtrip_original']=True;originals={source.name:original,external.name:source_evidence(scene,external)}
    desired,town,designs,third=merge(load_environment(scene),load_city(scene),preset,[200,0,0],validate=False)
    desired,town,bindings=link_proposal(scene,desired,town,third,external);case.import_commit(desired,town,designs,bindings)
    target.name='Renamed applied terrain';target['roundtrip_applied']=True
    validate_links(scene,load_environment(scene))
    expected={'raw':state(scene),'scene':scene.name,'originals':originals,'mesh':mesh_snapshot(scene,target)[0],'modes':['SELF','LINK','APPLY_TERRAIN']}
    (OUT/'expected.json').write_text(json.dumps(expected),encoding='utf8')
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'three-ground-modes.blend'))
    result={'passed':True,'raw':digest(expected['raw']),'villages':3,'placements':6,'saved':str(OUT/'three-ground-modes.blend')}
    (OUT/'save.json').write_text(json.dumps(result,indent=2),encoding='utf8')
else:
    expected=json.loads((OUT/'expected.json').read_text(encoding='utf8'));scene=bpy.data.scenes[expected['scene']];bpy.context.window.scene=scene
    assert state(scene)==expected['raw'],'Raw authority changed on reopen'
    env,city,plan=load_environment(scene),load_city(scene),load_environment_plan(scene)
    target=next(o for o in scene.objects if o.get('roundtrip_applied'));source=next(o for o in scene.objects if o.get('roundtrip_original') and o.location.x<0)
    assert mesh_snapshot(scene,target)[0]==expected['mesh']
    assert target.data!=source.data and target.data.materials[0]!=source.data.materials[0]
    assert all(source_evidence(scene,bpy.data.objects[n])==v for n,v in expected['originals'].items())
    validate_links(scene,env)
    assert not reconcile(plan,EnvironmentAdapter(scene).bindings(env.building_id))
    assert not reconcile(city.plan(env.data['frames']),CityAdapter(scene).bindings(city.building_id))
    generator=EnvironmentGenerator();generator.seed(env,plan);assert generator.generate(env).hash==plan.hash
    groups=[{p['design_id'] for p in city.data['placements'].values() if p['owner_id']==v} for v in env.data['villages']]
    assert len(groups)==3 and all(len(g)==1 for g in groups) and len(set.union(*groups))==3
    assert sorted(v.get('ground_mode','SELF') for v in env.data['villages'].values())==sorted(expected['modes'])
    assert env.data['version']=='1.4.0'
    assert len(env.data['region_junctions'])==6
    assert all(len(r['point_ids'])==4 for r in env.data['regions'].values())
    result={'passed':True,'raw_exact':True,'source_preserved':True,'copy_independent':True,'actual_applied_mesh_exact':True,'references_ownership':True,'region_junctions':6,'all_region_point_ids_preserved':True,'villages':3,'placements':6,'terrain_generated':generator.metrics['terrain_generated'],'scatter_generated':generator.metrics['scatter_generated']}
    (OUT/'reopen.json').write_text(json.dumps(result,indent=2),encoding='utf8')
print(json.dumps(result),flush=True)
building_creator.unregister()
