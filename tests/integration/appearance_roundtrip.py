"""Object material bindings: real save/reopen, collection instances and rollback."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from building_creator.blender.adapters.city import load_city,source_scene
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,load_blueprint,load_plan
from building_creator.blender.observation import mesh_signature
from building_creator.application.services.appearance import prepare_values
from building_creator.application.services.transaction import BuildingTransaction,TransactionFailure
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.validation.reconciliation import reconcile

building_creator.register()
out=Path(sys.argv[sys.argv.index('--')+1]).resolve()
city_scene=next(s for s in bpy.data.scenes if s.get('bc_environment_document'))
city=load_city(city_scene)
environment_before=city_scene.get('bc_environment_document'),city_scene.get('bc_environment_plan'),city_scene.get('bc_city_document')
report_path=out.with_suffix('.json')
saved=json.loads(report_path.read_text()) if '--read' in sys.argv else None
bid=saved['design_id'] if saved else max(city.data['designs'],key=lambda did:len(load_plan(did).components))
scene=source_scene(bid);bpy.context.window.scene=scene
adapter=BlenderExecutionAdapter(scene);diag=Diagnostics();bp=load_blueprint(bid);previous=load_plan(bid)

def shape_state():
    return {o['bc_component_id']:mesh_signature(o.data) for o in adapter.objects(bid) if o.type=='MESH'}

def slot_state():
    return {o['bc_component_id']:[(s.link,s.material.get('bc_material_key') if s.material else None) for s in o.material_slots]
            for o in adapter.objects(bid) if o.type=='MESH'}

before_shapes=shape_state()
assert not reconcile(previous,adapter.bindings(bid))
if saved:
    assert bp.hash==saved['blueprint_hash'] and previous.hash==saved['plan_hash']
    assert before_shapes==saved['geometry']
    assert slot_state()=={k:[tuple(v) for v in row] for k,row in saved['bindings'].items()}
    signature=adapter.snapshot_signature(bid);materials=slot_state()
    target,plan,changes=prepare_values(bp,previous,{'material.color':[.14,.47,.2,1]})
    apply=adapter.apply
    def fail_after_binding(change,context):
        apply(change,context)
        if slot_state()!=materials:raise RuntimeError('Injected failure after object material replacement')
    adapter.apply=fail_after_binding
    try:
        BuildingTransaction(adapter,diag).execute(target,previous,plan,changes,diag.operation(bid))
        raise AssertionError('Expected a binding failure')
    except TransactionFailure as error:assert error.receipt['rollback']['succeeded'],error.receipt
    assert adapter.snapshot_signature(bid)==signature and slot_state()==materials
    assert not reconcile(previous,adapter.bindings(bid))
    print('APPEARANCE_REOPEN_PASS',bid,len(previous.components),'exact geometry, bindings and rollback',flush=True)
else:
    target,plan,changes=prepare_values(bp,previous,{'material.color':[.81,.27,.15,1]})
    meshes={o['bc_component_id']:o.data.as_pointer() for o in adapter.objects(bid) if o.type=='MESH'}
    BuildingTransaction(adapter,diag).execute(target,previous,plan,changes,diag.operation(bid))
    assert before_shapes==shape_state()
    assert meshes=={o['bc_component_id']:o.data.as_pointer() for o in adapter.objects(bid) if o.type=='MESH'}
    assert not reconcile(plan,adapter.bindings(bid))
    assert any(link=='OBJECT' for slots in slot_state().values() for link,_ in slots)
    assert all(o.instance_collection is not None for o in city_scene.objects if o.get('bc_city_placement_id'))
    report={'design_id':bid,'blueprint_hash':target.hash,'plan_hash':plan.hash,
            'geometry':shape_state(),'bindings':slot_state(),'same_mesh_datablocks':True}
    report_path.write_text(json.dumps(report,indent=2))
    bpy.ops.wm.save_as_mainfile(filepath=str(out))
    print('APPEARANCE_SAVE_PASS',bid,len(plan.components),flush=True)
assert environment_before==(city_scene.get('bc_environment_document'),city_scene.get('bc_environment_plan'),city_scene.get('bc_city_document'))
building_creator.unregister()
