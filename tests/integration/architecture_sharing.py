"""Measure shared kit meshes and the existing transaction update paths."""
from pathlib import Path
import sys,json,time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy
from building_creator.profiles.authoring import create_blueprint
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,object_facts
from building_creator.core.values import digest
OUT=Path(sys.argv[sys.argv.index('--')+1])
report={'passed':False,'measurements':[]}
try:
    scene=bpy.data.scenes.new('Kit mesh sharing')
    service=BuildingService(BlenderExecutionAdapter(scene),Diagnostics())
    bp=create_blueprint(parameters={'building.style':'SEOUL_LOWRISE','building.archetype':'U'})
    t=time.perf_counter();bp,plan,_=service.generate(bp)
    objects=[o for o in scene.objects if o.type=='MESH']
    report['measurements'].append({'case':'detailed_generate','seconds':time.perf_counter()-t,
        'objects':len(objects),'mesh_datablocks':len({o.data.as_pointer() for o in objects})})
    assert len({o.data.as_pointer() for o in objects})<len(objects)*.7
    assert service.health(bp,plan)==[]
    for label,params in (
        ('material',{'material.color':[.24,.29,.35,1]}),
        ('window_module',{'architecture.window_module':'LATTICE'}),
        ('floor_count',{'building.floor_count':5})):
        old_plan=plan
        t=time.perf_counter()
        candidate,new_plan,changes=service.prepare(bp.edited(lambda d:d['parameters'].update(params)),plan)
        planning=time.perf_counter()-t;t=time.perf_counter()
        from building_creator.application.services.transaction import BuildingTransaction
        BuildingTransaction(service.adapter,service.diagnostics).execute(
            candidate,plan,new_plan,changes,service.diagnostics.operation(bp.building_id))
        report['measurements'].append({'case':label,'prepare_s':planning,'transaction_s':time.perf_counter()-t,
                                      'changed':len(changes.changes),'components':len(new_plan.components)})
        if label=='material':
            assert all(c.payload['geometry']['vertices']==new_plan.by_id[c.component_id].payload['geometry']['vertices']
                       for c in old_plan.components)
        if label=='window_module':
            assert all(c.after.payload['component']['component_type']=='OPENING' for c in changes.changes)
        bp,plan=candidate,new_plan
        assert service.health(bp,plan)==[]
    # Shared data must not leak accepted edits into another occurrence.
    obj=next(o for o in scene.objects if o.type=='MESH' and o.data.users>1)
    other=next(o for o in scene.objects if o!=obj and o.data==obj.data)
    before=digest(object_facts(other))
    obj.data=obj.data.copy();obj.data.vertices[0].co.x+=.01
    from building_creator.blender.adapters.editing import resolve_edit
    bp,plan=resolve_edit(scene,obj,bp,plan,'ACCEPT',service.diagnostics)
    assert before==digest(object_facts(other))
    assert service.health(bp,plan)==[]
    block_scene=bpy.data.scenes.new('Kit blockout')
    service=BuildingService(BlenderExecutionAdapter(block_scene),Diagnostics())
    source=create_blueprint(parameters={'building.style':'SEOUL_LOWRISE','building.archetype':'U',
                                       'architecture.detail':'BLOCKOUT'})
    t=time.perf_counter();bp,plan,_=service.generate(source)
    report['measurements'].append({'case':'blockout_generate','seconds':time.perf_counter()-t,
                                  'components':len(plan.components)})
    assert service.health(bp,plan)==[]
    report['passed']=True
except Exception:
    import traceback
    report['error']=traceback.format_exc()
finally:
    (OUT/'sharing-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))
if not report['passed']:raise SystemExit(1)
