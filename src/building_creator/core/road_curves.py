"""Explicit cubic handles on existing road segments; pure derived tessellation."""
from copy import deepcopy
from functools import lru_cache
import math

KEY='org.buildingcreator.road_curves'
VERSION='1.0.0'
ENVIRONMENT_VERSION='1.23.0'
ERROR=.005  # Maximum control-hull distance from the realized chord, in meters.
MAX_SEGMENTS=512


def data(road):return road.get('extensions',{}).get(KEY)
def known(value):return isinstance(value,dict) and value.get('version')==VERSION
def segments(road):return (data(road) or {}).get('segments',{})
def curved(road,sid):return sid in segments(road)


def _editable(value):
    if any(value.get(k) for k in ('locked','detached','user_modified','overrides','attachments')):
        raise ValueError('잠금·분리·사용자 수정·부착물이 있는 곡선 핸들을 먼저 보존하세요.')


def controls(road,sid):
    if sid not in road.get('segment_ids',[]):raise ValueError('선택한 기존 곡선 구간 참조가 끊어졌습니다: '+str(sid))
    i=road['segment_ids'].index(sid);p,q=road['points'][i:i+2]
    item=segments(road).get(sid)
    return (deepcopy(item['handle_start']),deepcopy(item['handle_end'])) if item else (
        [p[k]+(q[k]-p[k])/3 for k in range(3)],
        [p[k]+2*(q[k]-p[k])/3 for k in range(3)])


def edit(road,sid,start,end,*,linear=False):
    old=data(road)
    if KEY in road.get('extensions',{}) and not known(old):raise ValueError('미지원 곡선 데이터를 덮어쓰지 않습니다.')
    if sid not in road.get('segment_ids',[]):raise ValueError('기존 구간을 명시적으로 선택하세요: '+str(sid))
    value=deepcopy(old or {'version':VERSION,'segments':{},'retired_shapes':[]});_editable(value)
    previous=value['segments'].get(sid)
    if previous:_editable(previous)
    if linear:
        if not previous:raise ValueError('선택 구간은 이미 직선입니다: '+sid)
        value.setdefault('retired_shapes',[]).append({'segment_id':sid,'shape':value['segments'].pop(sid)})
    else:
        i=road['segment_ids'].index(sid);item=deepcopy(previous or {})
        item.update(point_ids=road['point_ids'][i:i+2],handle_start=list(start),handle_end=list(end))
        value['segments'][sid]=item
    road.setdefault('extensions',{})[KEY]=value
    validate(road)


def moved(road,pid,delta):
    """An endpoint owns its adjoining tangent handles; retain every other field."""
    value=data(road)
    if value is None:return
    if not known(value):raise ValueError('미지원 곡선 핸들을 이동하지 않습니다.')
    _editable(value)
    for item in value['segments'].values():
        if pid not in item['point_ids']:continue
        _editable(item)
        name='handle_start' if item['point_ids'][0]==pid else 'handle_end'
        item[name]=[item[name][k]+delta[k] for k in range(3)]


def transform(road,convert):
    """Transform only known coordinates, including declared historical shapes."""
    result=deepcopy(road);result['points']=[convert(p) for p in road['points']]
    reframe_handles(result,convert)
    return result


def reframe_handles(road,convert):
    value=data(road)
    if value is not None:
        if not known(value):raise ValueError('미지원 곡선의 좌표를 추측해 바꾸지 않습니다.')
        for item in [*value['segments'].values(),*(x['shape'] for x in value.get('retired_shapes',[]))]:
            for name in ('handle_start','handle_end'):item[name]=convert(item[name])


def remap(value,mapping):
    result=deepcopy(value)
    if not known(result):raise ValueError('미지원 곡선 참조를 추측해서 가져오지 않습니다.')
    result['segments']={mapping.get(sid,sid):item for sid,item in result['segments'].items()}
    for item in [*result['segments'].values(),*(x['shape'] for x in result.get('retired_shapes',[]))]:
        item['point_ids']=[mapping.get(pid,pid) for pid in item['point_ids']]
    for item in result.get('retired_shapes',[]):item['segment_id']=mapping.get(item['segment_id'],item['segment_id'])
    return result


def _distance(p,a,b):
    delta=[b[k]-a[k] for k in range(3)];length=sum(v*v for v in delta)
    t=max(0.,min(1.,sum((p[k]-a[k])*delta[k] for k in range(3))/length)) if length else 0.
    return math.dist(p,[a[k]+t*delta[k] for k in range(3)])


@lru_cache(maxsize=512)
def sample(p,a,b,q):
    """Deterministic de Casteljau refinement; reject rather than lower quality."""
    out=[p]
    def half(x,y):return tuple((x[k]+y[k])/2 for k in range(3))
    def visit(p,a,b,q,depth):
        error=max(_distance(a,p,q),_distance(b,p,q))
        if depth>=3 and error<=ERROR:out.append(q);return
        if depth>=8:raise ValueError('곡선의 5mm 형상 오차를 256분할 안에서 보장할 수 없습니다. 핸들을 명시적으로 완화하세요.')
        x,y,z=half(p,a),half(a,b),half(b,q);u,v=half(x,y),half(y,z);m=half(u,v)
        visit(p,x,u,m,depth+1);visit(m,v,z,q,depth+1)
    visit(p,a,b,q,0)
    return tuple(out)


def validate(road):
    if KEY not in road.get('extensions',{}):return
    value=data(road)
    if not known(value) or not isinstance(value.get('segments'),dict) or not isinstance(value.get('retired_shapes',[]),list):raise ValueError('지원하지 않거나 잘못된 곡선 형식입니다. 원본을 유지합니다.')
    if not 2<=len(road['points'])<=128:raise ValueError('도로의 원본 제어점은 2–128개입니다.')
    from building_creator.core.values import validate_id
    for record in value.get('retired_shapes',[]):
        if not isinstance(record,dict) or not isinstance(record.get('shape'),dict):raise ValueError('곡선 보관 기록의 형식을 보존할 수 없습니다.')
        validate_id(record.get('segment_id'),'rdseg');item=record['shape']
        if not isinstance(item.get('point_ids'),list) or len(item['point_ids'])!=2:raise ValueError('곡선 보관 기록의 끝점 참조가 잘못됐습니다.')
        for pid in item['point_ids']:validate_id(pid,'rdpt')
        if any(not isinstance(v,list) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) for v in (item.get('handle_start'),item.get('handle_end'))):raise ValueError('곡선 보관 기록의 핸들 형식을 보존할 수 없습니다.')
    ids=road.get('segment_ids',[])
    for sid,item in value['segments'].items():
        if sid not in ids:raise ValueError('곡선의 안정적 구간 참조가 끊어졌습니다: '+sid)
        i=ids.index(sid)
        if not isinstance(item,dict) or item.get('point_ids')!=road.get('point_ids',[])[i:i+2]:raise ValueError('곡선의 끝점 ID 대응을 보존할 수 없습니다: '+sid)
        p,q=road['points'][i:i+2];a,b=item.get('handle_start'),item.get('handle_end')
        if any(not isinstance(v,list) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) for v in (a,b)):raise ValueError('유한한 두 XYZ 곡선 핸들을 명시하세요: '+sid)
        length=math.dist(p[:2],q[:2])
        if length<1:raise ValueError('곡선 구간의 양 끝점은 수평 1m 이상 떨어져야 합니다: '+sid)
        axis=[(q[k]-p[k])/length for k in (0,1)]
        t=lambda v:sum((v[k]-p[k])*axis[k] for k in (0,1))/length
        if not .01<=t(a)<=t(b)<=.99:raise ValueError('곡선 핸들은 구간 진행의 1–99% 안에서 순서대로 놓으세요. 되접힘·루프를 추측해 수정하지 않습니다: '+sid)
        for x,y in zip((p,a,b),(a,b,q)):
            along=sum((y[k]-x[k])*axis[k] for k in (0,1))
            if abs(y[2]-x[2])>.1*along+1e-10:raise ValueError('곡선 종단 경사는 진행 거리 기준 10% 이하여야 합니다: '+sid)
        sample(*(tuple(v) for v in (p,a,b,q)))
    if sum(len(sample(*(tuple(v) for v in (road['points'][i],*controls(road,sid),road['points'][i+1]))))-1 if sid in value['segments'] else 1 for i,sid in enumerate(ids))>MAX_SEGMENTS:
        raise ValueError('한 도로의 실제 곡선/직선 분할이 512개를 넘습니다. 품질을 낮추지 않습니다.')


def evaluated(road):
    if not segments(road):return road
    points=[]
    for i,sid in enumerate(road['segment_ids']):
        p,q=road['points'][i:i+2]
        row=sample(*(tuple(v) for v in (p,*controls(road,sid),q))) if curved(road,sid) else (p,q)
        points.extend([list(v) for v in (row if not points else row[1:])])
    result=dict(road,points=points,extensions={k:v for k,v in road.get('extensions',{}).items() if k!=KEY},_curve_surface=True)
    return result


def validate_document(document):
    for rid,road in document.data['roads'].items():
        if KEY not in road.get('extensions',{}):continue
        if document.data['version'] not in (ENVIRONMENT_VERSION,'1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0') and not document._local:raise ValueError('곡선에는 명시적인 Environment1.23이 필요합니다: '+rid)
        validate(road)
