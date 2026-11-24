"""Junction-owned explicit crossings and curb-ramp geometry. No scene API."""
from copy import deepcopy
import math
from building_creator.core.values import validate_id
from building_creator.core.regions import overlap
from building_creator.assets.road_crossings import resolve as resolve_asset

VERSION='1.0.0'
FIELDS={'crossing_schema_version','crossing_id','junction_id','road_id','segment_id','leg','offset','band_width','ramp_length','infrastructure_rule','junction_binding','asset_binding','extensions','locked','detached','user_modified','overrides','attachments'}
SNAPSHOT_FIELDS={'kind','center','members'}
MEMBER_FIELDS={'road_id','segment_id','point_ids','points','width','sidewalk'}
BINDING_FIELDS={'asset_id','asset_version','content_hash','binding_mode','resolver_score'}

def known(value):
    return isinstance(value,dict) and value.get('crossing_schema_version')==VERSION and value.get('asset_binding',{}).get('asset_version')==VERSION

def snapshot(d,j):
    return {'kind':j['kind'],'center':deepcopy(j['center']),'members':[{**{k:m[k] for k in ('road_id','segment_id')},'point_ids':deepcopy(d['roads'][m['road_id']]['point_ids']),'points':deepcopy(d['roads'][m['road_id']]['points']),'width':d['roads'][m['road_id']]['width'],'sidewalk':d['roads'][m['road_id']].get('sidewalk',0)} for m in j['members']]}

def snapshot_known(value):
    return {key:([{k:m.get(k) for k in MEMBER_FIELDS} for m in value.get('members',[])] if key=='members' else value.get(key)) for key in SNAPSHOT_FIELDS}

def coedit(before,after,*,enabled=False):
    """Refresh explicitly consented parent edits, retaining IDs and opaque data.

    This is not a nearest-road resolver. Exact member/point/segment identities
    must remain, and the old binding must first be valid. Every returned child
    is presented by the caller before publishing the combined transaction.
    """
    from building_creator.core.fences import FLAGS
    changes=[];reasons=[]
    for jid,old in sorted(before.get('road_junctions',{}).items()):
        new=after.get('road_junctions',{}).get(jid)
        if not old.get('crossings'):continue
        try:
            previous=snapshot(before,old)
            current=snapshot(after,new) if new else None
        except (KeyError,TypeError):current=None;previous=None
        if previous==current and new==old:continue
        for cid,child in sorted(old['crossings'].items()):
            if previous==current and known(child):continue
            record={'junction_id':jid,'crossing_id':cid,'road_id':child.get('road_id'),'segment_id':child.get('segment_id'),'before':deepcopy(child),'after':None}
            changes.append(record);label=jid+' / '+cid
            try:
                if not known(child):raise ValueError('미지원 횡단보도를 추측해서 재연결하지 않습니다')
                layout(before,old,child)
                if not enabled:raise ValueError('영향 횡단보도의 명시적 공동 편집을 선택하고 전체 대상 ID를 확인하세요')
                if not new or new['kind']!=old['kind'] or [{k:m.get(k) for k in ('road_id','segment_id','point_id')} for m in new['members']]!=[{k:m.get(k) for k in ('road_id','segment_id','point_id')} for m in old['members']]:raise ValueError('도로·구간·연결 대상 교체는 공동 치수/높이 편집으로 대체하지 않습니다')
                for m in old['members']:
                    rid=m['road_id']
                    if before['roads'][rid]['point_ids']!=after['roads'][rid]['point_ids'] or before['roads'][rid]['segment_ids']!=after['roads'][rid]['segment_ids']:raise ValueError('제어점·구간 ID 변경은 명시적 전면 재연결이 필요합니다')
                if any(old.get(k)!=new.get(k) for k in ('owner_id','frame_id','ground_id','region_id')):raise ValueError('교차로의 소유자·프레임·지면·구역을 바꾸지 않습니다')
                for key,value in ((jid,old),(cid,child)):
                    if any(value.get(flag) for flag in FLAGS) or value.get('attachments'):raise ValueError('잠금·분리·사용자 수정·부착물을 먼저 보존하세요: '+key)
                updated=deepcopy(child);binding=updated['junction_binding'];members=[]
                for member in current['members']:
                    saved=next(m for m in binding['members'] if m['road_id']==member['road_id'] and m['segment_id']==member['segment_id'])
                    members.append({**deepcopy(saved),**deepcopy(member)})
                binding.update(kind=current['kind'],center=deepcopy(current['center']),members=members)
                # Retain authored size/offset/asset; never shrink or silently
                # choose another leg, road, asset or infrastructure rule.
                layout(after,new,updated)
                new['crossings'][cid]=updated;record['after']=deepcopy(updated)
            except (ValueError,KeyError,TypeError,StopIteration) as exc:reasons.append(label+' · '+str(exc))
    return changes,reasons

def opaque(value):
    binding=value.get('junction_binding',{})
    return bool(set(value)-FIELDS or value.get('extensions') or value.get('attachments') or set(binding)-SNAPSHOT_FIELDS or any(set(m)-MEMBER_FIELDS for m in binding.get('members',[])) or set(value.get('asset_binding',{}))-BINDING_FIELDS)

def lifecycle_guard(d,owner=None,*,removing=False):
    """A parent operation cannot bypass its junction/connection protection."""
    from building_creator.core.fences import FLAGS
    for jid,j in d.get('road_junctions',{}).items():
        if owner is not None and j['owner_id']!=owner:continue
        for key,value in [(jid,j),*j.get('crossings',{}).items()]:
            if any(value.get(flag) for flag in FLAGS) or value.get('attachments'):raise ValueError('교차로·횡단보도의 잠금·분리·사용자 수정·부착물을 먼저 보존하세요: '+jid+' / '+key)
            if key==jid:continue
            if not known(value):raise ValueError('미지원 횡단보도를 추측해서 변경하지 않습니다: '+jid+' / '+key)
            if removing and opaque(value):raise ValueError('횡단보도의 중첩 미지 데이터·사용자 기록을 먼저 보존하세요: '+jid+' / '+key)

def layout(d,j,value):
    from building_creator.core.road_junctions import basis,coordinates,position
    cid=value['crossing_id'];rid=value['road_id'];members=j['members'];index=next((n for n,m in enumerate(members) if m['road_id']==rid and m['segment_id']==value['segment_id']),None)
    if index is None:raise ValueError('횡단보도의 명시적 교차로 도로·구간 참조가 끊어졌습니다: '+cid+' / '+rid)
    if snapshot_known(value['junction_binding'])!=snapshot(d,j):raise ValueError('횡단보도가 참조하는 교차로·도로·폭·접합 높이가 변경됐습니다. 명시적 재연결이 필요합니다: '+cid+' / '+rid)
    if value.get('leg') not in (-1,1) or type(value['leg']) is not int or value.get('infrastructure_rule') not in ('KR','JP'):raise ValueError('횡단보도의 도로 진행 방향과 한국/일본 기반 시설 규칙을 명시하세요: '+cid)
    for key in ('offset','band_width','ramp_length'):
        if type(value.get(key)) not in (int,float) or not math.isfinite(value[key]):raise ValueError('횡단보도 치수는 유한한 미터 값입니다: '+cid)
    r=d['roads'][rid];other=d['roads'][members[1-index]['road_id']];band=value['band_width'];ramp=value['ramp_length'];offset=value['offset'];walk=other.get('sidewalk',0)
    if not 1.2<=band<=5 or not 1.5<=ramp<=5 or ramp>r.get('sidewalk',0)+1e-8:raise ValueError('횡단 폭 1.2–5m, 접근 경사 길이 1.5–5m와 이를 수용하는 기존 보도가 필요합니다. 보도를 자동 확장하지 않습니다: '+cid)
    if offset<band/2+.1-1e-8 or offset+band/2>walk+1e-8:raise ValueError('횡단보도 폭·위치가 명시한 교차부 보도 영역에 맞지 않습니다. 축소·이동하지 않습니다: '+cid)
    u,v=basis(d,j);i=r['segment_ids'].index(value['segment_id']);a,b=r['points'][i:i+2];delta=coordinates(b,a,u,v);length=math.hypot(*delta)
    axis=[(1 if delta[0]>0 else -1),0] if index==0 else [0,(1 if delta[1]>0 else -1)];normal=[-axis[1],axis[0]]
    if j['kind']=='T' and index==1:
        available=sum((p[k]-j['center'][k])*(b[k]-a[k])/length for p in (a,b) for k in (0,1))
        if value['leg']*available<=0:raise ValueError('선택한 T자 교차로 방향에는 도로와 연결 보도가 없습니다: '+cid+' / '+rid)
    half=r['width']/2;span=half+ramp;center=[value['leg']*(other['width']/2+offset)*n for n in axis]
    poly=[[center[k]+along*axis[k]+across*normal[k] for k in (0,1)] for along,across in ((-band/2,-span),(band/2,-span),(band/2,span),(-band/2,span))]
    start=[center[k]-span*normal[k] for k in (0,1)];asset=resolve_asset(2*span,band,value['asset_binding'])
    if any(value['asset_binding'].get(k)!=v for k,v in asset['binding'].items()):raise ValueError('횡단보도 자산의 고정 바인딩이 다릅니다: '+cid)
    return {'crossing_id':cid,'center':center,'axis':axis,'normal':normal,'half':half,'ramp':ramp,'band':band,'span':span,'polygon':poly,'start':start,'frame_polygon':[position(*p,j['center'][2],j['center'],u,v)[:2] for p in poly],'asset':asset}

def validate(document):
    d=document.data;seen=set();geometry={}
    for jid,j in d.get('road_junctions',{}).items():
        found=[]
        for cid,value in sorted(j.get('crossings',{}).items()):
            if not known(value):continue
            if not document._local and tuple(map(int,d['version'].split('.')))<(1,18,0):raise ValueError('횡단보도 연결에는 명시적 Environment 1.18 전환이 필요합니다: '+cid)
            validate_id(cid,'xwalk')
            if cid in seen:raise ValueError('횡단보도 ID가 중복됐습니다: '+cid)
            seen.add(cid)
            if value.get('crossing_id')!=cid or value.get('junction_id')!=jid:raise ValueError('횡단보도 ID·부모 교차로 참조가 다릅니다: '+cid)
            item=layout(d,j,value)
            if any(overlap(item['polygon'],prior['polygon'])>1e-7 for prior in found):raise ValueError('횡단보도의 보행·접근 경사 영역이 겹칩니다: '+cid+' / '+', '.join(p['crossing_id'] for p in found))
            found.append(item)
            if document._local:continue
            from building_creator.core.regions import polygon
            from building_creator.core.parcels import contains_polygon
            if not contains_polygon(polygon(d['regions'][j['region_id']]),item['frame_polygon']):raise ValueError('횡단보도 연결이 소속 구역 범위 밖입니다: '+cid)
            _collisions(d,j,value,item,geometry)

def collisions(d,j,value,item):
    return _collisions(d,j,value,item,{})

def _collisions(d,j,value,item,geometry):
    from building_creator.core.frames import point,forward_projection
    from building_creator.core.parcels import root
    from building_creator.core.facilities import known as known_facility,world_areas
    from building_creator.core.fences import layout as fence_layout
    from building_creator.core.access import clearance
    from building_creator.core.environment import road_strips,bounds_of
    frame=d['frames'][j['frame_id']];world=[point(frame,p) for p in item['frame_polygon']];cid=value['crossing_id'];level=j['center'][2]+frame['origin'][2];gid=root(d,j['ground_id'])
    box=bounds_of(world)
    def hit(key,build):
        from building_creator.core.regions import triangles
        if key not in geometry:
            geometry[key]=[(p,None) for p in build()]
        for i,(p,b) in enumerate(geometry[key]):
            if b is None:
                # Preserve validation/order even when this obstacle is remote.
                triangles(p)
                if not p:
                    if overlap(world,p)>1e-7:return True
                    continue
                b=bounds_of(p);geometry[key][i]=(p,b)
            if box[2]<b[0] or b[2]<box[0] or box[3]<b[1] or b[3]<box[1]:continue
            if overlap(world,p)>1e-7:return True
        return False
    def pose(v,polys):
        project=forward_projection(d['frames'][v['frame_id']])
        return [[project(p) for p in poly] for poly in polys]
    for fid,f in d.get('facilities',{}).items():
        if not known_facility(f):raise ValueError('미지원 생활시설의 통과 여유를 추측하지 않습니다: '+cid+' / '+fid)
        z=point(d['frames'][f['frame_id']],f['position'])[2]
        from building_creator.assets.living import PROFILES
        if z>level+2.35 or z+max(2,PROFILES[f['asset_kind']]['dimensions'][2])<level:continue
        if hit(('facility',fid),lambda:world_areas(d,f)):raise ValueError('횡단보도·접근 경사가 생활시설·사용 여유와 충돌합니다: '+cid+' / '+fid)
    for sid,s in d['sites'].items():
        if root(d,s['ground_id'])!=gid:continue
        if hit(('site',sid),lambda:pose(s,[s['polygon']]+(clearance(s) if len(s.get('access',[]))>1 else []))):raise ValueError('횡단보도·접근 경사가 보호 대지·진입로와 충돌합니다: '+cid+' / '+sid)
    for fid,f in d.get('fences',{}).items():
        if root(d,f['ground_id'])==gid and hit(('fence',fid),lambda:pose(f,[p.get('clearance_polygon',p['footprint']) for p in fence_layout(d,f)])):raise ValueError('횡단보도 통과 공간이 담장·대문과 충돌합니다: '+cid+' / '+fid)
    for pid,p in d.get('parcels',{}).items():
        from building_creator.core.yards import patches
        if p.get('yard') and root(d,p['ground_id'])==gid and hit(('yard',pid),lambda:pose(p,[v['polygon'] for v in patches(p['yard'])])):raise ValueError('횡단보도 연결이 기존 마당과 충돌합니다: '+cid+' / '+pid)
    for rid,r in d['roads'].items():
        if rid in {m['road_id'] for m in j['members']} or root(d,r['ground_id'])!=gid:continue
        if hit(('road',rid),lambda:pose(r,road_strips(r))):raise ValueError('명시적 대상 밖의 도로를 통과합니다: '+cid+' / '+rid)

def surface_geometry(d,j):
    """Subdivide the existing junction surface, opening only explicit curb ramps."""
    from building_creator.core.road_junctions import shape,position,coordinates
    u,v,hx,hy,_=shape(d,j);a,b=[d['roads'][m['road_id']] for m in j['members']];ax=a['width']/2;by=b['width']/2;c=j['center'];branch=0
    if j['kind']=='T':
        m=j['members'][1];i=b['segment_ids'].index(m['segment_id']);branch=1 if sum(coordinates(p,c,u,v)[1] for p in b['points'][i:i+2])>0 else -1
    layouts=[layout(d,j,x) for _,x in sorted(j['crossings'].items()) if known(x)];xs={-hx,-by,by,hx};ys={-hy,-ax,0,ax,hy}
    for item in layouts:
        for p in item['polygon']:xs.add(p[0]);ys.add(p[1])
    xs=sorted(xs);ys=sorted(ys);vertices=[];faces=[];roles=[];materials=['asphalt','sidewalk','curb','retaining'];cells={}
    def height(x,y,asphalt):
        if asphalt:return c[2]
        for item in layouts:
            delta=[x-item['center'][0],y-item['center'][1]];along=sum(delta[k]*item['axis'][k] for k in (0,1));across=abs(sum(delta[k]*item['normal'][k] for k in (0,1)))
            if abs(along)<=item['band']/2+1e-8 and item['half']-1e-8<=across<=item['span']+1e-8:return c[2]+.15*max(0,min(1,(across-item['half'])/item['ramp']))
        return c[2]+.15
    def face(points,role):
        offset=len(vertices);vertices.extend(position(x,y,z,c,u,v) for x,y,z in points)
        for i in range(1,len(points)-1):
            aa,bb,cc=points[0],points[i],points[i+1];p=[bb[k]-aa[k] for k in range(3)];q=[cc[k]-aa[k] for k in range(3)]
            if sum((p[(k+1)%3]*q[(k+2)%3]-p[(k+2)%3]*q[(k+1)%3])**2 for k in range(3))<1e-18:continue
            faces.append([offset,offset+i,offset+i+1]);roles.append(materials.index(role))
    for i,(x0,x1) in enumerate(zip(xs,xs[1:])):
        for k,(y0,y1) in enumerate(zip(ys,ys[1:])):
            x,y=(x0+x1)/2,(y0+y1)/2;asphalt=abs(y)<ax+1e-8 or (abs(x)<by+1e-8 and (not branch or y*branch>0))
            # Interior classification avoids borrowing the ramp value from the
            # neighboring strip on a shared side edge.
            active=[p for p in layouts if abs(sum(([x,y][n]-p['center'][n])*p['axis'][n] for n in (0,1)))<p['band']/2-1e-9]
            def z(px,py):
                if asphalt:return c[2]
                if not active:return c[2]+.15
                return height(px,py,False)
            corners=[(x0,y0),(x1,y0),(x1,y1),(x0,y1)];levels=[z(*p) for p in corners];cells[i,k]=(corners,levels)
            face([(*p,h) for p,h in zip(corners,levels)],'asphalt' if asphalt else 'sidewalk');face([(x0,y1,c[2]-.3),(x1,y1,c[2]-.3),(x1,y0,c[2]-.3),(x0,y0,c[2]-.3)],'retaining')
    for (i,k),(corners,levels) in cells.items():
        for ni,nk,edge,other_edge in ((i+1,k,(1,2),(0,3)),(i,k+1,(2,3),(1,0)),(i-1,k,(3,0),(2,1)),(i,k-1,(0,1),(3,2))):
            neighbor=cells.get((ni,nk));low=[neighbor[1][n] for n in other_edge] if neighbor else [levels[n] for n in edge]
            if not neighbor and branch and ((branch==1 and k==0 and nk==k-1) or (branch==-1 and k==len(ys)-2 and nk==k+1)):low=[c[2]-.3]*2
            p,q=[corners[n] for n in edge];high=[levels[n] for n in edge]
            if max(high[n]-low[n] for n in (0,1))>1e-8:face([(*p,low[0]),(*q,low[1]),(*q,high[1]),(*p,high[0])],'curb')
    return {'kind':'ENV_MESH','vertices':vertices,'faces':faces,'materials':materials,'face_materials':roles}
