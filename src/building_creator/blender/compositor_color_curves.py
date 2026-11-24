"""Exact native output curves; shared shader curve transport, never source edits."""
import math
import bpy
from building_creator.blender.material_resources import _curves,_restore_curves,_SKIP


def capture(mapping):
    return None if mapping is None else {'version':1,**_curves(mapping)}


def _properties(record,kind):
    fields={p.identifier:p for p in kind.bl_rna.properties if p.identifier not in _SKIP and not p.is_readonly and p.type in ('BOOLEAN','INT','FLOAT','STRING','ENUM')}
    if not isinstance(record,dict) or set(record)!=set(fields):raise ValueError('출력 커브의 미지/누락 native 필드를 생략하지 않습니다.')
    for key,prop in fields.items():
        current=record[key];array=getattr(prop,'is_array',False);values=current if array else [current]
        if array and (not isinstance(current,(list,tuple)) or len(current)!=prop.array_length):raise ValueError('출력 커브의 native 벡터 길이가 다릅니다: '+key)
        for value in values:
            if prop.type=='FLOAT' and (type(value) not in (int,float) or not math.isfinite(value) or not prop.hard_min<=value<=prop.hard_max):raise ValueError('출력 커브의 값이 native 범위 밖입니다: '+key)
            if prop.type=='BOOLEAN' and type(value) is not bool:raise ValueError('출력 커브에 실제 bool 값이 필요합니다: '+key)
            if prop.type=='ENUM' and value not in {item.identifier for item in prop.enum_items}:raise ValueError('출력 커브의 native 열거값이 다릅니다: '+key)


def validate(record):
    if not isinstance(record,dict) or set(record)!={'version','properties','curves'} or record['version']!=1:raise ValueError('새 출력 커브 형식은 먼저 보존하세요.')
    _properties(record['properties'],bpy.types.CurveMapping)
    curves=record['curves']
    if not isinstance(curves,list) or len(curves)!=4:raise ValueError('출력 커브에는 실제 native RGB/통합4채널이 필요합니다.')
    point_type=bpy.types.CurveMapPoint;location=point_type.bl_rna.properties['location'];handles={item.identifier for item in point_type.bl_rna.properties['handle_type'].enum_items}
    for row in curves:
        if not isinstance(row,dict) or set(row)!={'properties','points'}:raise ValueError('출력 커브 채널의 미지 데이터를 생략하지 않습니다.')
        _properties(row['properties'],bpy.types.CurveMap);points=row['points']
        if not isinstance(points,list) or not 2<=len(points)<=1024:raise ValueError('출력 커브 점 개수를 확인하세요.')
        previous=-math.inf
        for point in points:
            if not isinstance(point,(list,tuple)) or len(point)!=2:raise ValueError('출력 커브의 점/핸들 자료형이 다릅니다.')
            xy,handle=point
            if not isinstance(xy,(list,tuple)) or len(xy)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) or not location.hard_min<=v<=location.hard_max for v in xy) or handle not in handles or xy[0]<previous:raise ValueError('출력 커브의 위치·순서·핸들을 확인하세요.')
            previous=xy[0]


def restore(mapping,record):
    validate(record)
    # Set a containing clip rectangle first, before the existing exact native
    # point/handle restoration. This avoids clamping a translated rectangle.
    props=record['properties']
    mapping.clip_max_x=max(mapping.clip_max_x,props['clip_min_x'],props['clip_max_x']);mapping.clip_max_y=max(mapping.clip_max_y,props['clip_min_y'],props['clip_max_y'])
    _restore_curves(mapping,{k:v for k,v in record.items() if k!='version'})
    if capture(mapping)!=record:raise ValueError('출력 커브의 실제 native 점·핸들·범위가 복사 기록과 다릅니다.')
