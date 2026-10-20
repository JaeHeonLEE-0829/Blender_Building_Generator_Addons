"""Measured scales only: 64 repeated instances and 24 placements across 3 designs."""
from pathlib import Path
import sys
import time
import json
import statistics
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
import building_creator
from building_creator.blender import runtime,city_catalog
from building_creator.blender.adapters.city import CityAdapter,load_city,source_collection,roots
from building_creator.application.services.city import CityService
from building_creator.operators.city_jobs import commit_city
from building_creator.core.city import CityDocument,placement,footprint,snap,collisions
from building_creator.profiles.authoring import create_blueprint

OUT=Path(sys.argv[sys.argv.index('--')+1]).resolve(); OUT.mkdir(parents=True,exist_ok=True)
building_creator.register()
same=bpy.context.scene; same.name='64 instances - one design'
for o in list(same.objects): bpy.data.objects.remove(o,do_unlink=True)
mixed=bpy.data.scenes.new('24 instances - three designs')
designs=[]; source_times=[]
for i,(profile,floors) in enumerate((('APARTMENT',5),('HOUSE',2),('FACTORY',2))):
    scene=same if i==0 else mixed
    bpy.context.window.scene=scene
    start=time.perf_counter()
    with runtime.MutationGuard():
        bp,plan,_=runtime.service(scene).generate(create_blueprint(profile,parameters={
            'building.floor_count':floors,'vegetation.count':0,'facade.bays':4}))
    source_times.append({'profile':profile,'seconds':time.perf_counter()-start,
                         'components':len(plan.components)})
    doc=load_city(scene) or CityDocument()
    desired=doc.edited(lambda d:d['designs'].update({
        bp.building_id:{'design_id':bp.building_id,'name':profile}}))
    commit_city(scene,load_city(scene),desired)
    designs.append((bp.building_id,footprint(bp.to_dict()['parameters'])))
old=load_city(mixed)
commit_city(mixed,old,old.edited(lambda d:d['designs'].update({
    designs[0][0]:{'design_id':designs[0][0],'name':'APARTMENT'}})))


def benchmark(scene,count,design_list):
    bpy.context.window.scene=scene
    timings=[]; meshes_before=len(bpy.data.meshes)
    for i in range(count):
        did=design_list[i%len(design_list)][0]
        start=time.perf_counter()
        result=bpy.ops.building_creator.city_change(action='PLACE',design_id=did,
            position=((i%8)*38,(i//8)*38,0),yaw=0,clearance=.5)
        timings.append((time.perf_counter()-start)*1000)
        assert result=={'FINISHED'}
    assert len(bpy.data.meshes)==meshes_before
    city=load_city(scene)
    assert CityService(CityAdapter(scene),runtime.diagnostics()).health(city)==[]
    info=dict(design_list); p=placement(design_list[0][0])
    motion=[]
    for i in range(500):
        p['position']=[(i%40)*3,(i//40)*3,0]
        start=time.perf_counter()
        candidate=snap(p,info[p['design_id']],city.data['placements'],info)
        collisions(candidate,info[p['design_id']],city.data['placements'],info)
        motion.append((time.perf_counter()-start)*1000)
    return {'placements':count,'designs':len(design_list),
            'placement_total_s':sum(timings)/1000,'placement_mean_ms':statistics.mean(timings),
            'placement_p95_ms':sorted(timings)[int(.95*(count-1))],
            'placement_max_ms':max(timings),'preview_math_mean_ms':statistics.mean(motion),
            'preview_math_p95_ms':sorted(motion)[474],'new_mesh_datablocks':len(bpy.data.meshes)-meshes_before,
            'instance_objects':len(roots(scene))}


report={'blender':bpy.app.version_string,'threads':2,'source_preparation':source_times,
        'same_design':benchmark(same,64,designs[:1]),'mixed_designs':benchmark(mixed,24,designs),
        'scope':'Background operator transactions; preview timings cover snap/collision math, not GPU FPS or raycasts.'}
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'city-performance.blend'))
(OUT/'performance.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report),flush=True)
building_creator.unregister()
