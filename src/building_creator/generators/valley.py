"""Inactive development recipe using the existing Environment authority.

This authors ordinary terrain strokes, connected water and frozen vegetation.
It adds neither an alternate document nor an enabled environment menu. Once
authored, the existing editors/PlanDiff/transaction realize those same records.
"""
import math
import random

from building_creator.core.environment import EnvironmentDocument, WATER_VERSION
from building_creator.core.values import seed_for, stable_id


def valley(*, size=128., seed=42, expression='ANIME'):
    """Two wooded slopes, rocky banks, confluence and an explicit waterfall.

    Creation is deliberately a pure, new-document development entry point.
    Existing documents, sites, roads and protected vegetation are never edited.
    The channel remains the editable water_nodes/water_edges network, not a
    decorative plane. All random geometry choices exclude generated IDs.
    """
    if type(size) not in (int,float) or not math.isfinite(size) or not 96<=size<=256:
        raise ValueError('개발 계곡의 크기는 96–256m입니다.')
    if type(seed) is not int or expression not in ('ANIME','REALISTIC'):
        raise ValueError('계곡의 정수 시드와 지원 표현을 명시하세요.')
    document=EnvironmentDocument();d=document.to_dict();owner=document.building_id
    gid=stable_id('gnd',owner,'valley/ground');rid=stable_id('region',owner,'valley/region');fid=stable_id('frame',owner,'valley/frame')
    scope={'ground_id':gid,'region_id':rid,'owner_id':owner,'frame_id':fid}
    d.update(version=WATER_VERSION,seed=seed,expression=expression,resource_version=6,
             villages={},frames={fid:{'origin':[0,0,0],'yaw':0,'owner_id':owner}},connections={},parcels={},facilities={})
    ground={'kind':'TERRAIN','bounds':[-size/2,-size/2,size/2,size/2],
            'origin':[0,0,4.25],'slope':[-.065,0.],'amplitude':.15,
            'cell_size':2.,'tile_cells':8,'surface_version':3,'locked':False,
            'owner_id':owner,'frame_id':fid,'extensions':{}}
    d['grounds']={gid:ground}
    d['regions']={rid:{'kind':'VALLEY','bounds':list(ground['bounds']),
                       'ground_id':gid,'owner_id':owner,'frame_id':fid,'extensions':{}}}
    # Two irregular ridges are actual editable height strokes. Expression
    # changes their silhouette and density before any compositor is applied.
    rng=random.Random(seed_for(seed,'valley/ridges'))
    for side in (-1,1):
        for index in range(5):
            x=size*(-.44+index*.22);y=side*size*(.39+rng.uniform(-.015,.015))
            radius=size*(.24 if expression=='ANIME' else .26)
            amount=size*(.10 if expression=='ANIME' else .075)*rng.uniform(.85,1.15)
            d['strokes'].append({'stroke_id':stable_id('stroke',owner,'valley/ridge/'+str(side)+'/'+str(index)),
                                  'ground_id':gid,'owner_id':owner,'frame_id':fid,
                                  'center':[x,y,0.],'radius':radius,'amount':amount})
    # The new recipe authors water levels against its own longitudinal grade.
    # This does not re-level an existing river, protected site or external soil.
    def level(x,burial=.5):return ground['origin'][2]+x*ground['slope'][0]-burial
    points=[('north',[-.35*size,.18*size,level(-.35*size)], 'SOURCE'),
            ('south',[-.35*size,-.18*size,level(-.35*size)], 'SOURCE'),
            ('join',[-.10*size,0.,level(-.10*size)], 'JUNCTION'),
            ('crest',[.10*size,0.,level(.10*size)], 'JUNCTION'),
            ('pool',[.15*size,0.,level(.15*size,1.2)], 'JUNCTION'),
            ('outlet',[.42*size,0.,level(.42*size)], 'OUTLET')]
    ids={key:stable_id('wnod',owner,'valley/'+key) for key,_,_ in points}
    from building_creator.core.water_network import VERSION
    d['water_nodes']={ids[key]:{**scope,'water_version':VERSION,'position':p,'role':role,'extensions':{}}
                      for key,p,role in points}
    for a,b,kind in [('north','join','CHANNEL'),('south','join','CHANNEL'),
                     ('join','crest','CHANNEL'),('crest','pool','DROP'),('pool','outlet','CHANNEL')]:
        eid=stable_id('wedge',owner,'valley/'+a+'/'+b)
        d['water_edges'][eid]={**scope,'water_version':VERSION,'source_id':ids[a],'target_id':ids[b],
                              'kind':kind,'control_points':[],'point_ids':[],
                              'width':3.2,'depth':1.0,'bank_width':2.,'wet_width':.35,
                              'flow_speed':1.4,'extensions':{}}
    # Exclusions derive from the exact channel/shore outlines. They concern
    # only this new draft's planting, never erase authored existing plants.
    from building_creator.core.water_surface import layout
    exclusions=[row['outline'] for row in layout(d).values()]
    settings={'seed':seed,'density':.035,'candidate_spacing':2.,'layout_version':2,
              'resource_version':4,'mix':[.18,.25,.27,.30],'exclusions':exclusions,
              'owner_id':owner,'frame_id':fid}
    from building_creator.generators.environment import scatter_points,tile_layout
    groups={kind:[] for kind in ('TREE','SHRUB','GRASS','ROCK')}
    vegetation_seed=seed_for(seed,'layout',seed)
    from building_creator.core.vegetation_catalog import variants
    from building_creator.core.vegetation import plant_radius
    from building_creator.core.environment import polygon_distance
    for _,bounds in tile_layout(ground):
        for kind,rows in scatter_points(ground,bounds,settings,[],[],d['strokes'],vegetation_seed).items():
            for row in rows:
                if any(polygon_distance(*row[:2],area)<plant_radius(kind,row[3]) for area in exclusions):
                    continue
                # Explicit family and variation are frozen in local rows;
                # do not draw from fresh environment/entity IDs.
                row=list(row)
                variant=seed_for(seed,'valley/family',kind,*row[:2])%variants(kind,6)
                groups[kind].append([*row[:5],variant])
    from building_creator.core.vegetation import freeze,KEY,DENSE_VERSION
    settings.update(resource_version=6,resource_base=4,
                    extensions={KEY:{'version':DENSE_VERSION,'entities':{},'removed':{},'exclusion_discs':[],'strokes':[]}})
    settings=freeze(settings,groups)
    d['vegetation']={gid:settings}
    return EnvironmentDocument(d)
