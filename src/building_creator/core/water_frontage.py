"""Water-edge frontage references on ordinary parcels; never road authority."""
import math
from copy import deepcopy
from building_creator.core.water_network import route,known,FIELDS

KEY='org.buildingcreator.water_frontage'
VERSION='1.0.0'
ENVIRONMENT_VERSION='1.42.0'


def selected(data,region_id,edge_id):
    region=data.get('regions',{}).get(region_id);edge=data.get('water_edges',{}).get(edge_id)
    if region is None or edge is None or not known(edge):raise ValueError('기존 구역과 실제 수로 구간을 명시적으로 선택하세요: '+str(region_id)+' / '+str(edge_id))
    if region['kind']!='COUNTRYSIDE' or edge.get('kind')!='CHANNEL':raise ValueError('이번 수로 전면은 기존 시골 구역의 일반 수로에서 지원합니다. 낙차를 전면으로 추측하지 않습니다: '+edge_id)
    if edge.get('region_id')!=region_id or any(region.get(k)!=edge.get(k) for k in ('ground_id','owner_id','frame_id')):raise ValueError('수로·구역의 지면·소유자·좌표계가 다릅니다: '+edge_id+' / '+region_id)
    ground=data['grounds'][region['ground_id']]
    if ground['kind']!='TERRAIN' or ground.get('surface_version',1)<2 or ground.get('applications') or ground.get('application_target'):raise ValueError('수로 전면은 환경 소유 삼각형 지형에서 지원합니다. 외부·연결·적용 지면은 변경하지 않습니다: '+region['ground_id'])
    scope=[(region_id,region),(edge_id,edge),(region['ground_id'],ground),(region['frame_id'],data['frames'][region['frame_id']]),(region['owner_id'],data.get('villages',{}).get(region['owner_id'],{}))]
    scope.extend((nid,data.get('water_nodes',{}).get(nid,{})) for nid in (edge['source_id'],edge['target_id']))
    for identity,value in scope:
        if any(value.get(k) for k in ('locked','detached','user_modified','overrides')) or value.get('attachments'):raise ValueError('잠금·분리·사용자 수정·부착물을 보존합니다: '+str(identity))
    return region,edge


def path_ids(edge):return [edge['source_id'],*edge['point_ids'],edge['target_id']]


def initial_yaw(data,parcel,shape):
    """Initial world pose only; later explicit rotations remain user owned."""
    validate_reference(data,parcel);direction=parcel['extensions'][KEY]['entry']['direction']
    return math.atan2(direction[1],direction[0])+data['frames'][parcel['frame_id']]['yaw']-shape.get('angle',0)-shape.get('front',-math.pi/2)


def edge_half_width(edge):return edge['width']/2+edge['bank_width']+edge['wet_width']


def candidates(data,edge,first,last,side,offset,count,width,depth,setback,gap,entry_angle):
    from building_creator.core.road_frontage import candidates as strip_candidates
    if type(setback) not in (int,float) or not math.isfinite(setback) or setback<.25:raise ValueError('수로 하상·강변 바깥의 전면 이격은25cm 이상이어야 합니다.')
    # This unpersisted value only shares straight-strip geometry arithmetic.
    # No road ID, document record, ownership or Blender realization is created.
    values={'points':route(data,edge),'width':2*edge_half_width(edge),'sidewalk':0.}
    try:result=strip_candidates(values,first,last,side,offset,count,width,depth,setback,gap,entry_angle)
    except ValueError as exc:raise ValueError(str(exc).replace('도로','수로')) from None
    for value in result:
        value['entry']['bank_edge']=value['entry'].pop('road_edge');value['reasons']=[r.replace('도로','수로') for r in value['reasons']]
    return result


def bind(data,edge_id,candidate,*,side,setback,width,depth):
    edge=data['water_edges'][edge_id];index=candidate['segment']-1;ids=path_ids(edge);path=route(data,edge)
    return {'version':VERSION,'water_edge_id':edge_id,'side':side,'span':deepcopy(candidate['span']),'width':width,'depth':depth,'bank_setback':setback,'entry':deepcopy(candidate['entry']),
            'binding':{'point_ids':ids[index:index+2],'points':deepcopy(path[index:index+2]),'kind':edge['kind'],'width':edge['width'],'bank_width':edge['bank_width'],'wet_width':edge['wet_width']}}


def resolve(data,parcel):
    """Read the actual selected segment; historical values never replace it."""
    value=parcel.get('extensions',{}).get(KEY)
    if not isinstance(value,dict) or value.get('version')!=VERSION:raise ValueError('미지원 수로 전면 기록을 보존합니다.')
    edge_id=value.get('water_edge_id');edge=data.get('water_edges',{}).get(edge_id)
    if edge is None or not known(edge):raise ValueError('필지의 실제 수로 참조가 끊어졌습니다. 가까운 도로·수로로 대체하지 않습니다: '+str(edge_id))
    if edge['kind']!='CHANNEL' or any(edge.get(k)!=parcel.get(k) for k in FIELDS):raise ValueError('필지·수로의 종류·구역·지면·소유자·프레임을 유지하세요: '+edge_id)
    try:ids=path_ids(edge);path=route(data,edge)
    except (KeyError,TypeError):raise ValueError('수로 전면의 실제 연결점·제어점 참조가 끊어졌습니다: '+edge_id)
    binding=value.get('binding',{})
    if not isinstance(binding,dict):raise ValueError('수로 전면의 연결 기록 형식이 잘못됐습니다: '+edge_id)
    pair=binding.get('point_ids');index=next((i for i in range(len(ids)-1) if ids[i:i+2]==pair),None)
    if index is None or path[index:index+2]!=binding.get('points') or any(edge.get(k)!=binding.get(k) for k in ('kind','width','bank_width','wet_width')):raise ValueError('필지가 참조하는 수로 점·수위·하상/강변 폭이 변경됐습니다. 전면을 추측해 재연결하지 않습니다: '+edge_id)
    return edge,index


def validate_reference(data,parcel):
    from building_creator.core.environment import segment_distance,polygon_distance
    from building_creator.core.road_frontage import KEY as ROAD_FRONTAGE
    value=parcel.get('extensions',{}).get(KEY)
    if value is None:return
    if ROAD_FRONTAGE in parcel.get('extensions',{}):raise ValueError('한 필지의 도로·수로 전면을 중복 지정하지 않습니다. 명시적 전환이 필요합니다.')
    edge,index=resolve(data,parcel);entry=value.get('entry',{})
    if not isinstance(entry,dict):raise ValueError('수로 전면의 진입 기록 형식이 잘못됐습니다: '+value['water_edge_id'])
    front=entry.get('front');target=entry.get('bank_edge');direction=entry.get('direction')
    if any(not isinstance(p,(list,tuple)) or len(p)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in p) for p in (front,target,direction)):raise ValueError('수로 전면의 유한한 진입점·방향을 명시하세요: '+value['water_edge_id'])
    a,b=route(data,edge)[index:index+2];length=math.dist(a[:2],b[:2]);half=edge_half_width(edge);side=value.get('side')
    if length<.05 or side not in ('LEFT','RIGHT') or abs(math.hypot(*direction)-1)>1e-7:raise ValueError('수로 전면의 선분·좌우 방향이 잘못됐습니다: '+value['water_edge_id'])
    normal=[-(b[1]-a[1])/length,(b[0]-a[0])/length];sign=1 if side=='LEFT' else -1;shore=[[p[i]+normal[i]*half*sign for i in (0,1)] for p in (a,b)]
    if segment_distance(*target,*shore)[0]>1e-7 or abs(polygon_distance(*front,parcel['polygon']))>1e-7:raise ValueError('수로 강변 접속점 또는 필지 전면 경계가 변경됐습니다: '+value['water_edge_id'])
    distance=math.dist(front,target)
    if distance<.25 or math.dist([front[i]+direction[i]*distance for i in (0,1)],target)>1e-7:raise ValueError('수로 전면의 진입 방향·이격이 안전하지 않습니다: '+value['water_edge_id'])
    if polygon_distance(front[0]-direction[0]*.05,front[1]-direction[1]*.05,parcel['polygon'])>=0:raise ValueError('수로 전면에서 필지 내부로 통과할 공간이 없습니다: '+value['water_edge_id'])
    from building_creator.core.water_surface import layout
    from building_creator.core.parcels import root,world_polygon
    from building_creator.core.frames import point
    from building_creator.core.regions import overlap
    poly=world_polygon(data,parcel)
    for water in layout(data).values():
        if root(data,water['ground_id'])==root(data,parcel['ground_id']) and overlap(poly,[point(data['frames'][water['frame_id']],p) for p in water['outline']])>1e-7:raise ValueError('수로 전면 필지가 실제 하상·강변·접합부를 침범합니다: '+value['water_edge_id']+' / '+water['identity'])
