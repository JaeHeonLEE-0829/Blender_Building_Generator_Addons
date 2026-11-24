"""Generate private 25/100/400-building fixtures through existing transactions.

Arguments after --: size building_count minimum_plant_instances output.blend
"""
from pathlib import Path
import sys,json,time,math
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from performance_support import source_hash
import bpy,building_creator
from building_creator.blender import runtime
from building_creator.profiles.authoring import create_blueprint
from building_creator.core.city import CityDocument,placement,footprint,corners
from building_creator.core.environment import EnvironmentDocument,conflicts
from building_creator.core.values import new_id
from building_creator.generators.environment import hillside,raw_height,EnvironmentGenerator
from building_creator.application.services.city import CityService
from building_creator.blender.adapters.city import CityAdapter
from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
from building_creator.application.services.environment_city import execute_steps

args=sys.argv[sys.argv.index('--')+1:];size=float(args[0]);count=int(args[1]);target=int(args[2]);out=Path(args[3]).resolve()
out.parent.mkdir(parents=True,exist_ok=True)
building_creator.register();scene=bpy.data.scenes.new('BC Environment Hillside Acceptance');bpy.context.window.scene=scene
start=time.perf_counter();frozen_source=source_hash();bps=[]
for style,form in (('TOKYO_SHOWA','RECTANGLE'),('SEOUL_LOWRISE','L'),('CIVIC_BRUTALIST','U')):
    bp,plan,_=runtime.service(scene).generate(create_blueprint('HOUSE',seed=42,parameters={
        'building.style':style,'building.archetype':form,'site.width':8.,'site.depth':6.,
        'building.floor_count':2,'vegetation.count':0,'facade.bays':2}))
    bps.append(bp)
    from building_creator.blender.adapters.execution import BlenderExecutionAdapter
    from building_creator.validation.reconciliation import reconcile
    assert not reconcile(plan,BlenderExecutionAdapter().bindings(bp.building_id)),'Source fixture failed reconciliation'
base=hillside(size=size,road=False);d=base.to_dict();gid=next(iter(d['grounds']));ground=d['grounds'][gid]
city=CityDocument();cd=city.to_dict();cd['version']='1.1.0'
cd['designs']={bp.building_id:{'design_id':bp.building_id,'name':bp.parameters['building.style']} for bp in bps}
width=math.ceil(math.sqrt(count));spacing=(size-14)/width
for row in range(width):
    y=(row-(width-1)/2)*spacing;ry=y-8.5
    d['roads'][new_id('road')]={'ground_id':gid,'width':2.8,'sidewalk':.8,'blend':1.5,
        'points':[[-size/2,ry,raw_height(ground,-size/2,ry)],[size/2,ry,raw_height(ground,size/2,ry)]],
        'traffic':'RIGHT','surface_version':2,'extensions':{},'locked':False}
for i in range(count):
    col,row=i%width,i//width;x=(col-(width-1)/2)*spacing;y=(row-(width-1)/2)*spacing
    bp=bps[i%3];z=raw_height(ground,x,y);p=placement(bp.building_id,(x,y,z));sid=new_id('site')
    p.update(environment_id=base.building_id,site_id=sid);cd['placements'][p['placement_id']]=p
    shape=footprint(bp.parameters);polygon=[list(v[:2]) for v in corners({**p,'clearance':0},shape,extra=3.)]
    road=next(v for v in d['roads'].values() if abs(v['points'][0][1]-(y-8.5))<.001)
    a,b=road['points'];t=(x-a[0])/(b[0]-a[0]);rz=a[2]+t*(b[2]-a[2])+.15
    d['sites'][sid]={'ground_id':gid,'placement_id':p['placement_id'],'polygon':polygon,'height':z,
        'blend':1.5,'margin':3.,'locked':False,'extensions':{},'access':[[x,y-6.3,rz],[x,y-6,z],[x,y-3,z]]}
d['vegetation'][gid].update(candidate_spacing=.35,density=target/(size*size*.5),mix=[.02,.08,.87,.03])
env=EnvironmentDocument(d);city=CityDocument(cd);issues=conflicts(env);assert not issues,issues[:3]
CityService(CityAdapter(scene),runtime.diagnostics()).execute(None,city)
for attempt in range(6):
    planner=EnvironmentGenerator();plan=planner.generate(env)
    plants=sum(sum(len(v) for v in c.payload['geometry'].get('groups',{}).values()) for c in plan.components)
    if plants>=target:break
    env=env.edited(lambda d:d['vegetation'][gid].update(density=d['vegetation'][gid]['density']*target/max(1,plants)*1.03))
assert plants>=target,(plants,target)
steps=execute_steps(EnvironmentCityAdapter(scene,city.building_id),runtime.diagnostics(),None,env,city,city,None,plan)
for _ in steps:pass
bpy.context.scene.bc_environment.radius=10
bpy.ops.wm.save_as_mainfile(filepath=str(out))
assert frozen_source==source_hash(),'Runtime source changed during fixture creation'
report={'source_sha256':frozen_source,'size_m':size,'buildings':count,'plant_instances':plants,'minimum_requested':target,
        'objects':len(scene.objects),'components':len(plan.components),'setup_seconds':time.perf_counter()-start,
        'resource_version':env.data['resource_version'],'expression':env.data['expression'],'seed':env.data['seed']}
out.with_suffix('.json').write_text(json.dumps(report,indent=2));print('SCALE_FIXTURE',report,flush=True)
building_creator.unregister()
