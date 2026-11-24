from building_creator.core.environment import latest_version
"""One explicit gesture edits frozen points and a durable exclusion/protection ledger."""
from copy import deepcopy
import math
from building_creator.core.vegetation import KEY,VERSION,MESH_VERSION,FAMILY_VERSION,DENSE_VERSION,config,metadata,rows,freeze,protected,placement_reason,PlacementProtection
from building_creator.core.vegetation_catalog import encode
from building_creator.core.values import digest,seed_for,new_id
from building_creator.core.frames import point
from building_creator.core.environment import EnvironmentDocument
from building_creator.application.commands.village import upgrade

def prepare(environment,city,gid,plan):
    from building_creator.core.city import CityDocument
    city=city or CityDocument()
    env,town=upgrade(environment,city);d=env.to_dict()
    if gid not in d['grounds']:raise ValueError('식생을 편집할 지면을 명시적으로 선택하세요.')
    g=d['grounds'][gid]
    if g['kind']=='EXTERNAL':raise ValueError('외부 지면은 읽기 전용입니다. 편집 가능한 복사본을 명시적으로 가져오세요.')
    dependencies=[g,d.get('villages',{}).get(g['owner_id'],{})]
    if g['kind']=='LINK':dependencies.append(d['grounds'][g['target_ground_id']])
    if any(x.get(k) for x in dependencies for k in ('locked','detached','user_modified')):raise ValueError('잠금·분리·미수락 직접 수정 지면·소유자입니다.')
    settings=d['vegetation'].get(gid,{'resource_version':d.get('resource_version',4),'seed':d['seed'],'exclusions':[],'ground_id':gid,'owner_id':g['owner_id'],'frame_id':g['frame_id']})
    if settings.get('locked') or settings.get('detached') or settings.get('user_modified'):raise ValueError('잠금·분리·직접 수정된 식생 설정입니다.')
    groups=settings.get('frozen_points')
    if groups is None:
        groups={}
        for e in plan.components:
            if e.component['semantic'].startswith('scatter:'+gid+':'):
                for kind,values in e.geometry_value('groups').items():groups.setdefault(kind,[]).extend(values)
    settings=freeze(settings,groups)
    if g['kind']=='MESH' and settings['extensions'][KEY]['version'] not in (FAMILY_VERSION,DENSE_VERSION):settings['extensions'][KEY]['version']=MESH_VERSION
    settings.update(ground_id=gid,owner_id=g['owner_id'],frame_id=g['frame_id'])
    d['version']=latest_version(d['version'],'1.6.0');d['vegetation'][gid]=settings
    return EnvironmentDocument(d),town

def stroke(environment,city,gid,plan,centers,action,options,sample,*,entity_id=None,edit_position=None):
    if action not in ('ADD','REMOVE','REPLACE','LOCK','UNLOCK','EDIT'):raise ValueError('지원하지 않는 식생 작업입니다.')
    cfg=config(options);env,town=prepare(environment,city,gid,plan);d=env.to_dict();s=d['vegetation'][gid];ledger=s['extensions'][KEY];g=d['grounds'][gid];frame=d['frames'][g['frame_id']]
    if cfg['family'] and action in ('ADD','EDIT','REPLACE'):
        original=s.get('resource_version',1)
        if original==1:raise ValueError('자원1의 단일 원형 외형은 새 형태와 자동 혼합하지 않습니다. 기존 편집은 유지합니다.')
        if original not in (5,6):s['resource_base']=original
        # Existing resource5 populations retain their actual silhouettes and
        # immutable assets even while edited; no automatic visual migration.
        selected=5 if original==5 else 6
        s['resource_version']=selected;ledger['version']=FAMILY_VERSION if selected==5 else DENSE_VERSION
    centers=[point(frame,p,inverse=True)[:2] for p in centers]
    if not centers or len(centers)>4096 or any(len(p)!=2 or not all(math.isfinite(v) for v in p) for p in centers):raise ValueError('유효한 브러시 획을 지정하세요.')
    centers=sorted({tuple(p) for p in centers});report={'action':action,'added':[],'removed':[],'replaced':[],'protected':[],'skipped':{},'centers':[list(p) for p in centers],'radius':cfg['radius']}
    protection=PlacementProtection(d,gid,plan) if action in ('ADD','REPLACE','EDIT') else None
    def skip(why):report['skipped'][why]=report['skipped'].get(why,0)+1
    def inside(p):return any(math.dist(p[:2],q)<=cfg['radius'] for q in centers)
    values=rows(s);selected=[]
    for kind,p in values:
        if (entity_id and p[6]==entity_id) or (not entity_id and inside(p) and cfg['filter_kind'] in ('ALL',kind)):selected.append((kind,p))
    if action in ('LOCK','UNLOCK','EDIT'):
        if not entity_id or len(selected)!=1:raise ValueError('가까운 식생 선택 도구로 항목 하나를 명시적으로 선택하세요.')
        kind,p=selected[0];meta=ledger['entities'].setdefault(p[6],{})
        if action=='LOCK':meta['locked']=True
        elif action=='UNLOCK':meta['locked']=False
        else:
            if meta.get('locked') or meta.get('detached'):raise ValueError('선택 식생의 잠금·분리를 먼저 확인하세요.')
            xy=point(frame,edit_position,inverse=True)[:2] if edit_position is not None else p[:2]
            why=placement_reason(d,gid,xy,sample,{**cfg,'kind':kind},protection=protection)
            if why:raise ValueError(why)
            # A display-only roundtrip or scale/yaw edit is not a request to
            # resample stored height. Existing generator support validation
            # still rejects a genuinely changed/missing supporting surface.
            height=p[2] if edit_position is None else sample(*xy)
            p[:6]=[*xy,height,cfg['scale'],cfg['yaw'],encode(kind,cfg['family'],cfg['variant'])];meta.update(user_modified=True,manual=True)
        report['replaced'].append(p[6])
    elif action=='ADD':
        cells=set();step=cfg['spacing']
        for x,y in centers:
            for ix in range(math.floor((x-cfg['radius'])/step),math.ceil((x+cfg['radius'])/step)+1):
                for iy in range(math.floor((y-cfg['radius'])/step),math.ceil((y+cfg['radius'])/step)+1):cells.add((ix,iy))
            if len(cells)>20000:raise ValueError('한 획 후보가 20,000개를 넘습니다. 반경·간격을 명시적으로 조절하세요.')
        keys={p[6] for _,p in values};all_points=[p for _,p in values]
        for ix,iy in sorted(cells):
            key=digest(['brush',cfg['seed'],ix,iy]);n=seed_for(cfg['seed'],ix,iy,'plant');unit=lambda shift:((n>>shift)&65535)/65535
            xy=[(ix+.2+.6*unit(0))*step,(iy+.2+.6*unit(16))*step]
            if not inside(xy):continue
            if unit(32)>cfg['density']:skip('밀도');continue
            if key in keys or key in ledger['removed']:skip('기존 ID·제외 기록');continue
            scale=cfg['scale']*(1+cfg['scale_jitter']*(2*unit(48)-1))
            why=placement_reason(d,gid,xy,sample,{**cfg,'scale':scale},exclusions=s,protection=protection)
            if why:skip(why);continue
            neighbor=next((key for p,key in protection.neighbors if math.dist(xy,p)<step*.8),None)
            if neighbor is not None:skip('공유 지면 식생 간격 · '+neighbor);continue
            if any(math.dist(xy,p[:2])<step*.8 for p in all_points):skip('기존 식생 간격');continue
            try:z=sample(*xy)
            except ValueError:skip('지면 구멍');continue
            p=[*xy,z,scale,cfg['yaw']+cfg['yaw_jitter']*(2*unit(16)-1),encode(cfg['kind'],cfg['family'],n%3 if cfg['random_variant'] else cfg['variant']),key]
            s['frozen_points'].setdefault(cfg['kind'],[]).append(p);all_points.append(p);keys.add(key);ledger['entities'][key]={'source':'BRUSH','manual':False};report['added'].append(key)
    else:
        removed=set()
        for kind,p in selected:
            meta=ledger['entities'].get(p[6],{})
            if protected(meta):report['protected'].append(p[6]);continue
            if action=='REMOVE':
                removed.add(p[6]);ledger['removed'][p[6]]={'kind':kind,'point':deepcopy(p),'metadata':deepcopy(meta)};report['removed'].append(p[6])
            else:
                why=placement_reason(d,gid,p[:2],sample,{**cfg,'scale':p[3] if cfg['keep_variation'] else cfg['scale']},protection=protection)
                if why:skip(why);continue
                # The selected family is explicit. Keep only within-family
                # variation, scale and yaw; never reinterpret a rock family as
                # an unrelated tree family through a coincident integer.
                variant=p[5]%3 if cfg['keep_variation'] else cfg['variant']
                if not cfg['keep_variation']:p[3:5]=[cfg['scale'],cfg['yaw']]
                p[5]=encode(cfg['kind'],cfg['family'],variant)
                if kind!=cfg['kind']:removed.add(p[6]);s['frozen_points'].setdefault(cfg['kind'],[]).append(deepcopy(p))
                report['replaced'].append(p[6])
        for kind in s['frozen_points']:
            s['frozen_points'][kind]=[p for p in s['frozen_points'][kind] if p[6] not in removed or (action=='REPLACE' and kind==cfg['kind'])]
        if action=='REMOVE':
            existing={digest([x['center'],x['radius']]) for x in ledger['exclusion_discs']}
            for p in centers:
                if digest([list(p),cfg['radius']]) not in existing:ledger['exclusion_discs'].append({'center':list(p),'radius':cfg['radius']})
    if g['kind']=='MESH' and metadata(environment.data.get('vegetation',{}).get(gid,{})).get('version') not in (MESH_VERSION,FAMILY_VERSION,DENSE_VERSION):
        # Older mesh populations were not realized. Enabling retained points is
        # explicit. Removing/moving an unsafe point first must remain possible.
        protection=protection or PlacementProtection(d,gid,plan)
        for kind,row in rows(s):
            why=placement_reason(d,gid,row[:2],sample,{**cfg,'kind':kind,'scale':row[3]},protection=protection)
            if why:raise ValueError('기존 복사 지면 식생의 실현 전 보호 충돌을 먼저 해결하세요: '+row[6]+' / '+why)
        old_ids={p[6] for _,p in values}
        report['realization_upgrade']={'from':metadata(environment.data.get('vegetation',{}).get(gid,{})).get('version'),'to':MESH_VERSION,'point_ids':[p[6] for _,p in rows(s) if p[6] in old_ids]}
    ledger['strokes'].append({'stroke_id':new_id('vegstroke'),'action':action,'centers':[list(p) for p in centers],'options':cfg,'affected':report['added']+report['removed']+report['replaced'],'protected':report['protected']})
    s['layout_hash']=digest(s['frozen_points']);d['revision']=env.data['revision']+1
    return {'environment':EnvironmentDocument(d),'city':town,'report':report}
