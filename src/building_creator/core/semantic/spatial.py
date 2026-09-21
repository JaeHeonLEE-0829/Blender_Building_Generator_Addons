"""Portable transforms, semantic snap and clearance-volume queries."""
import math


def transform_point(point,transform):
    p=[point[i]*transform['scale'][i] for i in range(3)]
    w,x,y,z=transform['rotation_quaternion']
    u=(x,y,z)
    cross=(u[1]*p[2]-u[2]*p[1],u[2]*p[0]-u[0]*p[2],u[0]*p[1]-u[1]*p[0])
    cross2=(u[1]*cross[2]-u[2]*cross[1],u[2]*cross[0]-u[0]*cross[2],u[0]*cross[1]-u[1]*cross[0])
    return [p[i]+2*(w*cross[i]+cross2[i])+transform['position'][i] for i in range(3)]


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
