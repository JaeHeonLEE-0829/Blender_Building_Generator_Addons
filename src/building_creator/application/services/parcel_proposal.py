"""Pure parcel command preparation from captured values, not Blender settings."""
import json,math
from types import SimpleNamespace
from building_creator.application.commands.parcels import edit,shape
from building_creator.core.frames import point

FIELDS=('region_selection_id','parcel_selection_id','parcel_operation','parcel_shape','parcel_name','parcel_center','parcel_width','parcel_depth','parcel_top_width','parcel_yaw','parcel_polygon','parcel_index','parcel_position','parcel_merge_selection_id','parcel_cut_edge_a','parcel_cut_edge_b','parcel_cut_t_a','parcel_cut_t_b','frontage_road_id','frontage_first','frontage_last','frontage_side','frontage_offset','frontage_count','frontage_width','frontage_depth','frontage_setback','frontage_gap','frontage_boundary','frontage_entry','parcel_joint_ids','water_edge_id')


def compute(before,city,values,sample=None):
    s=SimpleNamespace(**values)
    if before is None:raise ValueError('먼저 환경과 기존 구역을 만드세요.')
    if s.parcel_operation in ('FRONTAGE','WATER_FRONTAGE'):
        if s.parcel_operation=='WATER_FRONTAGE':
            from building_creator.application.commands.water_frontage import propose
            identity=s.water_edge_id
        else:
            from building_creator.application.commands.road_frontage import propose
            identity=s.frontage_road_id
        desired,town,report=propose(before,city,s.region_selection_id,identity,first=s.frontage_first,last=s.frontage_last,side=s.frontage_side,offset=s.frontage_offset,count=s.frontage_count,width=s.frontage_width,depth=s.frontage_depth,setback=s.frontage_setback,gap=s.frontage_gap,boundary_setback=s.frontage_boundary,entry_angle=s.frontage_entry,name=s.parcel_name)
        return desired,town,report
    points=None
    if s.parcel_operation=='CREATE':
        if s.parcel_shape=='POLYGON':
            try:points=json.loads(s.parcel_polygon)
            except (ValueError,TypeError):raise ValueError('다각형은 월드 XY 배열 [[x,y], ...]로 입력하세요.')
            from building_creator.core.regions import validate_polygon
            validate_polygon(points)
        else:points=shape(s.parcel_shape,list(s.parcel_center),s.parcel_width,s.parcel_depth,s.parcel_top_width,math.radians(s.parcel_yaw))
    cut=None
    if s.parcel_operation=='SPLIT':
        parcel=before.data.get('parcels',{}).get(s.parcel_selection_id)
        if not parcel:raise ValueError('분할할 기존 필지를 명시적으로 선택하세요.')
        poly=parcel['polygon'];cut=[]
        for edge,t in ((s.parcel_cut_edge_a,s.parcel_cut_t_a),(s.parcel_cut_edge_b,s.parcel_cut_t_b)):
            if not 1<=edge<=len(poly):raise ValueError('분할선의 경계 선분 번호가 범위 밖입니다.')
            a,b=poly[edge-1],poly[edge%len(poly)]
            cut.append(point(before.data['frames'][parcel['frame_id']],[a[i]+t*(b[i]-a[i]) for i in range(2)]))
    try:joint=json.loads(getattr(s,'parcel_joint_ids','[]'))
    except (ValueError,TypeError):raise ValueError('공유 담장 공동 대응 필지 목록을 명시적으로 선택하세요.')
    if not isinstance(joint,list) or any(type(v) is not str for v in joint) or len(set(joint))!=len(joint):raise ValueError('공유 담장 공동 대응 대상은 중복 없는 기존 필지 목록입니다.')
    desired,town,report=edit(before,city,s.region_selection_id,s.parcel_selection_id,s.parcel_operation,kind=s.parcel_shape,points=points,index=s.parcel_index-1,position=list(s.parcel_position),name=s.parcel_name,cut=cut,merge_id=s.parcel_merge_selection_id,sample=sample,joint_parcel_ids=joint)
    return desired,town,report
