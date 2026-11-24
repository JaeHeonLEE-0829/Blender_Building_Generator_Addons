"""Explicit authored paving, retained inside the existing parcel authority."""
from copy import deepcopy
from building_creator.core.environment import EnvironmentDocument,latest_version
from building_creator.core.values import new_id,digest
from building_creator.core.frames import point
from building_creator.core.yards import known,token,capture,FIELDS,patches,selected,assign,collection,ENVIRONMENT_VERSION,COLLECTION_FIELDS
from building_creator.application.commands.parcel_movement import protected

def propose(environment,city,pid,action,*,yard_id='',points=None,index=0,position=None,material='sidewalk',surface_triangles=(),industrial=None,service_connection=None):
    if environment.read_only or city is None or city.read_only:raise ValueError('편집 가능한 환경·도시 문서가 필요합니다.')
    d=environment.to_dict();p=d.get('parcels',{}).get(pid)
    if p is None:raise ValueError('마당의 기존 소속 필지를 명시적으로 선택하세요: '+pid)
    from building_creator.core.parcels import root
    protected([(pid,p),(p['region_id'],d['regions'][p['region_id']]),(p['owner_id'],d.get('villages',{}).get(p['owner_id'],{})),(p['ground_id'],d['grounds'][p['ground_id']]),(root(d,p['ground_id']),d['grounds'][root(d,p['ground_id'])])])
    envelope=deepcopy(p.get('yard'));frame=d['frames'][p['frame_id']]
    if 'yard' in p and not known(envelope):raise ValueError('미지 마당 데이터를 덮어쓰지 않습니다: '+pid)
    if collection(envelope):protected([(pid+' / 마당 묶음',envelope)])
    before=None if action=='CREATE' else deepcopy(selected(envelope,yard_id))
    values=list(patches(p.get('yard')))
    if action=='CREATE':
        y={'version':'1.0.0','yard_id':new_id('yard'),'polygon':[point(frame,v,inverse=True)[:2] for v in points],
           'point_ids':[new_id('ypt') for _ in points],'material':material,'extensions':{}}
        values.append(y)
    else:
        y=selected(p.get('yard'),yard_id);protected([(y['yard_id'],y)])
        if action in ('LINK_SERVICE','CLEAR_LINK'):
            from building_creator.application.commands.industrial_service import configure
            configure(d,p,y,service_connection,surface_triangles,remove=action=='CLEAR_LINK')
        elif action in ('SERVICE','CLEAR_SERVICE'):
            from building_creator.application.commands.industrial_clearance import configure
            configure(d,p,y,industrial,remove=action=='CLEAR_SERVICE')
        elif action=='REMOVE':
            if set(y)-FIELDS or y.get('extensions'):raise ValueError('삭제할 마당의 미지 데이터·부착물을 먼저 보존하세요: '+y['yard_id'])
            values=[v for v in values if v['yard_id']!=y['yard_id']]
            if not values and collection(envelope) and (set(envelope)-COLLECTION_FIELDS or envelope.get('extensions')):raise ValueError('마지막 마당의 묶음 미지 데이터·부착물을 먼저 보존하세요: '+pid)
        elif action=='STYLE':y['material']=material
        else:
            if not 0<=index<len(y['polygon']):raise ValueError('마당 경계 점 번호가 범위 밖입니다.')
            if action=='MOVE':y['polygon'][index]=point(frame,position,inverse=True)[:2]
            elif action=='ADD':y['polygon'].insert(index+1,point(frame,position,inverse=True)[:2]);y['point_ids'].insert(index+1,new_id('ypt'))
            elif action=='DELETE':
                # Opaque records may refer to this exact point ID. Retaining
                # the bytes while deleting its target would silently break an
                # unknown attachment; require an explicit supported mapping.
                if set(y)-FIELDS or y.get('extensions'):
                    raise ValueError('마당 점의 미지 데이터·부착물 참조를 먼저 확인하세요: '+y['yard_id']+' / '+y['point_ids'][index])
                y['polygon'].pop(index);y['point_ids'].pop(index)
            else:raise ValueError('지원하지 않는 마당 편집입니다: '+action)
    if action not in ('REMOVE','STYLE','SERVICE','CLEAR_SERVICE','LINK_SERVICE','CLEAR_LINK'):
        y['surface']=capture(y['polygon'],surface_triangles);y['surface_hash']=digest(y['surface']);y['support_token']=token(d,pid)
    assign(p,values,template=envelope)
    if p.get('yard')==envelope:raise ValueError('마당 변경이 없습니다. 중복 확정하지 않습니다: '+pid)
    d['version']=latest_version(d['version'],ENVIRONMENT_VERSION if collection(p.get('yard')) else '1.14.0')
    if action=='SERVICE':d['version']=latest_version(d['version'],'1.43.0')
    if action in ('LINK_SERVICE','CLEAR_LINK'):
        from building_creator.core.industrial_service import environment_version
        d['version']=latest_version(d['version'],environment_version(service_connection or {}))
    d['revision']+=1;desired=EnvironmentDocument(d)
    if desired.read_only:raise ValueError('미지원 마당/운용 기록은 읽기 전용으로 보존합니다.')
    return {'environment':desired,'city':city,'blocked':False,'report':{'action':action,'parcel_id':pid,'yard_id':y['yard_id'],'before':before,'after':None if action=='REMOVE' else deepcopy(y),'other_yards_preserved':[v['yard_id'] for v in values if v['yard_id']!=y['yard_id']],'reasons':[],'references':[{'parcel_id':pid}],'fixed':['건물·대지·도로·담장·대문·식생·지면 높이']}}
