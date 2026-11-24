"""Cross-owner shared points in distinct frames survive a fresh process."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy,building_creator
from test_regions import RegionIntegrationTests
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,CityAdapter
from building_creator.validation.reconciliation import reconcile
from building_creator.core.regions import world
building_creator.register();OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve();OUT.mkdir(exist_ok=True,parents=True)
keys=('bc_environment_document','bc_city_document','bc_environment_plan')
if '--reopen' not in sys.argv:
    case=RegionIntegrationTests();case.setUp();case.test_region_shared_cross_owner_requires_explicit_neighbors_and_reports_both();scene=case.scene
    expected={'scene':scene.name,'raw':{k:scene.get(k) for k in keys}}
    (OUT/'expected.json').write_text(json.dumps(expected),encoding='utf8')
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'shared-owners.blend'))
    result={'passed':True,'saved':True}
else:
    expected=json.loads((OUT/'expected.json').read_text(encoding='utf8'));scene=bpy.data.scenes[expected['scene']];bpy.context.window.scene=scene
    assert expected['raw']=={k:scene.get(k) for k in keys}
    env,city,plan=load_environment(scene),load_city(scene),load_environment_plan(scene)
    assert len(env.data['villages'])==2 and len(env.data['region_junctions'])==1
    members=next(iter(env.data['region_junctions'].values()))['members']
    assert len({env.data['regions'][r]['owner_id'] for r,p in members})==2
    assert all(world(env.data,*m)==[1,-15] for m in members)
    assert not reconcile(plan,EnvironmentAdapter(scene).bindings(env.building_id))
    assert not reconcile(city.plan(env.data['frames']),CityAdapter(scene).bindings(city.building_id))
    result={'passed':True,'raw_exact':True,'cross_owner_ids_and_references_preserved':True,'two_distinct_frames':True,'world_coordinates':[1,-15]}
(OUT/('reopen.json' if '--reopen' in sys.argv else 'save.json')).write_text(json.dumps(result,indent=2),encoding='utf8')
print(json.dumps(result));building_creator.unregister()
