"""Actual asset-section matching across authoritative parcel-cut joins."""
import math
import struct

from building_creator.core.fence_seams import joins, plane, distance
from building_creator.core.fences import layout


def pair(data, fence_id, part_id):
    fence=data.get('fences',{}).get(fence_id)
    if not fence:raise ValueError('기존 담장을 선택하세요: '+fence_id)
    part=next((p for p in layout(data,fence) if p['part_id']==part_id),None)
    if not part or not part.get('seam_point_id'):raise ValueError('절단 접합 마감 부품을 명시적으로 선택하세요: '+part_id)
    join=joins(fence)[part['seam_point_id']];other=data['fences'].get(join['other_fence_id'])
    if not other:raise ValueError('반대쪽 접합 담장이 끊어졌습니다: '+join['other_fence_id'])
    opposite=next((p for p in layout(data,other) if p.get('seam_point_id')==join['other_point_id']),None)
    if not opposite:raise ValueError('반대쪽 접합 마감 부품이 없습니다: '+join['other_point_id'])
    return [(fence,part),(other,opposite)]


def validate(data):
    from building_creator.core.fence_assets import KEY
    from building_creator.generators.fence_assets import clipped_panel
    from building_creator.generators.fences import geometry
    done=set()
    for fid,fence in data.get('fences',{}).items():
        binding=fence.get('extensions',{}).get(KEY,{})
        if binding.get('version') not in ('1.8.0','1.9.0'):continue
        for part in layout(data,fence):
            if not part.get('seam_point_id') or part['part_id'] not in binding['panels']:continue
            members=pair(data,fid,part['part_id']);identity=frozenset((f['fence_id'],p['part_id']) for f,p in members)
            if identity in done:continue
            done.add(identity);clip=plane(data,fence,part['seam_point_id']);scale=math.dist(clip['a'],clip['b']);sections=[]
            for f,p in members:
                assets=f.get('extensions',{}).get(KEY,{});record=assets.get('panels',{}).get(p['part_id']);samples=f['samples'][p['part_id']]
                g=clipped_panel(record,p,samples,f['fence_id'],assets.get('modes',{}).get(p['part_id'])) if record else geometry(p,samples)
                # Compare complete polygon boundaries on the cut plane. A
                # topology we cannot match exactly stays an explicit refusal.
                polygons=[];heights=[]
                for face in g['faces']:
                    points=[g['vertices'][i] for i in face]
                    if not all(abs(distance(clip,v))/scale<=1e-8 for v in points):continue
                    heights.extend(v[2] for v in points)
                    polygons.append(tuple(sorted(tuple(round(x,8) for x in v) for v in points)))
                if record and polygons:
                    # Blender stores mesh coordinates and height RNA as float32.
                    # Compare those actual representable limits: 1.2 in an asset
                    # and 1.2000000476837158 read from RNA realize identically.
                    f32=lambda x:struct.unpack('f',struct.pack('f',x))[0]
                    if f32(min(heights))>f32(min(samples)) or f32(max(heights))<f32(max(samples)+p['height']):
                        raise ValueError('접합 사용자 자산의 실제 높이가 담장·접지에 닿지 않습니다: '+p['part_id']+' / 실제 '+repr((min(heights),max(heights)))+' / 필요 '+repr((min(samples),max(samples)+p['height'])))
                sections.append(sorted(polygons))
            if not sections[0] or sections[0]!=sections[1]:
                raise ValueError('절단 접합 양쪽의 실제 단면이 일치하지 않습니다: '+' / '.join(f['fence_id']+':'+p['part_id'] for f,p in members))
