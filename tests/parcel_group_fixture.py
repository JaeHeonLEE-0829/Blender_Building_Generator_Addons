"""Prepared adjacent frontage parcels; user UI actions are recorded separately."""
from building_creator.generators.environment import hillside
from building_creator.application.commands.village import group_existing
from building_creator.application.commands.road_frontage import propose as frontage
from building_creator.application.commands.environment import connect_placement
from building_creator.application.commands.fences import propose as fence
from building_creator.application.commands.shared_fences import propose as shared
from building_creator.core.city import CityDocument,placement,footprint
from building_creator.core.values import new_id
from building_creator.profiles.authoring import create_blueprint

def fixture(independent=False,shared_fences=True):
    e=hillside(size=100,road=False);g=next(iter(e.data['grounds']));e=e.edited(lambda d:(d['vegetation'].clear(),d['grounds'][g].update(slope=[0,0],amplitude=0)))
    e,c,v=group_existing(e,CityDocument(),'Joint movement fixture',pivot=[0,0,0]);region=next(iter(e.data['regions']));frame=e.data['grounds'][g]['frame_id'];rid=new_id('road')
    e=e.edited(lambda d:d['roads'].__setitem__(rid,{'ground_id':g,'owner_id':v,'frame_id':frame,'points':[[-44,0,0],[44,0,0]],'width':4,'sidewalk':1,'blend':1,'name':'Joint frontage'}))
    from building_creator.core.roads import promote
    # Prepare the existing authored-road representation, including its exact
    # terrain/sidewalk triangles. A legacy sampled road can legitimately fail
    # the newly retained native protected-road-height comparison.
    e=e.edited(lambda d:(d.update(version='1.7.0'),promote(d['roads'][rid],rid,region)))
    e,c,rows=frontage(e,c,region,rid,offset=23,count=3,width=14,depth=20,setback=2,gap=0,name='Joint parcel');assert not any(r['reasons'] for r in rows),rows;ids=[r['parcel_id'] for r in rows]
    bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0,'site.width':6,'site.depth':5})
    for pid in ids:
        p=e.data['parcels'][pid];center=[sum(q[i] for q in p['polygon'])/4 for i in (0,1)];pose=placement(bp.building_id,[*center,0]);pose.update(frame_id=frame,owner_id=v,environment_id=e.building_id);plc=pose['placement_id']
        c=c.edited(lambda d:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'Joint shared design','owner_id':v}),d['placements'].__setitem__(plc,pose)))
        e,c=connect_placement(e,c,plc,footprint(bp.parameters),g,margin=1,parcel_id=pid)
    if independent:
        for i,pid in enumerate(ids):
            q=fence(e,c,pid,'CREATE',omitted=True,sample=lambda p:0);assert not q['blocked'],q['report'];e=q['environment']
            sid=next(k for k,s in e.data['sites'].items() if s.get('parcel_id')==pid)
            for edge in ([0,2,3] if i==0 else [0,2] if i==1 else [0,1,2]):
                q=fence(e,c,pid,'EDIT',edge=edge,scope='EDGE',gate_kind='SWING' if edge==0 else 'KEEP',site_id=sid,sample=lambda p:0);assert not q['blocked'],q['report'];e=q['environment']
    if shared_fences:
        for i in (0,1):
            q=shared(e,c,ids[i],1,ids[i+1],3,'CREATE',sample=lambda p:0);assert not q['blocked'],q['report'];e=q['environment']
    return e,c,ids,{bp.building_id:bp}
