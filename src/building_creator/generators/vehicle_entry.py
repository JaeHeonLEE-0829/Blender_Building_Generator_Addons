"""Derived apron surface; existing site and road grades are the only inputs."""
from building_creator.core.ground_surface import clip_halfplane,polygon_area


def top_mesh(result):
    """Piecewise planar apron, split at every unchanged path grade break."""
    n=result['entry_normal'];origin=result['origin'];polygon=result['paving_polygon'];vertices=[];faces=[];covered=0.
    def cut(poly,station,above):
        p=[origin[i]+n[i]*station for i in (0,1)];v=[n[1],-n[0]];a=[p[i]-v[i] for i in (0,1)];b=[p[i]+v[i] for i in (0,1)]
        return clip_halfplane(poly,a,b,above)
    for (start,z0),(end,z1) in zip(result['stations'],result['stations'][1:]):
        poly=cut(cut(polygon,start,True),end,False)
        if polygon_area(poly)<1e-12:continue
        covered+=polygon_area(poly);offset=len(vertices)
        for p in poly:
            station=sum((p[i]-origin[i])*n[i] for i in (0,1));vertices.append([*p,z0+(z1-z0)*(station-start)/(end-start)])
        faces.append(list(range(offset,len(vertices))))
    if abs(covered-polygon_area(polygon))>1e-7:raise ValueError('차량 앞치마의 실제 종단 분할에 누락·중복이 있습니다.')
    return {'vertices':vertices,'faces':faces,'material':'sidewalk'}
