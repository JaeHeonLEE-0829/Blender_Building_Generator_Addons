"""Small occupied, fenced frontage fixture. Preparation is never UI evidence."""
from building_creator.generators.environment import hillside
from building_creator.application.commands.village import group_existing
from building_creator.application.commands.road_frontage import propose as frontage
from building_creator.application.commands.environment import connect_placement
from building_creator.application.commands.fences import propose as fence
from building_creator.core.city import CityDocument,placement,footprint
from building_creator.core.values import new_id
from building_creator.profiles.authoring import create_blueprint

def fixture(with_fence=True):
    e=hillside(size=64,road=False);g=next(iter(e.data['grounds']));e=e.edited(lambda d:(d['vegetation'].clear(),d['grounds'][g].update(slope=[0,0],amplitude=0)))
    e,c,v=group_existing(e,CityDocument(),'Movement fixture',pivot=[0,0,0]);r=next(iter(e.data['regions']));frame=e.data['grounds'][g]['frame_id'];road=new_id('road')
    e=e.edited(lambda d:d['roads'].__setitem__(road,{'ground_id':g,'owner_id':v,'frame_id':frame,'points':[[-28,0,0],[28,0,0]],'width':4,'sidewalk':1,'blend':1}))
    e,c,rep=frontage(e,c,r,road,offset=8,width=22,depth=22,setback=2);assert not rep[0]['reasons'],rep;pid=rep[0]['parcel_id'];p=e.data['parcels'][pid];center=[sum(q[i] for q in p['polygon'])/4 for i in (0,1)]
    bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0,'site.width':6,'site.depth':5});pose=placement(bp.building_id,[*center,0]);pose.update(frame_id=frame,owner_id=v,environment_id=e.building_id);plc=pose['placement_id']
    c=c.edited(lambda d:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'Movement house','owner_id':v}),d['placements'].__setitem__(plc,pose)))
    e,c=connect_placement(e,c,plc,footprint(bp.parameters),g,parcel_id=pid);sid=c.data['placements'][plc]['site_id']
    if with_fence:
        q=fence(e,c,pid,'CREATE',gate_kind='SWING',site_id=sid,sample=lambda q:0);assert not q['blocked'],q['report'];e=q['environment']
    return e,c,pid,sid,plc,bp
