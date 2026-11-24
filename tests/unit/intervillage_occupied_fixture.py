"""Explicit occupied-village specimen for cross-village integration checks."""
from building_creator.generators.environment import hillside,road_mesh
from building_creator.application.commands.environment import connect_placement
from building_creator.application.commands.village import group_existing,capture
from building_creator.application.commands.facilities import propose
from building_creator.core.city import CityDocument,placement,footprint
from building_creator.core.roads import promote
from building_creator.core.facility_surface import bind
from building_creator.profiles.authoring import create_blueprint


def source_village(*,depth=6,centers=(-16,16)):
    env=hillside(size=100,road=True);ground=next(iter(env.data['grounds']))
    def flat(d):
        d['grounds'][ground].update(slope=[0,0],amplitude=0)
        for r in d['roads'].values():
            r.update(surface_version=3,sidewalk=5)
            for p in r['points']:p[2]=.06
    env=env.edited(flat);city=CityDocument()
    # This integration specimen uses explicit grid-aligned protected pads.
    # The separate odd-edge legacy pad rejection remains retained evidence;
    # this fixture does not prove arbitrary old terrain pad conformity.
    bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0,'site.width':6,'site.depth':depth})
    for x in centers:
        p=placement(bp.building_id,(x,20,0))
        city=city.edited(lambda d,p=p:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'Shared occupied house'}),d['placements'].__setitem__(p['placement_id'],p)))
        env,city=connect_placement(env,city,p['placement_id'],footprint(bp.parameters),ground,margin=1)
    env,city,owner=group_existing(env,city,'Occupied utility village',pivot=[0,0,0])
    region=next(iter(env.data['regions']));rid=next(iter(env.data['roads']))
    env=env.edited(lambda d:(d.update(version='1.7.0'),promote(d['roads'][rid],rid,region)))
    road=env.data['roads'][rid];mesh=road_mesh(road)
    triangles=[[mesh['vertices'][i] for i in f] for f,mi in zip(mesh['faces'],mesh['face_materials']) if mesh['materials'][mi]=='sidewalk']
    for station in (10,90):
        binding=bind(env.data,env.data['regions'][region],rid,road['segment_ids'][0],side='RIGHT',station=station,inset=2,facing='OPPOSITE')
        q=propose(env,city,region,'CREATE',kind='POLE_KR',surface_binding=binding,surface_triangles=triangles)
        if q['blocked']:raise ValueError(q['report']['reasons'])
        env=q['environment']
    blueprints={bp.building_id:bp}
    return env,city,owner,blueprints,capture(env,city,owner,blueprints)
