"""Actual0.8.50 collision loop retained as a focused behavioral oracle."""
import math
from building_creator.core.values import digest
from building_creator.core.parcels import contains_polygon,root,world_polygon
from building_creator.core.frames import point
from building_creator.core.regions import overlap
from building_creator.core.fences import rectangle

def collisions(d,f,parts):
    from building_creator.core.environment import polygon_distance
    from building_creator.core.vegetation import rows,plant_radius
    p=d['parcels'][f['parcel_id']];frame=d['frames'][f['frame_id']]
    for v in parts:
        poly=v.get('clearance_polygon',v['footprint']);lo=[min(q[i] for q in poly) for i in (0,1)];hi=[max(q[i] for q in poly) for i in (0,1)]
        from building_creator.core.shared_fences import contains as shared_contains
        if not (shared_contains(d,f,poly) if f.get('shared') else contains_polygon(p['polygon'],poly)):raise ValueError('담장 부품·통과 여유가 필지 범위 밖입니다: '+v['part_id'])
        for sid,s in d['sites'].items():
            if root(d,s['ground_id'])!=root(d,f['ground_id']):continue
            target=[point(frame,q,inverse=True) for q in world_polygon(d,s)]
            if overlap(poly,target)>1e-7:raise ValueError('담장·대문 통과 여유가 보호 대지와 충돌합니다: '+sid+' / '+v['part_id'])
            # Gate leaves reserve motion beside the access. Every solid fence
            # part must leave the established 2.1m access corridor unobstructed.
            if v['role'] not in ('SWING','SLIDE'):
                path=[point(frame,point(d['frames'][s['frame_id']],q),inverse=True) for q in s.get('access',[])]
                if any(overlap(poly,rectangle(a,b,1.05))>1e-7 for a,b in zip(path,path[1:]) if math.dist(a[:2],b[:2])>1e-8):raise ValueError('담장이 기존 진입로 통과 공간을 막습니다: '+sid+' / '+v['part_id'])
        for settings in d['vegetation'].values():
            other=d['frames'][settings['frame_id']]
            for kind,row in rows(settings):
                q=point(frame,point(other,row[:3]),inverse=True);radius=plant_radius(kind,row[3])
                if all(lo[i]-radius<q[i]<hi[i]+radius for i in (0,1)) and polygon_distance(*q[:2],poly)<radius-1e-6:raise ValueError('담장·대문 여유가 기존 식생과 충돌합니다: '+str(row[6] if len(row)>6 else digest(row)))
