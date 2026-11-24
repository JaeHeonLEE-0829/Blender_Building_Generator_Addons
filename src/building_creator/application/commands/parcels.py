from building_creator.core.environment import latest_version
"""Explicit parcel proposals, without terrain or placement side effects."""
from copy import deepcopy
import math
from building_creator.application.commands.village import upgrade
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.frames import point
from building_creator.core.parcels import VERSION,editable,contains_polygon
from building_creator.core.values import new_id,canonical_json

def shape(kind,center,width,depth,top_width,yaw,points=None):
    if kind=='POLYGON':return deepcopy(points)
    if kind not in ('RECTANGLE','TRAPEZOID'):raise ValueError('지원하지 않는 필지 형상입니다.')
    if not all(math.isfinite(v) and v>=.01 for v in (width,depth,top_width)):raise ValueError('필지 치수는 1cm 이상이어야 합니다.')
    top=width if kind=='RECTANGLE' else top_width
    c,s=math.cos(yaw),math.sin(yaw)
    return [[center[0]+c*x-s*y,center[1]+s*x+c*y] for x,y in ((-width/2,-depth/2),(width/2,-depth/2),(top/2,depth/2),(-top/2,depth/2))]

def edit(environment,city,region_id,parcel_id,action,*,kind='RECTANGLE',points=None,index=0,position=None,name='필지',cut=None,merge_id=None,sample=None,joint_parcel_ids=()):
    from building_creator.core.city import CityDocument
    if city is None:city=CityDocument()
    env,town=upgrade(environment,city);d=env.to_dict();d['version']=latest_version(d['version'],VERSION);d.setdefault('parcels',{})
    if action in ('SPLIT','MERGE'):return topology(env,town,parcel_id,action,cut=cut,merge_id=merge_id,sample=sample,joint_parcel_ids=joint_parcel_ids)
    before=None
    if action=='CREATE':
        r=d['regions'].get(region_id)
        if r is None:raise ValueError('기존 구역을 명시적으로 선택하세요.')
        parcel_id=new_id('parcel');p={k:r[k] for k in ('ground_id','frame_id','owner_id')}
        p.update(region_id=region_id,name=name,shape=kind,polygon=[point(d['frames'][r['frame_id']],v,inverse=True) for v in points],point_ids=[new_id('ppt') for _ in points],extensions={})
        editable(d,p);d['parcels'][parcel_id]=p
    else:
        p=d['parcels'].get(parcel_id)
        if p is None:raise ValueError('편집할 필지를 명시적으로 선택하세요.')
        editable(d,p);before=deepcopy(p)
        refs=[sid for sid,s in d['sites'].items() if s.get('parcel_id')==parcel_id]
        if refs:raise ValueError('사용 중인 필지의 경계·삭제는 차단합니다. 대지 참조 보존: '+', '.join(refs))
        if action=='REMOVE':del d['parcels'][parcel_id]
        else:
            if not 0<=index<len(p['polygon']):raise ValueError('필지 경계 점 번호가 범위 밖입니다.')
            if action=='MOVE':p['polygon'][index]=point(d['frames'][p['frame_id']],position,inverse=True)
            elif action=='ADD':
                p['polygon'].insert(index+1,point(d['frames'][p['frame_id']],position,inverse=True));p['point_ids'].insert(index+1,new_id('ppt'))
            elif action=='DELETE':p['polygon'].pop(index);p['point_ids'].pop(index)
            else:raise ValueError('지원하지 않는 필지 작업입니다.')
            p['shape']='POLYGON'
    d['revision']=env.data['revision']+1;desired=EnvironmentDocument(d)
    from building_creator.core.cultivation import assert_change
    assert_change(env,desired)
    return desired,town,[{'parcel_id':parcel_id,'before':before,'after':deepcopy(d['parcels'].get(parcel_id)),'action':action}]


def _metadata(a,b,path=''):
    """Union disjoint extension values; never choose a winner for conflicts."""
    result=deepcopy(a)
    for k,v in b.items():
        label=path+'.'+k if path else k
        if k not in result:result[k]=deepcopy(v)
        elif isinstance(result[k],dict) and isinstance(v,dict):result[k]=_metadata(result[k],v,label)
        elif canonical_json(result[k])!=canonical_json(v):raise ValueError('병합 데이터 충돌: '+label+' · 원본 값을 보존합니다.')
    return result


def topology(environment,city,parcel_id,action,*,cut=None,merge_id=None,sample=None,joint_parcel_ids=()):
    import math
    from building_creator.core.parcel_topology import split,merge,cut_points
    from building_creator.core.regions import EPS
    if environment.read_only or city.read_only:raise ValueError('지원하지 않는 문서는 읽기 전용입니다.')
    d=environment.to_dict();parcels=d.get('parcels',{});p=parcels.get(parcel_id)
    if p is None:raise ValueError('분할·병합할 기존 필지를 명시적으로 선택하세요.')
    sources={parcel_id:deepcopy(p)};editable(d,p)
    if action=='SPLIT':
        if cut is None:raise ValueError('경계 위 두 점으로 분할선을 명시하세요.')
        local=[point(d['frames'][p['frame_id']],v,inverse=True) for v in cut_points(cut)]
        polys=split(p['polygon'],local);keys=[parcel_id,new_id('parcel')]
        results=[deepcopy(p),deepcopy(p)]
    elif action=='MERGE':
        q=parcels.get(merge_id)
        if q is None or merge_id==parcel_id:raise ValueError('서로 다른 병합 대상 필지를 명시적으로 선택하세요.')
        editable(d,q);sources[merge_id]=deepcopy(q)
        for k in ('region_id','ground_id','owner_id','frame_id'):
            if p.get(k)!=q.get(k):raise ValueError('병합 필지의 구역·지면·소유자·프레임 불일치: '+k+' · '+parcel_id+' / '+merge_id)
        polys=[merge(p['polygon'],q['polygon'])];keys=[parcel_id]
        # The selected parcel ID survives. Distinct labels are both retained.
        structural={'polygon','point_ids','shape','name'}
        if p.get('yard') or q.get('yard'):structural.add('yard')
        merged=_metadata({k:v for k,v in p.items() if k not in structural},{k:v for k,v in q.items() if k not in structural})
        merged['name']=p['name'] if p['name']==q['name'] else p['name']+' + '+q['name'];results=[merged]
    else:raise ValueError('지원하지 않는 필지 재편집입니다.')
    for key,item in sources.items():
        if item.get('user_modified') or item.get('overrides'):raise ValueError('사용자 수정 필지를 먼저 확인하세요: '+key)
    # Preserve every surviving old point ID. Only duplicated chord endpoints need new IDs.
    candidates=[(v,pid) for item in sources.values() for v,pid in zip(item['polygon'],item['point_ids'])];used=set()
    for result,poly in zip(results,polys):
        result.update(polygon=poly,shape='POLYGON',point_ids=[])
        for v in poly:
            pid=next((pid for q,pid in candidates if pid not in used and math.dist(q,v)<=EPS),None) or new_id('ppt')
            used.add(pid);result['point_ids'].append(pid)
    references=[]
    for sid,site in d['sites'].items():
        if site.get('parcel_id') not in sources:continue
        placements=[pid for pid,v in city.data['placements'].items() if v.get('site_id')==sid]
        if site.get('placement_id') is not None and site['placement_id'] not in placements:
            raise ValueError('사용 중인 대지의 배치 참조가 끊어졌습니다: '+sid+' / '+str(site['placement_id']))
        if any(x.get('locked') or x.get('detached') or x.get('user_modified') or x.get('overrides') for x in [site]+[city.data['placements'][k] for k in placements]):
            raise ValueError('잠금·분리·사용자 수정 대지/배치 참조: '+sid+' · '+', '.join(placements))
        for pid in placements:
            v=city.data['placements'][pid]
            if site.get('placement_id')!=pid or v.get('environment_id')!=environment.building_id or any(site.get(k)!=v.get(k) for k in ('owner_id','frame_id')):
                raise ValueError('대지·배치 참조가 일치하지 않습니다: '+sid+' / '+pid)
        fits=[key for key,result in zip(keys,results) if contains_polygon(result['polygon'],site['polygon'])]
        if len(fits)!=1:raise ValueError('보호 대지 전체를 한 결과 필지에 보존할 수 없습니다: '+sid+' · '+', '.join(placements))
        references.append({'site_id':sid,'before':site['parcel_id'],'after':fits[0],'placements':placements})
        site['parcel_id']=fits[0]  # No position, access path or protected height is changed.
    for key in sources:del parcels[key]
    for key,result in zip(keys,results):parcels[key]=result
    d['version']=latest_version(d['version'],VERSION);d['revision']=environment.data['revision']+1
    from building_creator.core.shared_boundary_topology import remap as map_shared
    shared=map_shared(environment.data,d,sources,keys,joint_parcel_ids=joint_parcel_ids)
    from building_creator.core.fence_topology import map_fences
    attachments=map_fences(environment.data,d,sources,keys,sample=sample,_mapped_shared_ids=shared['before_fence_ids'] if shared else ())
    if shared:
        if attachments:
            for field in ('before_fence_ids','after_fence_ids','affected_parcel_ids','retained_components','removed_components','new_components'):
                attachments[field]=list(dict.fromkeys([*attachments[field],*shared[field]]))
            attachments['parts'].extend(shared['parts']);attachments['shared_correspondence']=shared['shared_correspondence'];attachments['explicit_joint_parcel_ids']=shared['explicit_joint_parcel_ids']
        else:attachments=shared
    from building_creator.core.yard_topology import map_yards
    yard_changes=map_yards(environment.data,d,sources,keys)
    desired=EnvironmentDocument(d)
    old_points={pid for s in sources.values() for pid in s['point_ids']};new_points={pid for s in results for pid in s['point_ids']}
    changes={'retained':sorted(old_points&new_points),'retired':sorted(old_points-new_points),'created':sorted(new_points-old_points)}
    report=[{'parcel_id':key,'before':sources.get(key),'after':deepcopy(parcels.get(key)),'action':action,'references':deepcopy(references),'point_changes':changes,
             'cut_world':deepcopy(cut) if action=='SPLIT' else None} for key in dict.fromkeys([*sources,*keys])]
    if shared:
        for pid in shared['affected_parcel_ids']:
            if pid in sources or pid in keys:continue
            before=environment.data['parcels'][pid];after=d['parcels'][pid]
            if before!=after:raise ValueError('공유 담장 이웃 필지의 형상을 자동 변경하지 않습니다: '+pid)
            refs=[{'site_id':sid,'before':pid,'after':pid,'placements':[key for key,p in city.data['placements'].items() if p.get('site_id')==sid]} for sid,s in d['sites'].items() if s.get('parcel_id')==pid]
            report.append({'parcel_id':pid,'before':deepcopy(before),'after':deepcopy(after),'action':'REFERENCE','references':refs,'point_changes':{'retained':list(after['point_ids']),'retired':[],'created':[]}})
    if attachments:
        for row in report:row['attachment_changes']=deepcopy(attachments)
    if yard_changes:
        for row in report:row['yard_changes']=deepcopy(yard_changes)
    return desired,city,report
