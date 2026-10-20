"""Actual modal per-window replacement and footprint icons in an isolated Blender."""
from pathlib import Path
import sys,time
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.blender.property_groups.settings import synchronize
from building_creator.blender.architecture_ui import footprint_items
from building_creator.profiles.authoring import create_blueprint
from building_creator.operators import jobs

building_creator.register()
try:
    assert len(footprint_items(None,None))==4
    scene=bpy.context.scene
    with runtime.MutationGuard():
        bp,plan,_=runtime.service(scene).generate(create_blueprint(parameters={
            'building.style':'SEOUL_LOWRISE','building.archetype':'L','building.floor_count':2}))
    synchronize(scene.bc_settings,bp)
    obj=next(o for o in scene.objects if o.get('bc_semantic')=='OPENING.WINDOW.SLIDING')
    for other in scene.objects:other.select_set(False)
    obj.select_set(True);scene.view_layers[0].objects.active=obj
    cid=obj['bc_component_id'];before=bp.to_dict()['components'][cid]
    assert bpy.ops.building_creator.kit_window(module='LATTICE')=={'RUNNING_MODAL'}
    op=next(iter(jobs._active));start=time.monotonic()
    while jobs.generation_running():
        op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer))
        assert time.monotonic()-start<120
        time.sleep(.001)
    assert runtime.monitor.recent()[0]['state']=='SUCCESS',runtime.monitor.recent()[0]
    bp=load_blueprint(bp.building_id);plan=load_plan(bp.building_id)
    after=bp.to_dict()['components'][cid]
    assert after['parameters']['module']=='LATTICE'
    assert after['state']['override']=='OVERRIDDEN'
    assert before['transform']==after['transform']
    assert before['parameters']['facade_rect']==after['parameters']['facade_rect']
    assert runtime.service(scene).health(bp,plan)==[]
    with runtime.MutationGuard():
        bp,plan,_=runtime.service(scene).generate(bp.edited(lambda d:d['parameters'].update({
            'building.floor_count':3})),plan)
    assert bp.to_dict()['components'][cid]==after
    assert runtime.service(scene).health(bp,plan)==[]
    print('PASS: four footprint icons, modal single-window replacement, retained override after floor edit')
finally:
    building_creator.unregister()
