"""Pure, bounded village surface layers on an existing height field/mesh."""
from functools import lru_cache
import json,math
from building_creator.core.frames import point
from building_creator.core.values import canonical_json


@lru_cache(maxsize=16)
def samplers(raw):
    from building_creator.generators.environment import surface_sampler,tile_layout
    app=json.loads(raw);source=app['source'];ground=source['ground']
    return [(bounds,surface_sampler(ground,bounds,source['sites'],source['roads'],source['strokes'])) for _,bounds in tile_layout(ground)]


def weight(app,x,y):
    world=point(app['target_frame'],[x,y,0]);local=point(app['source_frame'],world,inverse=True)
    a,b,c,d=app['source']['ground']['bounds'];distance=math.hypot(max(a-local[0],0,local[0]-c),max(b-local[1],0,local[1]-d))
    if distance>=app['blend']:return 0.,local
    t=max(0,1-distance/app['blend'])
    return t*t*(3-2*t),local


def height(ground,x,y,z):
    values=[]
    for app in ground.get('applications',{}).values():
        w,local=weight(app,x,y)
        if not w:continue
        a,b,c,d=app['source']['ground']['bounds'];sx,sy=min(c,max(a,local[0])),min(d,max(b,local[1]))
        sample=next((sample for bounds,sample in samplers(canonical_json(app)) if bounds[0]-1e-8<=sx<=bounds[2]+1e-8 and bounds[1]-1e-8<=sy<=bounds[3]+1e-8),None)
        if sample is None:raise ValueError('적용할 마을의 원본 지형 범위가 없습니다.')
        level=sample(sx,sy)+app['source_frame']['origin'][2]-app['target_frame']['origin'][2]
        values.append((w,level))
    if not values:return z
    # Overlapping application influence regions are rejected by the command.
    if len(values)>1:raise ValueError('마을 지형 적용 경계가 겹칩니다. 기존 적용 영역을 보존합니다.')
    w,level=values[0]
    return z*(1-w)+level*w
