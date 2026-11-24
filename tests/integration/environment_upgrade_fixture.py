"""Explicit kit upgrade in a private fixture; never retag realized user objects."""
from pathlib import Path
import sys,json,time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(Path(__file__).resolve().parent)]
import bpy,building_creator
from performance_support import source_hash
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.validation.reconciliation import reconcile
frozen_source=source_hash();building_creator.register()
scene=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=scene
before=load_environment(scene);old_plan=load_environment_plan(scene);city=scene.get('bc_city_document')
scene.bc_environment.expression=before.data['expression'];start=time.perf_counter()
assert bpy.ops.building_creator.environment(action='EXPRESSION')=={'FINISHED'}
after=load_environment(scene);plan=load_environment_plan(scene)
assert after.data['resource_version']==4 and scene.get('bc_city_document')==city
assert set(old_plan.by_id)==set(plan.by_id)
def shapes(p):
    return {c.component_id:{k:v for k,v in c.payload['geometry'].items() if k not in ('material_version','resource_version')}
            for c in p.components}
assert shapes(old_plan)==shapes(plan),'Lighting upgrade changed geometry or distribution'
assert not reconcile(plan,EnvironmentAdapter(scene).bindings(after.building_id))
out=Path(sys.argv[sys.argv.index('--')+1]).resolve()
bpy.ops.wm.save_as_mainfile(filepath=str(out))
assert frozen_source==source_hash(),'Runtime changed during fixture upgrade'
report={'source_sha256':frozen_source,'resource_version':4,'upgrade_seconds':time.perf_counter()-start,
        'buildings':len(load_city(scene).data['placements']),'same_geometry_and_ids':True,'same_city':True,
        'plant_instances':sum(sum(len(v) for v in c.payload['geometry'].get('groups',{}).values()) for c in plan.components)}
out.with_suffix('.json').write_text(json.dumps(report,indent=2));print('UPGRADE_FIXTURE',report,flush=True)
building_creator.unregister()
