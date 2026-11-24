"""Fresh process .blend ownership/reference regression; never replaces a live file."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy,building_creator
from test_ground_modes import GroundModesIntegrationTests
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,CityAdapter
from building_creator.blender.ground_sources import source_evidence,validate_links
from building_creator.application.commands.village import capture,merge
from building_creator.blender.ground_runtime import link_proposal
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.validation.reconciliation import reconcile
from building_creator.core.values import digest
building_creator.register()
OUT=Path(sys.argv[sys.argv.index('--')+1]);OUT.mkdir(parents=True,exist_ok=True)
def state(scene):return {k:scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')}
if '--reopen' not in sys.argv:
    case=GroundModesIntegrationTests();case.setUp()
    scene=case.scene;env,city,vid,bps=case.village(buildings=True);preset=capture(env,city,vid,bps)
    source=case.source();source['ground_roundtrip_source']=True;before=source_evidence(scene,source)
    p,copy=case.copy(source);copy.name='Renamed owned ground';source.name='Renamed read-only original'
    for position,target in (([100,0,0],copy),([-100,0,0],source)):
        env,city=load_environment(scene),load_city(scene)
        desired,town,designs,other=merge(env,city,preset,position,.2,validate=False)
        desired,town,bindings=link_proposal(scene,desired,town,other,target);case.import_commit(desired,town,designs,bindings)
    assert before==source_evidence(scene,source)
    validate_links(scene,load_environment(scene))
    owners={v:sorted({p['design_id'] for p in load_city(scene).data['placements'].values() if p['owner_id']==v}) for v in load_environment(scene).data['villages']}
    expected={'raw':state(scene),'original':before,'scene':scene.name,'owners':owners}
    (OUT/'expected.json').write_text(json.dumps(expected),encoding='utf8')
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'ground-reference.blend'))
    result={'passed':True,'saved':str(OUT/'ground-reference.blend'),'villages':3,'placements':6,'source_preserved':True,'raw':digest(expected['raw'])}
    (OUT/'save.json').write_text(json.dumps(result,indent=2),encoding='utf8')
else:
    expected=json.loads((OUT/'expected.json').read_text(encoding='utf8'));scene=bpy.data.scenes[expected['scene']];bpy.context.window.scene=scene
    assert state(scene)==expected['raw'],'raw documents or plans changed on reopen'
    env,city,plan=load_environment(scene),load_city(scene),load_environment_plan(scene)
    source=next(o for o in scene.objects if o.get('ground_roundtrip_source'));copy=next(o for o in scene.objects if o.get('bc_ground_copy'))
    assert source_evidence(scene,source)==expected['original'],'external source changed'
    assert copy.data!=source.data and copy.data.materials[0]!=source.data.materials[0]
    validate_links(scene,env)
    assert not reconcile(plan,EnvironmentAdapter(scene).bindings(env.building_id))
    assert not reconcile(city.plan(env.data['frames']),CityAdapter(scene).bindings(city.building_id))
    generator=EnvironmentGenerator();generator.seed(env,plan);assert generator.generate(env).hash==plan.hash
    groups=[{p['design_id'] for p in city.data['placements'].values() if p['owner_id']==v} for v in env.data['villages']]
    assert len(groups)==3 and all(len(g)==1 for g in groups) and len(set.union(*groups))==3
    assert len([g for g in env.data['grounds'].values() if g['kind']=='LINK'])==2
    result={'passed':True,'raw_exact':True,'source_preserved':True,'independent_copy':True,'references_and_ownership':True,'villages':3,'placements':6,'terrain_generated':generator.metrics['terrain_generated'],'scatter_generated':generator.metrics['scatter_generated']}
    (OUT/'reopen.json').write_text(json.dumps(result,indent=2),encoding='utf8')
print(json.dumps(result),flush=True)
building_creator.unregister()
