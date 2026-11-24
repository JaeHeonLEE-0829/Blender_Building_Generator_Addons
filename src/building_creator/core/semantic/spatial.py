"""Portable transforms, semantic snap and clearance-volume queries."""
import math


def transform_point(point,transform):
    p=[point[i]*transform['scale'][i] for i in range(3)]
    w,x,y,z=transform['rotation_quaternion']
    u=(x,y,z)
    cross=(u[1]*p[2]-u[2]*p[1],u[2]*p[0]-u[0]*p[2],u[0]*p[1]-u[1]*p[0])
    cross2=(u[1]*cross[2]-u[2]*cross[1],u[2]*cross[0]-u[0]*cross[2],u[0]*cross[1]-u[1]*cross[0])
    return [p[i]+2*(w*cross[i]+cross2[i])+transform['position'][i] for i in range(3)]


def transform_normal(normal,transform):
    """Inverse-transpose of existing scale/rotation; zero keeps auto-normal intent."""
    scale=transform['scale']
    if any(abs(value)<1e-12 for value in scale):raise ValueError('Asset normal transform is singular')
    rotated=transform_point([normal[i]/scale[i] for i in range(3)],
        {**transform,'position':[0,0,0],'scale':[1,1,1]})
    length=math.sqrt(sum(value*value for value in rotated))
    return [value/length for value in rotated] if length else [0,0,0]


def compose_asset_transform(adapter,local):
    """Existing Asset-to-component metadata projection, shared with inspection."""
    from building_creator.core.values import Transform
    w,x,y,z=adapter['rotation_quaternion'];W,X,Y,Z=local['rotation_quaternion']
    rotation=[w*W-x*X-y*Y-z*Z,w*X+x*W+y*Z-z*Y,w*Y-x*Z+y*W+z*X,w*Z+x*Y-y*X+z*W]
    return Transform(tuple(transform_point(local['position'],adapter)),tuple(rotation),tuple(local['scale']),space='LOCAL').to_dict()


def clearance_bounds(component,clearance):
    dimensions=clearance['dimensions']; points=[]
    for x in (-.5,.5):
        for y in (-.5,.5):
            for z in (-.5,.5):
                p=[x*dimensions[0],y*dimensions[1],z*dimensions[2]]
                p=transform_point(p,clearance['transform'])
                if clearance['transform']['space'] in ('LOCAL','ASSET'):
                    p=transform_point(p,component['transform'])
                points.append(p)
    return ([min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)])


def semantic_snap(position,components,roles,max_distance=math.inf):
    candidates=[]
    for c in components:
        for anchor in c['anchors']:
            if anchor['role'] not in roles:
                continue
            p=anchor['transform']['position']
            if anchor['transform']['space'] in ('LOCAL','ASSET'):
                p=transform_point(p,c['transform'])
            distance=math.dist(position,p)
            if distance<=max_distance:
                candidates.append((distance,c['component_id'],anchor['anchor_id'],p))
    return min(candidates,key=lambda v:v[:3]) if candidates else None
