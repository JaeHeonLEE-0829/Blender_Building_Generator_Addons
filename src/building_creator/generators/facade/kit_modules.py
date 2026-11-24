"""Reusable metre-based modules. +X is along wall; -Y faces out; +Z is up.

Openings pivot at their centre; walls at the bottom centre; roof/slab polygons
at elevation zero. Profiles choose modules; this module never chooses a style.
Fixed-section rails, frames and brackets repeat instead of scaling decoration.
"""
import math
from functools import lru_cache
from copy import deepcopy
from building_creator.core.values import canonical_json
from building_creator.generators.geometry import box, prism, combine

MODULES = {
    'SLIDING': {'width': (.65,3.2), 'height': (.6,2.5), 'clearance': .25, 'pivot':'CENTER'},
    'LATTICE': {'width': (.65,2.6), 'height': (.6,2.5), 'clearance': .25, 'pivot':'CENTER'},
    'DEEP': {'width': (.8,3.4), 'height': (.6,2.8), 'clearance': .4, 'pivot':'CENTER'},
    'SHOP': {'width': (.9,4.0), 'height': (1.8,4.0), 'clearance': .3, 'pivot':'CENTER'},
    'DOOR': {'width': (.8,2.4), 'height': (1.9,3.2), 'clearance': .4, 'pivot':'CENTER'},
}


def validate_opening(p):
    spec = MODULES.get(p.get('module'))
    if spec is None:
        raise ValueError('Unknown opening module: '+str(p.get('module')))
    for key,dimension in (('width','width_m'),('height','height_m')):
        value = p[dimension]
        if not spec[key][0] <= value <= spec[key][1]:
            raise ValueError(f"{p['module']} {dimension} outside supported range {spec[key]}; use another module or bay spacing.")


def _clip(polygon, axis, bound, sign):
    result=[]
    for a,b in zip(polygon,polygon[1:]+polygon[:1]):
        ai=(a[axis]-bound)*sign>=-1e-9; bi=(b[axis]-bound)*sign>=-1e-9
        if ai: result.append(a)
        if ai!=bi:
            t=(bound-a[axis])/(b[axis]-a[axis])
            result.append([a[i]+t*(b[i]-a[i]) for i in (0,1)])
    unique=[]
    for point in result:
        if not unique or math.dist(point,unique[-1])>1e-9:
            unique.append(point)
    if len(unique)>1 and math.dist(unique[0],unique[-1])<1e-9:
        unique.pop()
    return unique


def clip_rectangle(polygon, rectangle):
    for axis,bound,sign in ((0,rectangle[0][0],1),(0,rectangle[1][0],-1),
                            (1,rectangle[0][1],1),(1,rectangle[2][1],-1)):
        polygon=_clip(polygon,axis,bound,sign)
        if not polygon: return []
    unique=[]
    for point in polygon:
        if not unique or math.dist(point,unique[-1])>1e-8: unique.append(point)
    if len(unique)>1 and math.dist(unique[0],unique[-1])<1e-8: unique.pop()
    area=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(unique,unique[1:]+unique[:1]))
    return unique if len(unique)>=3 and abs(area)>1e-8 else []


def union_prisms(polygons,bottom,top,material):
    """Grid cells share welded boundaries and have no internal duplicate faces."""
    return weld_cells(combine([prism(poly,bottom,top,material) for poly in polygons]))


def weld_cells(mesh):
    """Join cell boundaries after analytic subdivision, without Boolean modifiers."""
    vertices=[];indices={};mapping={}
    for i,v in enumerate(mesh['vertices']):
        key=tuple(round(x,9) for x in v)
        if key not in indices:
            indices[key]=len(vertices);vertices.append(v)
        mapping[i]=indices[key]
    faces={}
    for face,material_index in zip(mesh['faces'],mesh['face_materials']):
        mapped=[mapping[i] for i in face]; key=tuple(sorted(mapped))
        if key in faces: faces.pop(key)
        else: faces[key]=(mapped,material_index)
    used=sorted({i for face,_ in faces.values() for i in face})
    remap={index:i for i,index in enumerate(used)}
    return {'kind':'MESH','vertices':[vertices[i] for i in used],
            'faces':[[remap[i] for i in f[0]] for f in faces.values()],
            'materials':mesh['materials'],'face_materials':[f[1] for f in faces.values()]}


def wall(p, holes):
    w,h,t=p['width_m'],p['height_m'],p['wall_m']
    # Mitred interior corners join exactly; no double wall skins at wing joins.
    poly=[[-w/2,0],[w/2,0],[w/2-p['end_sign']*t,t],[-w/2+p['start_sign']*t,t]]
    xs=sorted({min(v[0] for v in poly),max(v[0] for v in poly)} | {r[i] for r in holes for i in (0,2)})
    zs=sorted({0,h} | {r[i] for r in holes for i in (1,3)})
    parts=[]
    for a,b in zip(xs,xs[1:]):
        for lo,hi in zip(zs,zs[1:]):
            if hi-lo<1e-7 or b-a<1e-7: continue
            if any(r[0]<(a+b)/2<r[2] and r[1]<(lo+hi)/2<r[3] for r in holes): continue
            region=_clip(_clip(poly,0,a,1),0,b,-1)
            if len(region)>=3 and abs(sum(u[0]*v[1]-v[0]*u[1] for u,v in zip(region,region[1:]+region[:1])))>1e-8:
                parts.append(prism(region,lo,hi))
    return weld_cells(combine(parts))


def opening(p):
    validate_opening(p)
    w,h=p['width_m'],p['height_m']
    f=p.get('frame_m',.065); depth=p.get('reveal_m',.15)
    if not .02 <= f <= min(w,h)*.2:
        raise ValueError('Frame section must fit the module.')
    parts=[]
    # Separate opening envelope and visible module: frame sits behind wall face.
    for x in (-w/2+f/2,w/2-f/2):
        parts.append(box((f,depth+.08,h),(x,(depth-.04)/2,0),'frame'))
    for z in (-h/2+f/2,h/2-f/2):
        parts.append(box((w-2*f,depth+.08,f),(0,(depth-.04)/2,z),'frame'))
    parts.append(box((w-2*f,.025,h-2*f),(0,depth,0),'glass'))
    module=p['module']
    if module=='LATTICE':
        count=max(2,round(w/.25))
    elif module=='SLIDING':
        count=2
    elif module=='SHOP':
        count=max(2,round(w/.9))
    else:
        count=1
    for i in range(1,count):
        parts.append(box((.035,.055,h-2*f),(-w/2+i*w/count,depth-.045,0),'frame'))
    if module=='DOOR':
        parts.append(box((.035,.08,.35),(w*.25,depth-.12,-.15),'metal'))
        if p.get('door_panel')=='TIMBER':
            parts.append(box((w-2*f,.045,h*.32),(0,depth-.03,-h*.32),'frame'))
            for x in (-w*.23,0,w*.23):
                parts.append(box((.028,.055,h*.52),(x,depth-.045,h*.15),'frame'))
    if module in ('SLIDING','LATTICE','SHOP'):
        z=-h*.13 if module=='SLIDING' else h*.26
        parts.append(box((w-2*f,.06,.045),(0,depth-.045,z),'frame'))
    if module=='DEEP':
        for x in (-w/2+.06,w/2-.06):
            parts.append(box((.12,.32,h),(x,-.16,0),'wall'))
        parts.append(box((w-.24,.32,.12),(0,-.16,h/2-.06),'wall'))
        parts.append(box((w-.24,.38,.12),(0,-.19,-h/2+.06),'wall'))
    return combine(parts)


def railing(p):
    w,d=p['width_m'],p['depth_m']
    h=p.get('rail_height_m',1.05)
    parts=[]
    if p.get('deck',True):
        parts.append(box((w,d,.16),(0,-d/2,-.08),'slab'))
    if p.get('solid'):
        parts.append(box((w,.12,h),(0,-d+.06,h/2),'wall'))
        if p.get('returns',True):
            for x in (-w/2+.06,w/2-.06):
                parts.append(box((.12,max(.02,d-.12),h),(x,-(d-.12)/2,h/2),'wall'))
    else:
        parts.append(box((w,.045,.045),(0,-d+.04,h),'metal'))
        count=max(1,math.ceil(w/.14))
        for i in range(count+1):
            parts.append(box((.02,.02,h),(-w/2+i*w/count,-d+.04,h/2),'metal'))
        if p.get('returns',True):
            for x in (-w/2,w/2):
                parts.append(box((.045,d-.04,.045),(x,-(d-.04)/2,h),'metal'))
                count=max(1,math.ceil(d/.14))
                for i in range(count):
                    parts.append(box((.02,.02,h),(x,-(i+.5)*d/count,h/2),'metal'))
    return combine(parts)


@lru_cache(maxsize=512)
def _cached(serialized):
    import json
    p=json.loads(serialized); kind=p['kit_kind']
    if kind=='OPENING': return opening(p)
    if kind=='BALCONY': return railing(p)
    if kind=='BOX':
        return combine([box(p['dimensions'],p.get('center',(0,0,0)),p.get('material','wall'))])
    if kind=='AWNING':
        w,d=p['width_m'],p['depth_m']
        parts=[box((w,d,.08),(0,-d/2,0),'roof'),box((w,.06,.22),(0,-d+.03,-.11),'frame')]
        for x in (-w/2+.12,w/2-.12):
            parts.append(box((.065,d*.65,.08),(x,-d*.33,-.16),'metal'))
        return combine(parts)
    if kind=='PARAPET':
        return combine([prism(p['polygon'],0,p['height_m'],'roof')])
    if kind=='SLAB':
        return union_prisms(p['polygons'],p.get('bottom',-.2),p.get('top',0),p.get('material','slab'))
    from building_creator.generators.facade.detail_modules import geometry as detail_geometry
    return detail_geometry(p)


def geometry(component,doc):
    p=component['parameters']
    if p['kit_kind']=='WALL':
        holes=[c['parameters']['facade_rect'] for c in doc['components'].values()
               if c.get('host_id')==component['component_id'] and c['component_type']=='OPENING'
               and not c['parameters'].get('population_suppressed')]
        return wall(p,holes)
    return deepcopy(_cached(canonical_json({k:v for k,v in p.items()
                           if k not in ('rule_values','facade_rect','edge_id','floor','resolved_detail_density')})))
