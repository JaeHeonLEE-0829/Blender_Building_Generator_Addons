"""Parcel-owned paving areas; protected sites and access remain authoritative."""
import math
from building_creator.core.values import digest,validate_id
from building_creator.core.regions import validate_polygon,triangles,area,overlap
from building_creator.core.parcels import contains_polygon,root
from building_creator.core.fences import FLAGS,support_token,_support_token,layout,access,rectangle
from building_creator.core.frames import point,forward_projection

VERSION='1.0.0'
COLLECTION_VERSION='1.1.0'
ENVIRONMENT_VERSION='1.25.0'
FIELDS={'version','yard_id','polygon','point_ids','surface','surface_hash','support_token','material','extensions',*FLAGS}
COLLECTION_FIELDS={'version','patches','extensions',*FLAGS}
MATERIALS=('sidewalk','retaining','rock')

def single(yard):return isinstance(yard,dict) and yard.get('version')==VERSION and 'yard_id' in yard

def collection(yard):
    return isinstance(yard,dict) and yard.get('version')==COLLECTION_VERSION and isinstance(yard.get('patches'),dict)

def known(yard):
    return single(yard) or (collection(yard) and bool(yard['patches']) and all(single(v) and k==v['yard_id'] for k,v in yard['patches'].items()))

def patches(yard):
    if single(yard):return (yard,)
    if known(yard):return tuple(yard['patches'].values())
    return ()

def selected(yard,yard_id=''):
    values=patches(yard)
    if yard_id:
        value=next((v for v in values if v['yard_id']==yard_id),None)
        if value is None:raise ValueError('선택한 마당 ID가 소속 필지에 없습니다: '+yard_id)
        return value
    if len(values)==1:return values[0]
    raise ValueError('편집할 마당 ID를 명시적으로 선택하세요. 미지 데이터·다른 마당으로 대체하지 않습니다.')

def assign(parcel,values,*,template=None):
    """Keep legacy singles exact; multiple patches stay in the same authority."""
    from copy import deepcopy
    values=list(values)
    if not values:
        parcel.pop('yard',None);return
    if len(values)==1 and not collection(template):parcel['yard']=values[0];return
    value=deepcopy(template) if collection(template) else {'version':COLLECTION_VERSION,'extensions':{}}
    value['patches']={v['yard_id']:v for v in values};parcel['yard']=value
def token(d,pid):return support_token(d,{'parcel_id':pid})

def capture(polygon,surface_triangles):
    """Clip actual planar support triangles, retaining every height breakpoint."""
    from building_creator.core.ground_surface import clip_halfplane,polygon_area
    validate_polygon(polygon);result=[];total=0.
    for tri in surface_triangles:
        normal=[(tri[1][1]-tri[0][1])*(tri[2][2]-tri[0][2])-(tri[1][2]-tri[0][2])*(tri[2][1]-tri[0][1]),(tri[1][2]-tri[0][2])*(tri[2][0]-tri[0][0])-(tri[1][0]-tri[0][0])*(tri[2][2]-tri[0][2]),(tri[1][0]-tri[0][0])*(tri[2][1]-tri[0][1])-(tri[1][1]-tri[0][1])*(tri[2][0]-tri[0][0])]
        if normal[2]<=1e-12:continue
        for boundary in triangles(polygon):
            piece=[list(v) for v in tri]
            for a,b in zip(boundary,boundary[1:]+boundary[:1]):piece=clip_halfplane(piece,a,b)
            amount=polygon_area(piece)
            if amount<=1e-12:continue
            if math.hypot(*normal[:2])/normal[2]>.20:raise ValueError('마당 포장은 경사 20% 이하의 연속 지면을 지원합니다. 계단식 마당은 아직 지원하지 않습니다.')
            total+=amount
            for i in range(1,len(piece)-1):
                face=[piece[0],piece[i],piece[i+1]]
                if polygon_area(face)>1e-12:result.append(face)
            if len(result)>20000:raise ValueError('마당 실측 표면은 삼각형 20,000개 이하입니다. 품질을 줄여 대체하지 않습니다.')
    if abs(total-abs(area(polygon)))>1e-7:raise ValueError('마당 아래 지면의 빈 공간·중복 층·범위 밖을 명시적으로 확인하세요.')
    return result

def validate(document):
    from building_creator.core.environment import SpatialIndex,bounds_of,intersects
    d=document.data;seen=set()
    roots={};fwd_map={};support_bounds={};parcel_tokens={}
    site_bundles={};fence_bundles={};yard_entries=[]
    def ground_of(g_id):
        res=roots.get(g_id)
        if res is None:res=root(d,g_id);roots[g_id]=res
        return res
    def fwd_of(fid):
        fn=fwd_map.get(fid)
        if fn is None:fn=forward_projection(d['frames'][fid]);fwd_map[fid]=fn
        return fn
    def get_sites(gid):
        bundle=site_bundles.get(gid)
        if bundle is None:
            from building_creator.core.access_surface import half_width
            from building_creator.core.vehicle_entry import derived
            index=SpatialIndex();records={}
            for sid,s in d['sites'].items():
                if ground_of(s['ground_id'])!=gid:continue
                sfwd=fwd_of(s['frame_id'])
                spoly=[sfwd(v) for v in s['polygon']];sbox=bounds_of(spoly)
                acc_list=[]
                for idx,(a,b) in enumerate(zip(s.get('access',[]),s.get('access',[])[1:])):
                    apoly=[sfwd(v) for v in rectangle(a,b,half_width(s,idx,clearance=True))]
                    acc_list.append((bounds_of(apoly),apoly))
                entry=derived(d,s)
                if entry:
                    epoly=[sfwd(v) for v in entry['paving_polygon']];eitem=(bounds_of(epoly),epoly)
                else:
                    eitem=None
                all_boxes=[sbox,*(ab for ab,_ in acc_list),*([eitem[0]] if eitem else ())]
                ubox=(min(b[0] for b in all_boxes),min(b[1] for b in all_boxes),
                      max(b[2] for b in all_boxes),max(b[3] for b in all_boxes))
                records[sid]=(sbox,spoly,acc_list,eitem)
                index.insert(sid,ubox)
            bundle=(index,records)
            site_bundles[gid]=bundle
        return bundle
    def get_fences(gid):
        bundle=fence_bundles.get(gid)
        if bundle is None:
            index=SpatialIndex();records={}
            for fid,f in d.get('fences',{}).items():
                if ground_of(f['ground_id'])!=gid:continue
                parts=layout(d,f);access(d,f,parts);ffwd=fwd_of(f['frame_id'])
                items=[]
                for part in parts:
                    ppoly=[ffwd(v) for v in part.get('clearance_polygon',part['footprint'])]
                    items.append((part['part_id'],bounds_of(ppoly),ppoly))
                records[fid]=items
                if items:
                    ubox=(min(b[0] for _,b,_ in items),min(b[1] for _,b,_ in items),
                          max(b[2] for _,b,_ in items),max(b[3] for _,b,_ in items))
                    index.insert(fid,ubox)
            bundle=(index,records)
            fence_bundles[gid]=bundle
        return bundle
    for pid,p in d.get('parcels',{}).items():
        yard=p.get('yard')
        if not known(yard):continue  # Opaque legacy data is retained, never adopted.
        if not document._local and tuple(map(int,d['version'].split('.')))<(1,14,0):raise ValueError('마당 포장은 명시적인 Environment 1.14 전환이 필요합니다: '+pid)
        if collection(yard) and not document._local and tuple(map(int,d['version'].split('.')))<(1,25,0):raise ValueError('여러 마당은 명시적인 Environment 1.25 전환이 필요합니다: '+pid)
        for yard in patches(yard):
            validate_id(yard['yard_id'],'yard');validate_polygon(yard['polygon'])
            if yard['yard_id'] in seen:raise ValueError('마당 ID가 중복됐습니다: '+yard['yard_id'])
            seen.add(yard['yard_id'])
            ids=yard['point_ids']
            if len(ids)!=len(yard['polygon']) or len(set(ids))!=len(ids):raise ValueError('마당 경계 점 ID가 누락·중복됐습니다: '+pid)
            for key in ids:
                validate_id(key,'ypt')
                if key in seen:raise ValueError('마당 경계 점 ID가 다른 마당과 중복됐습니다: '+key)
                seen.add(key)
            if yard['material'] not in MATERIALS:raise ValueError('지원하지 않는 마당 재질입니다: '+pid)
            if not contains_polygon(p['polygon'],yard['polygon']):raise ValueError('마당이 소속 필지 범위 밖입니다: '+pid)
            if yard['surface_hash']!=digest(yard['surface']):raise ValueError('마당 실측 표면 해시가 다릅니다: '+yard['yard_id'])
            if any(len(t)!=3 or any(len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) for v in t) for t in yard['surface']):raise ValueError('마당 표면 삼각형이 잘못됐습니다.')
            # Reclip also rejects a saved hole/overlap or unsupported grade.
            capture(yard['polygon'],yard['surface'])
            if document._local:continue
            ptok=parcel_tokens.get(pid)
            if ptok is None:
                ptok=_support_token(d,{'parcel_id':pid},support_bounds)
                parcel_tokens[pid]=ptok
            if ptok!=yard['support_token']:raise ValueError('마당 지면·보호 대지 의존성이 달라집니다. 마당을 포함한 명시적 편집이 필요합니다: '+yard['yard_id'])
            pfwd=fwd_of(p['frame_id']);world=[pfwd(v) for v in yard['polygon']];ybox=bounds_of(world)
            gid=ground_of(p['ground_id'])
            yard_entries.append((gid,yard['yard_id'],ybox,world))
            sidx,srecs=get_sites(gid)
            for sid in sidx.query(ybox):
                sbox,spoly,acc_list,eitem=srecs[sid]
                if intersects(ybox,sbox) and overlap(world,spoly)>1e-7:raise ValueError('마당이 보호 대지와 겹칩니다. 건물·대지를 이동하지 않습니다: '+yard['yard_id']+' / '+sid)
                for abox,apoly in acc_list:
                    if intersects(ybox,abox) and overlap(world,apoly)>1e-7:raise ValueError('마당이 기존 진입로의 통과 공간과 겹칩니다: '+sid)
                if eitem is not None and intersects(ybox,eitem[0]) and overlap(world,eitem[1])>1e-7:raise ValueError('기존 마당과 차량 진입 앞치마의 연결은 명시적 표면 결합이 필요합니다: '+sid+' / '+yard['yard_id'])
            fidx,frecs=get_fences(gid)
            for fid in fidx.query(ybox):
                for part_id,pbox,ppoly in frecs[fid]:
                    if intersects(ybox,pbox) and overlap(world,ppoly)>1e-7:raise ValueError('마당이 담장·대문 통과/작동 여유와 충돌합니다: '+fid+' / '+part_id)
    if not document._local and len(yard_entries)>1:
        yard_indices={}
        for i,(gid,yid,ybox,_) in enumerate(yard_entries):
            yard_indices.setdefault(gid,SpatialIndex()).insert(i,ybox)
        for i,(gid,yid,ybox,world) in enumerate(yard_entries):
            for j in yard_indices[gid].query(ybox):
                if j>i and overlap(world,yard_entries[j][3])>1e-7:
                    raise ValueError('마당 포장의 내부가 중첩됩니다: '+yid+' / '+yard_entries[j][1])

def refresh(before,d,report,*,moving=(),delta=None):
    """Explicitly account for yard dependencies; actual contacts are checked later."""
    from building_creator.application.commands.parcel_movement import protected
    from copy import deepcopy
    changed=[];selected=set(report.get('parcel_ids',[report.get('parcel_id')]))
    for pid,p in d.get('parcels',{}).items():
        y=p.get('yard')
        if not known(y):
            if pid in moving and y:raise ValueError('알 수 없는 마당 소속을 추측해 이동하지 않습니다: '+pid)
            continue
        if pid in moving or any(token(d,pid)!=v['support_token'] for v in patches(y)):
            protected([(pid,p),(pid+' / 마당 묶음',y)])
        for y in patches(y):
            if pid in moving:
                protected([(pid,p),(y['yard_id'],y)])
                y['polygon']=[[v[0]+delta[0],v[1]+delta[1]] for v in y['polygon']]
                y['surface']=[[[v[0]+delta[0],v[1]+delta[1],v[2]] for v in t] for t in y['surface']]
                y['surface_hash']=digest(y['surface'])
            current=token(d,pid)
            if current!=y['support_token'] or pid in moving:
                if pid not in selected:raise ValueError('선택하지 않은 이웃 마당의 지면 의존성이 달라집니다. 해당 필지의 명시적 공동 편집이 필요합니다: '+pid+' / '+y['yard_id'])
                protected([(pid,p),(y['yard_id'],y)]);y['support_token']=current;changed.append({'parcel_id':pid,'yard_id':y['yard_id'],'moved':pid in moving})
    report['yards']=changed

