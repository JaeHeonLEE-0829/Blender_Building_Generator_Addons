"""Inactive sea recipe; all ground and coastal records belong to Environment."""
import math
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.coasts import ENVIRONMENT_VERSION,VERSION
from building_creator.core.values import stable_id


def sea(*,size=128.,seed=42,expression='ANIME'):
    if type(size) not in (int,float) or not math.isfinite(size) or not 64<=size<=256 or not (size/4).is_integer():raise ValueError('개발 해안 크기는 4m 배수의 64–256m입니다.')
    if type(seed) is not int or expression not in ('ANIME','REALISTIC'):raise ValueError('지원 해안 표현과 정수 시드를 명시하세요.')
    env=EnvironmentDocument();d=env.to_dict();owner=env.building_id
    gid=stable_id('gnd',owner,'sea/ground');rid=stable_id('region',owner,'sea/region');fid=stable_id('frame',owner,'sea/frame');cid=stable_id('coast',owner,'sea/coast')
    bounds=[-size/2,-size/2,size/2,size/2];scope={'owner_id':owner,'frame_id':fid}
    d.update(version=ENVIRONMENT_VERSION,seed=seed,expression=expression,resource_version=6,
             villages={},connections={},frames={fid:{'origin':[0,0,0],'yaw':0,'owner_id':owner}},parcels={},facilities={})
    d['grounds']={gid:{**scope,'kind':'TERRAIN','bounds':bounds,'origin':[0,0,0],
                      'slope':[0,0],'amplitude':0.,'cell_size':2. if expression=='ANIME' else 1.,'tile_cells':8,'surface_version':3,'extensions':{}}}
    d['regions']={rid:{**scope,'kind':'SEA','ground_id':gid,'bounds':bounds,'extensions':{}}}
    d['coasts']={cid:{**scope,'ground_id':gid,'region_id':rid,'coast_version':VERSION,
                      'shoreline':[[0.,-size/2],[0.,size/2]],'point_ids':[stable_id('cpt',cid,str(i)) for i in range(2)],'land_side':'LEFT',
                      'level':0.,'beach_width':8.,'beach_height':1.1,'inland_slope':.06,
                      'shallow_width':12.,'shallow_depth':2.5,'offshore_width':28.,'offshore_depth':14.,
                      'wave_amplitude':.35 if expression=='ANIME' else .45,'wave_length':10.,'wave_speed':1.2,'extensions':{}}}
    return EnvironmentDocument(d)
