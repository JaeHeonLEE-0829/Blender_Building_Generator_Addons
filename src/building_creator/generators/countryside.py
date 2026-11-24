"""Inactive rural recipe built on ordinary parcels, roads, water and City sites."""
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.values import stable_id,seed_for
from building_creator.core.cultivation import KEY,VERSION,ENVIRONMENT_VERSION

TREE_SPACING_DEFAULT=8.
CREATION_RECEIPT='org.buildingcreator.countryside_creation'


def countryside(*,size=128.,seed=42,expression='ANIME',tree_spacing=None):
    import math
    if type(size) not in (int,float) or not math.isfinite(size) or not 128<=size<=256:raise ValueError('개발 시골 범위는128–256m입니다.')
    if type(seed) is not int or expression not in ('ANIME','REALISTIC'):raise ValueError('지원 시골 표현과 정수 시드를 명시하세요.')
    if tree_spacing is not None and (type(tree_spacing) not in (int,float) or not math.isfinite(tree_spacing) or not 4.5<=tree_spacing<=24.):raise ValueError('새 시골 수목 띠 간격은4.5–24m입니다. 수관을 축소하거나 후보를 생략하지 않습니다.')
    env=EnvironmentDocument();d=env.to_dict();owner=env.building_id;gid=stable_id('gnd',owner,'country/ground');rid=stable_id('region',owner,'country/region');fid=stable_id('frame',owner,'country/frame');scope={'owner_id':owner,'frame_id':fid};bounds=[-size/2,-size/2,size/2,size/2]
    d.update(version=ENVIRONMENT_VERSION,seed=seed,expression=expression,resource_version=6,villages={},frames={fid:{**scope,'origin':[0,0,0],'yaw':0}},connections={},parcels={},facilities={})
    d['grounds']={gid:{**scope,'kind':'TERRAIN','bounds':bounds,'origin':[0,0,0.],'slope':[0,0],'amplitude':0.,'cell_size':2.,'tile_cells':8,'surface_version':3,'extensions':{}}}
    d['regions']={rid:{**scope,'kind':'COUNTRYSIDE','ground_id':gid,'bounds':bounds,'extensions':{}}};scope.update(ground_id=gid,region_id=rid)
    road_id=stable_id('road',owner,'country/farm-lane');road={**scope,'points':[[-.44*size,0,.06],[.44*size,0,.06]],'width':3.,'sidewalk':0.,'blend':1.,'traffic':'RIGHT','extensions':{}}
    from building_creator.core.roads import promote
    from building_creator.core.road_lanes import edit
    promote(road,road_id,rid);edit(road,1,1,'RIGHT');d['roads']={road_id:road}
    for ix in (-1,1):
        for iy in (-1,1):
            pid=stable_id('parcel',owner,'country/field/'+str(ix)+'/'+str(iy));x,y=ix*.21*size,iy*.19*size;half=.11*size
            d['parcels'][pid]={**scope,'shape':'RECTANGLE','name':'경작 필지 '+str(ix)+'/'+str(iy),'polygon':[[x-half,y-half],[x+half,y-half],[x+half,y+half],[x-half,y+half]],'point_ids':[stable_id('ppt',pid,i) for i in range(4)],'extensions':{KEY:{'version':VERSION,'level':0.,'dike_height':.3 if expression=='ANIME' else .22,'dike_width':.6,'row_spacing':1.3 if expression=='ANIME' else .85,'plant_spacing':1.2 if expression=='ANIME' else .8,'crop_height':.65,'seed':seed_for(seed,'country/crop',ix,iy),'extensions':{}}}}
    pid=stable_id('parcel',owner,'country/farmstead');d['parcels'][pid]={**scope,'shape':'RECTANGLE','name':'농가 대지 필지','polygon':[[-10,6],[10,6],[10,.33*size],[-10,.33*size]],'point_ids':[stable_id('ppt',pid,i) for i in range(4)],'extensions':{}}
    from building_creator.core.water_network import VERSION as WATER_VERSION
    for side in (-1,1):
        ids=[stable_id('wnod',owner,'country/drain/'+str(side)+'/'+str(i)) for i in range(2)]
        for i,nid in enumerate(ids):d['water_nodes'][nid]={**scope,'water_version':WATER_VERSION,'position':[(-.43 if i==0 else .43)*size,side*.40*size,-.2-i*.15],'role':'SOURCE' if i==0 else 'OUTLET','extensions':{}}
        eid=stable_id('wedge',owner,'country/drain/'+str(side));d['water_edges'][eid]={**scope,'water_version':WATER_VERSION,'source_id':ids[0],'target_id':ids[1],'kind':'CHANNEL','control_points':[],'point_ids':[],'width':.8,'depth':.45,'bank_width':.6,'wet_width':.12,'flow_speed':.3,'extensions':{}}
    from building_creator.core.vegetation import freeze,KEY as VEG_KEY,DENSE_VERSION
    from building_creator.core.vegetation_catalog import encode
    groups={k:[] for k in ('TREE','SHRUB','GRASS','ROCK')}
    # Old callers retain exactly the original nine authored positions. Explicit
    # new-draft spacing never replays over an existing frozen/edited tree belt.
    positions=[size*(-.27+i*.0675) for i in range(9)] if tree_spacing is None else [(i-(math.floor(.54*size/tree_spacing))/2)*tree_spacing for i in range(math.floor(.54*size/tree_spacing)+1)]
    for side in (-1,1):
        for i,y in enumerate(positions):groups['TREE'].append([side*.46*size,y,0.,.85,seed_for(seed,'country/belt/yaw',side,i)%628/100,encode('TREE',2,i%3)])
    settings={'owner_id':owner,'frame_id':fid,'seed':seed,'density':0.,'resource_version':6,'resource_base':4,'extensions':{VEG_KEY:{'version':DENSE_VERSION,'entities':{},'removed':{},'exclusion_discs':[],'strokes':[]}}};d['vegetation']={gid:freeze(settings,groups)}
    if tree_spacing is not None:d['extensions'][CREATION_RECEIPT]={'version':'1.0.0','tree_spacing':tree_spacing,'tree_count':len(groups['TREE']),'draft_only':True}
    return EnvironmentDocument(d)


def farmstead(environment):
    """Existing Blueprint -> City placement -> parcel-referenced protected site."""
    from building_creator.core.city import CityDocument,placement,footprint
    from building_creator.profiles.architecture import style_parameters
    from building_creator.profiles.authoring import create_blueprint
    from building_creator.application.commands.environment import connect_placement
    from building_creator.core.cultivation import record
    d=environment.data;gid=next(iter(d['grounds']));ground=d['grounds'][gid];pid=next(k for k,p in d['parcels'].items() if not record(p));parcel=d['parcels'][pid]
    values=style_parameters('SEOUL_LOWRISE','HOUSE');values.update({'building.archetype':'RECTANGLE','building.floor_count':2,'site.width':12.,'site.depth':9.,'vegetation.count':0})
    bp=create_blueprint('HOUSE',parameters=values);p=placement(bp.building_id,(0,.20*(ground['bounds'][3]-ground['bounds'][1]),0.));p.update(owner_id=d['environment_id'],frame_id=ground['frame_id'],environment_id=d['environment_id'])
    city=CityDocument().edited(lambda c:c.update(version='1.2.0',designs={bp.building_id:{'design_id':bp.building_id,'owner_id':d['environment_id'],'name':'한국 저층 농가'}},placements={p['placement_id']:p}))
    env,city=connect_placement(environment,city,p['placement_id'],footprint(bp.to_dict()['parameters']),gid,margin=2.,parcel_id=pid)
    return env,city,[{'blueprint':bp,'name':'한국 저층 농가','placement':city.data['placements'][p['placement_id']]}]
