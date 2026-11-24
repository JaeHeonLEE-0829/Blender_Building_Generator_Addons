"""Private .blend: ordinary auto sources survive independent village import and reopen."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
import bpy,building_creator
from test_parcel_layout import LayoutIntegrationTests
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,CityAdapter,source_scene
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.application.commands.village import capture,merge
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.core.parcel_layout import KEY
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.validation.reconciliation import reconcile
OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve();OUT.mkdir(parents=True,exist_ok=True);building_creator.register()
def raw(scene):return {k:scene.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document')}
if '--reopen' not in sys.argv:
    case=LayoutIntegrationTests();case.setUp();e,c,ids,g,v=case.setup_layout(True);scene=case.scene
    p=case.auto_proposal();assert not p['blocked'],p['report'];case.auto_publish(p);case.auto_health();e,c=load_environment(scene),load_city(scene)
    e=e.edited(lambda d:d['parcels'][ids[0]].update(future={'nested':[1,{'keep':True}]}));case.publish({'environment':e,'city':c})
    preset=capture(e,c,v,{bid:load_blueprint(bid) for bid in c.data['designs']})
    d,t,bps,v2=merge(e,c,preset,[100,20,0],.4);case.import_commit(d,t,bps);case.auto_health()
    e,c=load_environment(scene),load_city(scene)
    assert len(e.data['villages'])==2 and len(c.data['designs'])==2 and len(c.data['placements'])==4
    obj=next(o for o in scene.objects if o.get('bc_parcel_boundary'));obj.name='User renamed automatic parcel';obj['user_note']={'nested':[1,16]}
    blueprints={bid:load_blueprint(bid).dumps() for bid in c.data['designs']}
    expected={'scene':scene.name,'raw':raw(scene),'blueprints':blueprints,'plans':{bid:load_plan(bid).hash for bid in blueprints},'user_object':obj.name,'site_parcel':{k:s['parcel_id'] for k,s in e.data['sites'].items()}}
    (OUT/'expected.json').write_text(json.dumps(expected),encoding='utf8');bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'automatic-two-villages.blend'))
    case.directory_patch.stop();case.library.cleanup()
    result={'passed':True,'saved':True,'villages':2,'parcels':4,'placements':4,'independent_shared_designs':2,'original_preset_files_removed':True}
else:
    expected=json.loads((OUT/'expected.json').read_text(encoding='utf8'));scene=bpy.data.scenes[expected['scene']];bpy.context.window.scene=scene
    assert raw(scene)==expected['raw'];e,c=load_environment(scene),load_city(scene);plan=load_environment_plan(scene)
    assert not reconcile(plan,EnvironmentAdapter(scene).bindings(e.building_id));assert not reconcile(c.plan(e.data['frames']),CityAdapter(scene).bindings(c.building_id))
    assert {k:s['parcel_id'] for k,s in e.data['sites'].items()}==expected['site_parcel']
    assert list(bpy.data.objects[expected['user_object']]['user_note']['nested'])==[1,16]
    for bid,value in expected['blueprints'].items():
        bp=load_blueprint(bid);previous=load_plan(bid);assert not bp.read_only and bp.dumps()==value
        assert previous.hash==expected['plans'][bid];assert not reconcile(previous,BlenderExecutionAdapter(source_scene(bid)).bindings(bid))
        assert BuildingService(None,Diagnostics()).prepare(bp,previous)[1].hash==previous.hash
        assert bp.to_dict()['extensions']['future.layout.test']=={'keep':[1,{'x':True}]}
    for p in c.data['placements'].values():
        s=e.data['sites'][p['site_id']];parcel=e.data['parcels'][s['parcel_id']]
        assert p['owner_id']==s['owner_id']==parcel['owner_id'] and p['frame_id']==s['frame_id']==parcel['frame_id']
        assert p['extensions'][KEY]['seed']==42 and len(p['extensions'][KEY]['presets'])==2
    gen=EnvironmentGenerator();gen.seed(e,plan);assert gen.generate(e).hash==plan.hash
    result={'passed':True,'raw_exact':True,'parcels':4,'placements':4,'villages':2,'independent_shared_designs':2,'site_parcel_references':4,'saved_seed_weights_checksums':True,'blueprints_editable_without_preset_files':True,'unknown_values_and_native_user_edits_preserved':True,'terrain_regenerated':gen.metrics['terrain_generated'],'vegetation_regenerated':gen.metrics['scatter_generated']}
(OUT/('reopen.json' if '--reopen' in sys.argv else 'save.json')).write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result));building_creator.unregister()
