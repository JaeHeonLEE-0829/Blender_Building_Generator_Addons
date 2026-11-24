"""Fresh-process reopening of the native two-village fixture."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,CityAdapter
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.validation.reconciliation import reconcile
building_creator.register()
scene=next(s for s in bpy.data.scenes if s.get('bc_environment_document'))
bpy.context.window.scene=scene
env=load_environment(scene);city=load_city(scene);plan=load_environment_plan(scene)
expected=json.loads((Path(bpy.data.filepath).parent/'authority.json').read_text(encoding='utf8'))
assert env.hash==expected['environment'] and city.hash==expected['city']
generator=EnvironmentGenerator();generator.seed(env,plan)
assert generator.generate(env).hash==plan.hash
assert not reconcile(plan,EnvironmentAdapter(scene).bindings(env.building_id))
assert not reconcile(city.plan(env.data['frames']),CityAdapter(scene).bindings(city.building_id))
assert len(env.data['villages'])==2 and len(city.data['placements'])==6
result={'passed':True,'environment':env.hash,'city':city.hash,'villages':2,'placements':6,
 'terrain_regenerated':generator.metrics['terrain_generated'],'scatter_regenerated':generator.metrics['scatter_generated']}
(Path(bpy.data.filepath).parent/'reopen.json').write_text(json.dumps(result,indent=2),encoding='utf8')
print(json.dumps(result));building_creator.unregister()
