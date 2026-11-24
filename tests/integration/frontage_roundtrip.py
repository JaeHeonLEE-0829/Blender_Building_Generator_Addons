"""Private file: frontage refs, occupied manual parcels and independent rotated import."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy,building_creator
from test_road_frontage import FrontageIntegrationTests
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,CityAdapter
from building_creator.blender.adapters.execution import load_blueprint
from building_creator.blender.parcel_runtime import proposal
from building_creator.application.commands.village import capture,merge
from building_creator.core.road_frontage import KEY
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.validation.reconciliation import reconcile
OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve();OUT.mkdir(parents=True,exist_ok=True);building_creator.register()
def raw(s):return {k:s.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')}
if '--reopen' not in sys.argv:
    case=FrontageIntegrationTests();case.setUp();scene=case.scene;e,c,r,road,v=case.setup_frontage();bp=case.design();p=proposal(scene);assert not p['blocked'];case.publish(p)
    first=p['report'][0]['parcel_id'];scene.bc_environment.use_parcel=True;scene.bc_environment.parcel_selection_id=first
    assert bpy.ops.building_creator.city_change(action='PLACE',design_id=bp.building_id,position=(-7,10,0),yaw=0)=={'FINISHED'}
    e,c=load_environment(scene),load_city(scene)
    e=e.edited(lambda d:(d['parcels'][first].update(future={'unknown':[1,True,{'keep':8}]}),d['parcels'][first]['extensions'][KEY].update(future={'keep':[13,15]})))
    case.publish({'environment':e,'city':c});preset=capture(e,c,v,{bp.building_id:load_blueprint(bp.building_id)})
    d,t,bps,v2=merge(e,c,preset,[100,20,0],.4);case.import_commit(d,t,bps)
    obj=next(o for o in scene.objects if o.get('bc_parcel_boundary'));obj.name='User renamed frontage';obj['user_note']={'keep':[1,5]}
    expected={'scene':scene.name,'raw':raw(scene),'point_ids':{k:p['point_ids'] for k,p in load_environment(scene).data['parcels'].items()},'user_object':obj.name,'note':{'keep':[1,5]}}
    (OUT/'expected.json').write_text(json.dumps(expected),encoding='utf8');bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'frontage-two-villages.blend'))
    result={'passed':True,'saved':True,'villages':2,'parcels':4,'placements':2}
else:
    expected=json.loads((OUT/'expected.json').read_text(encoding='utf8'));scene=bpy.data.scenes[expected['scene']];bpy.context.window.scene=scene
    assert raw(scene)==expected['raw'];e,c=load_environment(scene),load_city(scene);plan=load_environment_plan(scene)
    assert not reconcile(plan,EnvironmentAdapter(scene).bindings(e.building_id));assert not reconcile(c.plan(e.data['frames']),CityAdapter(scene).bindings(c.building_id))
    assert {k:p['point_ids'] for k,p in e.data['parcels'].items()}==expected['point_ids']
    assert list(bpy.data.objects[expected['user_object']]['user_note']['keep'])==[1,5]
    used=[s for s in e.data['sites'].values() if s.get('parcel_id')];assert len(used)==2
    for s in used:
        p=e.data['parcels'][s['parcel_id']];road=e.data['roads'][p['extensions'][KEY]['road_id']]
        assert all(s[k]==p[k]==road[k] for k in ('ground_id','owner_id','frame_id'))
        assert p['future']=={'unknown':[1,True,{'keep':8}]} and p['extensions'][KEY]['future']=={'keep':[13,15]}
    assert len({p['extensions'][KEY]['road_id'] for p in e.data['parcels'].values()})==2
    assert len({p['design_id'] for p in c.data['placements'].values()})==2
    gen=EnvironmentGenerator();gen.seed(e,plan);assert gen.generate(e).hash==plan.hash
    result={'passed':True,'raw_exact':True,'parcels':4,'placements':2,'villages':2,'site_parcel_references':2,'road_references_remapped':True,'unknown_data_and_native_user_note_preserved':True,'independent_designs':True,'terrain_generated':gen.metrics['terrain_generated'],'scatter_generated':gen.metrics['scatter_generated']}
(OUT/('reopen.json' if '--reopen' in sys.argv else 'save.json')).write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result));building_creator.unregister()
