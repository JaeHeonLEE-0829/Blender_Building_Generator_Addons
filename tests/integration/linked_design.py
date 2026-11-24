"""Load the private acceptance file; exercise shared design/plot atomic updates."""
from pathlib import Path
import sys,json,traceback
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.city import load_city,source_scene
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.blender.environment_runtime import update_design_steps
from building_creator.application.services.building import BuildingService
from building_creator.application.services.transaction import TransactionFailure
from building_creator.validation.reconciliation import reconcile
from building_creator.core.city import footprint,corners
building_creator.register()
scene=bpy.data.scenes['BC Environment Hillside Acceptance'];bpy.context.window.scene=scene
pid=next(iter(load_city(scene).data['placements']));p=load_city(scene).data['placements'][pid];bid=p['design_id']
checks=[]
def state():
    return (load_blueprint(bid).hash,load_plan(bid).hash,
            scene.get('bc_environment_document'),scene.get('bc_environment_plan'),scene.get('bc_city_document'),
            EnvironmentAdapter(scene).snapshot_signature(load_environment(scene).building_id),
            BlenderExecutionAdapter(source_scene(bid)).snapshot_signature(bid))
def run(width,mode='SUCCESS'):
    bp=load_blueprint(bid);previous=load_plan(bid)
    desired=bp.edited(lambda d:d['parameters'].update({'site.width':width}))
    target,plan,_=BuildingService(None,runtime.diagnostics()).prepare(desired,previous)
    task=runtime.monitor.begin(runtime.diagnostics().operation(bid),'Linked design regression',runtime.diagnostics())
    adapter=BlenderExecutionAdapter(source_scene(bid))
    applied=[];base=adapter.apply
    def apply(change,context):
        base(change,context);applied.append(change.component_id)
        if mode=='FAIL':raise RuntimeError('Injected source mutation failure')
        if mode=='CANCEL':task.request_cancel()
    adapter.apply=apply
    with ThreadPoolExecutor(max_workers=1) as pool,runtime.MutationGuard():
        steps=update_design_steps(adapter,bp,target,previous,plan,pool,task,task.context)
        while True:
            try:next(steps)
            except StopIteration as done:
                assert done.value;break
    task.finish('SUCCESS');return applied
try:
    width=load_blueprint(bid).to_dict()['parameters']['site.width']
    before=state();site_id=p['site_id'];oldsite=load_environment(scene).data['sites'][site_id]
    for mode in ('FAIL','CANCEL'):
        try:run(width+.5,mode);raise AssertionError('Expected transaction failure')
        except TransactionFailure as e:assert e.receipt['rollback']['succeeded'],e.receipt
        assert state()==before,mode+' did not restore both documents and objects'
        checks.append(mode+' restores building and environment')
    try:run(95);raise AssertionError('Expected occupancy conflict')
    except ValueError:pass
    assert state()==before;checks.append('overlap/outside blocks source mutation')
    run(width+.5)
    city=load_city(scene);env=load_environment(scene);site=env.data['sites'][site_id]
    assert city.data['placements'][pid]==p
    assert site['height']==oldsite['height'] and site['polygon']!=oldsite['polygon']
    expected=[list(v[:2]) for v in corners({**p,'clearance':0},footprint(load_blueprint(bid).to_dict()['parameters']),extra=3.)]
    assert site['polygon']==expected
    assert not reconcile(load_environment_plan(scene),EnvironmentAdapter(scene).bindings(env.building_id))
    assert not reconcile(load_plan(bid),BlenderExecutionAdapter(source_scene(bid)).bindings(bid))
    checks.append('source resize preserves placement, yaw, site identity and height; updates plot and access')
    from building_creator.application.services.city import CityService
    from building_creator.blender.adapters.city import CityAdapter
    assert not CityService(CityAdapter(scene),runtime.diagnostics()).health(city)
    checks.append('city and environment reconcile after shared resize')
    (ROOT/'.local/environment-v1/linked-design.json').write_text(json.dumps({'passed':True,'checks':checks},indent=2))
    print('LINKED_DESIGN_PASS',checks,flush=True)
finally:building_creator.unregister()
