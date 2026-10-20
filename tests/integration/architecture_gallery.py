"""Isolated Blender verification and render evidence.

blender --background --factory-startup --python architecture_gallery.py -- OUT
Launched through Blender MCP for the acceptance run. Never opens a user file.
"""
from pathlib import Path
import sys
import json
import time
import math
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
from mathutils import Vector
import building_creator
from building_creator.profiles.authoring import create_blueprint
from building_creator.profiles.architecture import STYLES
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.transaction import TransactionFailure
from building_creator.application.commands.designs import capture_preset,validate_preset
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,load_blueprint,load_plan
from building_creator.blender.property_groups.settings import synchronize,parameter_values
from building_creator.blender import runtime
from building_creator.operators import jobs

OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve()
OUT.mkdir(parents=True,exist_ok=True)
report={'passed':False,'blender':bpy.app.version_string,'measurements':[],'checks':[]}


def record():
    (OUT/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')


def material(name,color):
    mat=bpy.data.materials.new(name); mat.use_nodes=True
    node=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    node.inputs['Base Color'].default_value=(*color,1)
    node.inputs['Roughness'].default_value=.78
    mat.diffuse_color=(*color,1)
    return mat


def camera(scene,eye,target,scale):
    data=bpy.data.cameras.new('QA camera'); obj=bpy.data.objects.new('QA camera',data)
    scene.collection.objects.link(obj);obj.location=eye
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
    data.type='ORTHO';data.ortho_scale=scale;scene.camera=obj


def stage(scene,eye,target,scale):
    camera(scene,eye,target,scale)
    scene.render.engine='CYCLES';scene.cycles.samples=16
    scene.render.threads_mode='FIXED';scene.render.threads=6
    scene.cycles.use_denoising=True
    scene.render.resolution_x=1500;scene.render.resolution_y=1050;scene.render.resolution_percentage=100
    scene.world=bpy.data.worlds.new('QA World');scene.world.use_nodes=True
    node=next(n for n in scene.world.node_tree.nodes if n.type=='BACKGROUND')
    node.inputs['Color'].default_value=(.65,.68,.72,1);node.inputs['Strength'].default_value=.7
    light=bpy.data.lights.new('QA Sun','SUN');light.energy=2.2;light.angle=.15
    obj=bpy.data.objects.new('QA Sun',light);scene.collection.objects.link(obj)
    obj.rotation_euler=(.45,-.55,-.45)
    mesh=bpy.data.meshes.new('Ground')
    mesh.from_pydata([[-100,-100,-.36],[100,-100,-.36],[100,120,-.36],[-100,120,-.36]],[],[[0,1,2,3]])
    obj=bpy.data.objects.new('QA Ground',mesh);scene.collection.objects.link(obj)
    mesh.materials.append(material('Ground',(.31,.33,.34)))
    scene.render.image_settings.file_format='PNG'


def render(scene,name,gray=False):
    scene.view_layers[0].material_override=clay if gray else None
    scene.render.filepath=str(OUT/(name+'.png'))
    bpy.ops.render.render(write_still=True,scene=scene.name)
    report.setdefault('renders',[]).append(name+'.png');record()


def instance(scene,collection,name,position,angle=0):
    obj=bpy.data.objects.new(name,None);obj.instance_type='COLLECTION';obj.instance_collection=collection
    scene.collection.objects.link(obj);obj.location=position;obj.rotation_euler.z=angle
    return obj


def drain():
    op=next(iter(jobs._active));start=time.monotonic()
    while jobs.generation_running():
        op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer))
        if time.monotonic()-start>120: raise AssertionError('UI job timed out')
        time.sleep(.001)
    assert runtime.monitor.recent()[0]['state']=='SUCCESS',runtime.monitor.recent()[0]


def test_update(scene,bp,plan):
    service=BuildingService(BlenderExecutionAdapter(scene),Diagnostics())
    adapter=service.adapter
    for label,delta in [('material',{'material.color':[.42,.43,.44,1]}),
                        ('window_module',{'architecture.window_module':'LATTICE'}),
                        ('floor_count',{'building.floor_count':bp.to_dict()['parameters']['building.floor_count']+1})]:
        t=time.perf_counter()
        candidate,newplan,changes=service.prepare(bp.edited(lambda d:d['parameters'].update(delta)),plan)
        prepare=time.perf_counter()-t
        from building_creator.application.services.transaction import BuildingTransaction
        t=time.perf_counter()
        receipt=BuildingTransaction(adapter,service.diagnostics).execute(candidate,plan,newplan,changes,service.diagnostics.operation(bp.building_id))
        elapsed=time.perf_counter()-t
        assert receipt['outcome']=='SUCCESS'
        report['measurements'].append({'case':'update_'+label,'components':len(newplan.components),
                                      'changed':len(changes.changes),'prepare_s':prepare,'transaction_s':elapsed})
        assert service.health(candidate,newplan)==[]
        bp,plan=candidate,newplan
    signature=adapter.snapshot_signature(bp.building_id)
    edited=bp.edited(lambda d:d['parameters'].update({'material.color':[.6,.3,.2,1]}))
    count=[0]; original_apply=adapter.apply
    def count_apply(change,context):
        original_apply(change,context);count[0]+=1
    adapter.apply=count_apply
    try: service.generate(edited,plan,cancelled=lambda:count[0]>=3)
    except TransactionFailure as exc:
        assert exc.receipt['outcome']=='CANCELLED',str(exc)
    else: raise AssertionError('Cancellation was ignored')
    adapter.apply=original_apply
    assert count[0]==3
    assert signature==adapter.snapshot_signature(bp.building_id)
    report['checks'].append('cancel_restores_existing_building')
    def omit(change,context):
        if change.after and change.after.payload['component']['component_type']=='OPENING': return
        original_apply(change,context)
    adapter.apply=omit
    try:
        service.generate(bp.edited(lambda d:d['parameters'].update({'architecture.window_module':'DEEP'})),plan)
    except TransactionFailure: pass
    else: raise AssertionError('Silent partial failure not detected')
    adapter.apply=original_apply
    assert signature==adapter.snapshot_signature(bp.building_id)
    report['checks'].append('silent_partial_failure_reconciled_and_rolled_back')
    # Move a real window along the wall, accept it, then regenerate another floor.
    from building_creator.blender.adapters.editing import resolve_edit
    obj=next(o for o in scene.objects if o.get('bc_semantic')=='OPENING.WINDOW.SHOP')
    cid=obj['bc_component_id']
    obj.location+=obj.rotation_quaternion @ Vector((.06,0,0))
    scene.view_layers[0].update()
    bp,plan=resolve_edit(scene,obj,bp,plan,'ACCEPT',service.diagnostics)
    accepted=bp.to_dict()['components'][cid]
    bp,plan,_=service.generate(bp.edited(lambda d:d['parameters'].update({'building.floor_count':6})),plan)
    assert accepted==bp.to_dict()['components'][cid]
    assert service.health(bp,plan)==[]
    report['checks'].append('moved_window_opening_and_override_preserved')
    return bp,plan


try:
    building_creator.register()
    clay=material('QA uniform grey',(.52,.52,.52))
    collections=[];sources=[];hashes={}
    for row,key in enumerate(STYLES):
        for col,shape in enumerate(('RECTANGLE','L','U')):
            scene=bpy.data.scenes.new(key+' '+shape)
            service=BuildingService(BlenderExecutionAdapter(scene),Diagnostics())
            bp=create_blueprint(seed=41,parameters={'building.style':key,'building.archetype':shape})
            start=time.perf_counter()
            bp,plan,receipt=service.generate(bp)
            assert receipt['outcome']=='SUCCESS'
            elapsed=time.perf_counter()-start
            assert service.health(bp,plan)==[]
            assert validate_preset(capture_preset(bp,key)).hash==bp.hash
            synchronize(scene.bc_settings,bp)
            values=parameter_values(scene.bc_settings,bp.to_dict()['parameters'])
            assert all(bp.to_dict()['parameters'].get(k)==v for k,v in values.items()),'Settings roundtrip adds edits'
            assert all(not o.data.validate() for o in scene.objects if o.type=='MESH')
            report['measurements'].append({'case':key+' '+shape,'components':len(plan.components),
                                          'vertices':sum(len(c.payload['geometry'].get('vertices',[])) for c in plan.components),
                                          'generate_s':elapsed})
            hashes[bp.building_id]=bp.hash;sources.append((scene,bp,plan))
            collection=bpy.data.collections.new(key+' '+shape)
            scene.collection.children.link(collection)
            for obj in list(scene.collection.objects):
                collection.objects.link(obj);scene.collection.objects.unlink(obj)
            collections.append(collection)
            record()
    report['checks']+=['nine_realized_and_reconciled','preset_roundtrip','settings_roundtrip','mesh_validate']
    # Actual operators on an independent scene; this process has no user data.
    scene,bp,plan=sources[0];bpy.context.window.scene=scene
    root=next(o for o in scene.objects if o.get('bc_semantic')=='BUILDING.MASSING')
    root.select_set(True);scene.view_layers[0].objects.active=root
    settings=scene.bc_settings;settings.floors+=1
    assert bpy.ops.building_creator.generate(new_building=False)=={'RUNNING_MODAL'}
    drain()
    assert load_blueprint(bp.building_id).to_dict()['parameters']['building.floor_count']==5
    # Restore the comparison specimen through the same operator.
    settings.floors-=1;bpy.ops.building_creator.generate(new_building=False);drain()
    hashes[bp.building_id]=load_blueprint(bp.building_id).hash
    report['checks'].append('actual_modal_operator_apply')
    wall=next(o for o in scene.objects if o.get('bc_semantic')=='FACADE.REGION.RIGHT')
    root.select_set(False);wall.select_set(True);scene.view_layers[0].objects.active=wall
    assert bpy.ops.building_creator.kit_face(action='ENTRANCE')=={'FINISHED'}
    assert settings.entrance_facade=='right'
    synchronize(settings,load_blueprint(bp.building_id))
    report['checks'].append('visual_face_selection')
    # Keep performance/rollback edits away from comparison specimens.
    bench=bpy.data.scenes.new('Architecture benchmark')
    service=BuildingService(BlenderExecutionAdapter(bench),Diagnostics())
    bp,plan,_=service.generate(create_blueprint(parameters={'building.style':'SEOUL_LOWRISE','building.archetype':'U'}))
    bp,plan=test_update(bench,bp,plan)
    hashes[bp.building_id]=bp.hash
    report['benchmark_building_id']=bp.building_id
    gallery=bpy.data.scenes.new('QA 3 styles x 3 footprints')
    for index,collection in enumerate(collections):
        row,col=divmod(index,3)
        instance(gallery,collection,collection.name,((col-1)*26,row*26,0))
    stage(gallery,(72,-91,110),(0,25,7),112)
    render(gallery,'nine-grey',True)
    render(gallery,'nine-color',False)
    street=bpy.data.scenes.new('QA street')
    for index,collection in enumerate(collections):
        side=index//5; n=index%5
        instance(street,collection,collection.name,((n-2)*19,side*34,0),math.pi if side==0 else 0)
    stage(street,(69,-73,44),(0,14,5),94)
    render(street,'street-grey',True)
    render(street,'street-color')
    detail=bpy.data.scenes.new('QA inner corner')
    instance(detail,collections[-1],'Brutalist U',(0,0,0))
    stage(detail,(23,34,30),(0,1,10),38)
    render(detail,'u-corner-grey',True)
    stepped=bpy.data.scenes.new('QA setback and lower wing')
    service=BuildingService(BlenderExecutionAdapter(stepped),Diagnostics())
    bp,plan,receipt=service.generate(create_blueprint(parameters={
        'building.style':'CIVIC_BRUTALIST','building.archetype':'U',
        'architecture.wing_drop':2,'architecture.setback_floors':1,'architecture.setback':1}))
    assert service.health(bp,plan)==[]
    stage(stepped,(29,38,31),(0,0,8),34)
    render(stepped,'setback-grey',True)
    report['checks'].append('setback_lower_wing_realized')
    bpy.context.window.scene=gallery
    report['saved_hashes']=hashes
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'architecture-gallery.blend'))
    report['passed']=True;record()
    building_creator.unregister()
except Exception:
    import traceback
    report['error']=traceback.format_exc();record()
    raise
