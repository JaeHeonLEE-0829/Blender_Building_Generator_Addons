from building_creator.core.environment import latest_version
"""Boundary proposals: no terrain, plots, roads, placements or vegetation edits."""
from copy import deepcopy
import math
from building_creator.core.regions import polygon,promote,world,cluster,overlap,VERSION
from building_creator.core.frames import point
from building_creator.core.environment import EnvironmentDocument,bounds_of
from building_creator.core.values import new_id
from building_creator.application.commands.village import upgrade

FLAGS=('locked','detached','user_modified','overrides')

def prepared(environment,city):
    if city is None:
        from building_creator.core.city import CityDocument
        city=CityDocument()
        if environment.data.get('frames'):city=city.edited(lambda d:d.update(version='1.2.0'))
    return upgrade(environment,city)

def protected(d,keys):
    from building_creator.core.parcels import root
    for key in keys:
        item=d['regions'][key]
        dependencies=[(key,item),(item['owner_id'],d.get('villages',{}).get(item['owner_id'],{})),(item['ground_id'],d['grounds'][item['ground_id']]),(root(d,item['ground_id']),d['grounds'][root(d,item['ground_id'])])]
        for identity,value in dependencies:
            # Ground locks protect writes to physical terrain. Region annotations
            # never write it; detachment/overrides still invalidate its ownership.
            flags=FLAGS if value is item or identity==item['owner_id'] else FLAGS[1:]
            if any(value.get(k) for k in flags):raise ValueError('잠금·분리·사용자 수정된 구역/소유권을 먼저 보존하세요: '+identity)

def create(environment,city,ground_id,points,name='새 구역'):
    """One new owned polygon on an explicitly selected existing ground."""
    from building_creator.core.regions import validate_polygon
    from building_creator.core.parcels import root
    env,town=prepared(environment,city);d=env.to_dict();ground=d['grounds'].get(ground_id)
    if ground is None:raise ValueError('기존 지면 ID를 명시적으로 선택하세요: '+str(ground_id))
    validate_polygon(points)
    rid=new_id('region');frame=d['frames'][ground['frame_id']]
    local=[point(frame,p,inverse=True) for p in points]
    item={'ground_id':ground_id,'owner_id':ground['owner_id'],'frame_id':ground['frame_id'],'kind':'RESIDENTIAL','name':name,'polygon':local,'bounds':list(bounds_of(local)),'point_ids':[new_id('rpt') for _ in local],'extensions':{}}
    d['regions'][rid]=item;protected(d,[rid])
    for other,r in env.data['regions'].items():
        if root(d,r['ground_id'])!=root(d,ground_id):continue
        boundary=[point(d['frames'][r['frame_id']],q)[:2] for q in polygon(r)]
        if overlap(points,boundary)>1e-7:raise ValueError('기존 구역 내부와 겹칩니다. 기존 경계를 명시적으로 편집한 뒤 빈 영역에 생성하세요: '+other)
    d['version']=latest_version(d['version'],VERSION);d['revision']=env.data['revision']+1
    desired=EnvironmentDocument(d)
    report={'action':'CREATE','region_id':rid,'owner_id':item['owner_id'],'ground_id':ground_id,'frame_id':item['frame_id'],'before':[],'after':deepcopy(local),'changes':[{'point_id':pid,'before':None,'after':point(frame,p)[:2]} for pid,p in zip(item['point_ids'],local)],'relations_before':{},'relations_after':{}}
    return desired,town,[report]

def edit(environment,city,rid,action,index,position=None,target=None,tolerance=.5,include_neighbors=False,*,junction_id=None):
    env,city=prepared(environment,city);d=env.to_dict();before=deepcopy(d)
    if rid not in d['regions']:raise ValueError('편집할 구역을 명시적으로 선택하세요.')
    d['version']=latest_version(d['version'],VERSION);d.setdefault('region_junctions',{});promote(d,rid)
    r=d['regions'][rid]
    if not 0<=index<len(r['polygon']):raise ValueError('경계 점 번호가 범위 밖입니다.')
    pid=r['point_ids'][index];changed=set()
    def editable(members):
        for other,_ in members:
            item=d['regions'][other]
            if other!=rid and not include_neighbors:raise ValueError('공유 경계의 이웃 구역도 바뀝니다. 함께 편집을 명시적으로 선택하고 대상 미리보기를 확인하세요: '+other)
            protected(d,[other])
    def move(members,xy):
        editable(members)
        for other,point_id in members:
            item=d['regions'][other];local=point(d['frames'][item['frame_id']],[*xy,0],inverse=True)
            item['polygon'][item['point_ids'].index(point_id)]=local[:2];changed.add(other)
    def join(members):
        d['region_junctions'][new_id('rjn')]={'members':[list(m) for m in sorted(members)],'extensions':{}}
    editable({(rid,pid)})
    if action=='MOVE':
        move(cluster(d,(rid,pid)),position)
    elif action=='ADD':
        end=r['point_ids'][(index+1)%len(r['point_ids'])]
        left,right=cluster(d,(rid,pid)),cluster(d,(rid,end));insertions=[(rid,index)]
        for other,item in d['regions'].items():
            if other==rid or 'point_ids' not in item:continue
            ids=item['point_ids']
            for i,a in enumerate(ids):
                b=ids[(i+1)%len(ids)]
                if ((other,a) in left and (other,b) in right) or ((other,b) in left and (other,a) in right):insertions.append((other,i))
        editable({(other,d['regions'][other]['point_ids'][i]) for other,i in insertions});members=[]
        for other,i in insertions:
            item=d['regions'][other];fresh=new_id('rpt');local=point(d['frames'][item['frame_id']],[*position,0],inverse=True)
            item['point_ids'].insert(i+1,fresh);item['polygon'].insert(i+1,local[:2]);changed.add(other);members.append((other,fresh))
        if len(members)>1:join(members)
    elif action=='DELETE':
        members=cluster(d,(rid,pid));editable(members)
        for other,point_id in members:
            item=d['regions'][other];i=item['point_ids'].index(point_id);item['point_ids'].pop(i);item['polygon'].pop(i);changed.add(other)
        for jid,j in list(d['region_junctions'].items()):
            if any(tuple(m) in members for m in j['members']):del d['region_junctions'][jid]
    elif action=='UNLINK':
        relation=d['region_junctions'].get(junction_id)
        member=[rid,pid]
        if not relation or member not in relation['members']:raise ValueError('선택 점이 속한 공유 관계 ID를 명시적으로 선택하세요: '+str(junction_id))
        if any(relation.get(k) for k in FLAGS):raise ValueError('잠금·분리·사용자 수정된 공유 관계입니다: '+junction_id)
        editable({tuple(m) for m in relation['members']})
        remaining=[m for m in relation['members'] if m!=member]
        if len(remaining)<2:
            if set(relation)-{'members','extensions'} or relation.get('extensions'):raise ValueError('제거될 공유 관계의 미지 데이터를 먼저 보존하세요: '+junction_id)
            del d['region_junctions'][junction_id]
        else:relation['members']=remaining
        changed.update(m[0] for m in before['region_junctions'][junction_id]['members'])
    elif action=='SNAP':
        if target==rid or target not in d['regions']:raise ValueError('다른 인접 구역을 명시적으로 지정하세요.')
        if not math.isfinite(tolerance) or not .001<=tolerance<=10:raise ValueError('스냅 거리는 0.001–10m입니다.')
        promote(d,target);t=d['regions'][target];editable({(target,t['point_ids'][0])})
        xy=world(d,rid,pid);candidates=[]
        for i,a in enumerate(t['point_ids']):
            p=world(d,target,a);q=world(d,target,t['point_ids'][(i+1)%len(t['point_ids'])]);dx,dy=q[0]-p[0],q[1]-p[1]
            v=max(0,min(1,((xy[0]-p[0])*dx+(xy[1]-p[1])*dy)/(dx*dx+dy*dy)))
            projected=[p[0]+v*dx,p[1]+v*dy]
            candidates.append((math.dist(xy,projected),i,v,projected))
        distance,i,v,xy=min(candidates)
        if distance>tolerance:raise ValueError('지정한 이웃 경계가 스냅 거리 밖입니다.')
        if v<=1e-7:target_pid=t['point_ids'][i]
        elif v>=1-1e-7:target_pid=t['point_ids'][(i+1)%len(t['point_ids'])]
        else:
            # Split the target edge and every already shared copy consistently.
            interim,_,_=edit(EnvironmentDocument(d),city,target,'ADD',i,xy,include_neighbors=include_neighbors)
            d=interim.to_dict();r=d['regions'][rid];t=d['regions'][target];target_pid=t['point_ids'][i+1]
            changed.update(k for k in d['regions'] if d['regions'][k]!=before['regions'][k])
        members=cluster(d,(rid,pid))|cluster(d,(target,target_pid));move(members,xy)
        if (target,target_pid) not in cluster(d,(rid,pid)):join({(rid,pid),(target,target_pid)})
        changed.add(target)
    else:raise ValueError('지원하지 않는 경계 작업입니다.')
    for other in changed:d['regions'][other]['bounds']=list(bounds_of(d['regions'][other]['polygon']))
    desired=EnvironmentDocument(d)  # Validate all polygons and every shared reference.
    def root(g):
        while d['grounds'][g]['kind']=='LINK':g=d['grounds'][g]['target_ground_id']
        return g
    def poly(data,k):
        item=data['regions'][k];return [point(data['frames'][item['frame_id']],[*p,0])[:2] for p in polygon(item)]
    for a in changed:
        for b in d['regions']:
            if a==b or root(d['regions'][a]['ground_id'])!=root(d['regions'][b]['ground_id']):continue
            if overlap(poly(d,a),poly(d,b))>overlap(poly(before,a),poly(before,b))+1e-6:raise ValueError('인접 구역의 내부와 겹치는 소유권 충돌입니다: '+b)
    d=desired.to_dict();d['revision']=env.data['revision']+1
    report=[]
    for k in sorted(changed):
        old=deepcopy(before);promote(old,k)
        a={pid:world(old,k,pid) for pid in old['regions'][k]['point_ids']}
        b={pid:world(d,k,pid) for pid in d['regions'][k]['point_ids']}
        changes=[{'point_id':pid,'before':a.get(pid),'after':b.get(pid)} for pid in sorted(a.keys()|b.keys()) if a.get(pid)!=b.get(pid)]
        relations=lambda data:{jid:deepcopy(j) for jid,j in data.get('region_junctions',{}).items() if any(m[0]==k for m in j['members'])}
        report.append({'action':action,'region_id':k,'owner_id':d['regions'][k]['owner_id'],'before':polygon(before['regions'][k]),'after':d['regions'][k]['polygon'],'changes':changes,'relations_before':relations(before),'relations_after':relations(d)})
    return EnvironmentDocument(d),city,report
