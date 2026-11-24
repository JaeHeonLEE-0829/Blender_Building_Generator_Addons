"""Inactive mountain recipe through existing terrain, roads and vegetation."""
import math,random
from building_creator.core.environment import EnvironmentDocument,WATER_VERSION
from building_creator.core.values import stable_id,seed_for


def mountain(*,size=128.,seed=42,expression='ANIME'):
    if type(size) not in (int,float) or not math.isfinite(size) or not 96<=size<=256:raise ValueError('개발 산악 범위는 96–256m입니다.')
    if type(seed) is not int or expression not in ('ANIME','REALISTIC'):raise ValueError('지원 산악 표현과 정수 시드를 명시하세요.')
    env=EnvironmentDocument();d=env.to_dict();owner=env.building_id;gid=stable_id('gnd',owner,'mountain/ground');rid=stable_id('region',owner,'mountain/region');fid=stable_id('frame',owner,'mountain/frame')
    scope={'owner_id':owner,'frame_id':fid};bounds=[-size/2,-size/2,size/2,size/2]
    d.update(version=WATER_VERSION,seed=seed,expression=expression,resource_version=6,villages={},frames={fid:{**scope,'origin':[0,0,0],'yaw':0}},connections={},parcels={},facilities={})
    ground={**scope,'kind':'TERRAIN','bounds':bounds,'origin':[0,0,0.5],'slope':[0,0],
            'amplitude':0.,'cell_size':2.,'tile_cells':8,'surface_version':3,'extensions':{}}
    d['grounds']={gid:ground};d['regions']={rid:{**scope,'kind':'MOUNTAIN','ground_id':gid,'bounds':bounds,'extensions':{}}}
    rng=random.Random(seed_for(seed,'mountain/ridge'))
    for index in range(5):
        center=[size*(-.35+index*.175),size*rng.uniform(.015,.045)]
        d['strokes'].append({**scope,'ground_id':gid,'stroke_id':stable_id('stroke',owner,'mountain/ridge/'+str(index)),
                             'center':center,'radius':size*(.24 if expression=='ANIME' else .27),
                             'amount':size*(.16 if expression=='ANIME' else .135)*rng.uniform(.9,1.1)})
    # Contour road points are newly authored against this draft's own terrain.
    # Existing roads/sites are never re-levelled or silently recreated.
    from building_creator.generators.environment import raw_height,scatter_points,tile_layout,surface_sampler
    target=.075*size;path=[]
    for i in range(9):
        x=size*(-.35+i*.7/8);lo,hi=-size*.48,0.
        if not raw_height(ground,x,lo,d['strokes'])<target<raw_height(ground,x,hi,d['strokes']):raise ValueError('산악 초안에 명시적 등고 경로를 구성할 수 없습니다.')
        for _ in range(48):
            middle=(lo+hi)/2
            if raw_height(ground,x,middle,d['strokes'])<target:lo=middle
            else:hi=middle
        path.append([x,(lo+hi)/2,target+.06])
    road_id=stable_id('road',owner,'mountain/contour-path')
    road={**scope,'ground_id':gid,'points':path,'width':2.2,'sidewalk':0.,'blend':2.,'traffic':'RIGHT','extensions':{}}
    from building_creator.core.roads import promote
    promote(road,road_id,rid);d['roads']={road_id:road}
    settings={**scope,'seed':seed,'density':.055,'candidate_spacing':2.,'layout_version':2,
              'resource_version':4,'mix':[.28,.22,.22,.28],'exclusions':[]}
    d['vegetation']={};groups={kind:[] for kind in ('TREE','SHRUB','GRASS','ROCK')}
    samplers=[(box,surface_sampler(ground,box,[],[road],d['strokes'])) for _,box in tile_layout(ground)]
    def sample(x,y):
        fn=next((fn for box,fn in samplers if box[0]<=x<=box[2] and box[1]<=y<=box[3]),None)
        if fn is None:raise ValueError('산악 초안의 지정 지면 밖입니다.')
        return fn(x,y)
    from building_creator.core.vegetation import PlacementProtection,placement_reason,config,freeze,KEY,DENSE_VERSION
    from building_creator.core.vegetation_catalog import encode
    protection=PlacementProtection(d,gid)
    seed_layout=seed_for(seed,'layout',seed)
    for _,box in tile_layout(ground):
        for kind,rows in scatter_points(ground,box,settings,[],[road],d['strokes'],seed_layout).items():
            for row in rows:
                cfg=config({'kind':kind,'scale':row[3],'slope_max':35. if kind=='TREE' else 45. if kind=='SHRUB' else 50. if kind=='GRASS' else 85.,
                            'height_max':size*(.19 if kind=='TREE' else .21 if kind in ('GRASS','SHRUB') else 2.)})
                if placement_reason(d,gid,row[:2],sample,cfg,protection=protection):continue
                variation=seed_for(seed,'mountain/variation',kind,*row[:2])%3
                family=(2 if row[2]<size*.06 else 0 if row[2]<size*.12 else 1) if kind=='TREE' else seed_for(seed,'mountain/rock',*row[:2])%4 if kind=='ROCK' else 0
                groups[kind].append([*row[:5],encode(kind,family,variation)])
    settings.update(resource_version=6,resource_base=4,extensions={KEY:{'version':DENSE_VERSION,'entities':{},'removed':{},'exclusion_discs':[],'strokes':[]}})
    d['vegetation']={gid:freeze(settings,groups)}
    return EnvironmentDocument(d)
